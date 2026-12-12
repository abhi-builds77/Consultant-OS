import asyncio
import json
import os
from typing import Any, Literal

from agents.contracts import Scope
from agents.workflow import Workflow
from fastapi import BackgroundTasks, FastAPI, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field

from common.core import ROOT, db, digest, guard, log, now

from .export import file, render

app = FastAPI(title="Meeting Studio")
guard(app)
con = db("studio")
con.executescript("""
create table if not exists projects(id integer primary key,name text,rate real,created text);
create table if not exists versions(id integer primary key,project integer references projects,created text,status text,stage text,source text,hash text,scope text,trace text,decision text default '',unique(project,hash));
create table if not exists audit(id integer primary key,version integer,action text,reviewer text,note text,created text);
update versions set status='failed',stage='Interrupted' where status='processing';
""")


def rows(sql: str, *args: Any) -> list[dict[str, Any]]:
    return [dict(r) for r in con.execute(sql, args)]


def one(sql: str, *args: Any) -> dict[str, Any]:
    result = rows(sql, *args)
    if not result:
        raise HTTPException(404, "Not found")
    return result[0]


class Project(BaseModel):
    name: str = Field(min_length=2, max_length=90, pattern=r"^[^\r\n]+$")
    rate: float = Field(float(os.getenv("HOURLY_RATE", "90")), gt=0, le=100000)


class Transcript(BaseModel):
    text: str = Field(min_length=10, max_length=500000)


class Decision(BaseModel):
    action: Literal["approve", "reject", "review"]
    reviewer: str = Field(min_length=2, max_length=100)
    note: str = Field("", max_length=2000)


@app.get("/health")
async def health() -> dict[str, str]:
    return dict(status="ok", service="studio")


@app.get("/projects")
async def projects() -> list[dict[str, Any]]:
    return [
        dict(
            **r,
            versions=rows(
                "select id,status,stage,created from versions where project=? order by id desc", r["id"]
            ),
        )
        for r in rows("select * from projects order by id desc")
    ]


@app.post("/projects")
async def create(p: Project) -> dict[str, Any]:
    rid = con.execute(
        "insert into projects(name,rate,created) values(?,?,?)", (p.name, p.rate, now())
    ).lastrowid
    return one("select * from projects where id=?", rid)


@app.get("/samples")
async def samples() -> dict[str, str]:
    return {p.stem: p.read_text() for p in sorted((ROOT / "data/transcripts").glob("*.txt"))}


@app.get("/projects/{id}")
async def project(id: int) -> dict[str, Any]:
    p = one("select * from projects where id=?", id)
    p["audit"] = rows(
        "select a.* from audit a join versions v on a.version=v.id where v.project=? order by a.id desc", id
    )
    return p


@app.get("/projects/{id}/approved")
async def approved(id: int) -> dict[str, Any]:
    r = one("select id,scope from versions where project=? and status='approved'", id)
    return dict(id=r["id"], scope=json.loads(r["scope"]))


@app.get("/versions/{id}")
async def version(id: int) -> dict[str, Any]:
    r = one("select * from versions where id=?", id)
    r["trace"] = json.loads(r["trace"] or "[]")
    r["scope"] = json.loads(r["scope"] or "null")
    if r["scope"]:
        scope = Scope.model_validate(r["scope"])
        r["preview"] = render((await project(r["project"]))["name"], id, scope, "proposal", r["decision"])
        if scope.previous:
            r["prior"] = json.loads(one("select scope from versions where id=?", scope.previous)["scope"])[
                "requirements"
            ]
    return r


async def process(rid: int, p: dict[str, Any], text: str) -> None:
    def progress(stage: str, trace: list[dict[str, Any]]) -> None:
        con.execute("update versions set stage=?,trace=? where id=?", (stage, json.dumps(trace), rid))

    w = Workflow(progress)
    try:
        prev = rows("select id,scope from versions where project=? and status='approved'", p["id"])
        old = Scope.model_validate_json(prev[0]["scope"]) if prev else None
        first = 1 + max(
            [
                int(r["id"][1:])
                for v in rows("select scope from versions where project=? and scope is not null", p["id"])
                for r in json.loads(v["scope"])["requirements"]
            ],
            default=0,
        )
        async with asyncio.timeout(1200):
            s = await w.run(text, rid, old, prev[0]["id"] if prev else None, p["rate"], first)
        state = "clarification" if s.review.questions or s.review.issues or s.review.revise else "draft"
        con.execute(
            "update versions set scope=?,trace='[]',status=?,stage='complete' where id=?",
            (s.model_dump_json(), state, rid),
        )
    except Exception as e:
        log("workflow_failure", kind=type(e).__name__)
        progress("Check transcript or dependencies · " + type(e).__name__, w.trace)
        con.execute("update versions set status='failed' where id=?", (rid,))


@app.post("/projects/{id}/meetings", status_code=202)
async def meeting(id: int, t: Transcript, bg: BackgroundTasks) -> dict[str, int]:
    p = await project(id)
    if not t.text.strip() or "\x00" in t.text:
        raise HTTPException(422, "Invalid text")
    if rows("select 1 from versions where project=? and status='processing'", id):
        raise HTTPException(409, "Project busy")
    hashed = digest(t.text)
    previous = rows("select id,status from versions where project=? and hash=?", id, hashed)
    if previous:
        rid = previous[0]["id"]
        if previous[0]["status"] != "failed":
            return dict(id=rid)
        con.execute("update versions set status='processing',stage='queued' where id=?", (rid,))
    else:
        rid = con.execute(
            "insert into versions(project,created,status,stage,source,hash) values(?,?,'processing','queued',?,?)",
            (id, now(), t.text, hashed),
        ).lastrowid
    bg.add_task(process, rid, p, t.text)
    return dict(id=rid)


@app.post("/projects/{id}/upload")
async def upload(id: int, file: UploadFile, bg: BackgroundTasks) -> dict[str, int]:
    if not (file.filename or "").lower().endswith((".txt", ".md")):
        raise HTTPException(422, "Use .txt or .md")
    content = await file.read(1500001)
    if len(content) > 1500000:
        raise HTTPException(413)
    try:
        return await meeting(id, Transcript(text=content.decode("utf-8-sig")), bg)
    except ValueError:
        raise HTTPException(422, "Use 10 to 500,000 UTF-8 characters") from None


@app.post("/versions/{id}/decision")
async def decide(id: int, d: Decision) -> dict[str, str]:
    v = await version(id)
    if v["status"] not in ("draft", "clarification", "review"):
        raise HTTPException(409, "Version locked")
    s = Scope.model_validate(v["scope"])
    status = {"approve": "approved", "reject": "rejected", "review": "review"}[d.action]
    if d.action == "approve":
        if not s.requirements:
            raise HTTPException(409, "No confirmed requirements")
        if (s.review.questions or s.review.issues or s.review.revise) and len(d.note.strip()) < 10:
            raise HTTPException(422, "Record your decisions for the open issues")
        current = rows("select id from versions where project=? and status='approved'", v["project"])
        if (current[0]["id"] if current else None) != s.previous:
            raise HTTPException(409, "Outdated baseline")
    con.execute("begin immediate")
    try:
        if d.action == "approve":
            con.execute(
                "update versions set status='superseded' where project=? and status='approved'",
                (v["project"],),
            )
        con.execute("update versions set status=?,decision=? where id=?", (status, d.note, id))
        con.execute(
            "insert into audit(version,action,reviewer,note,created) values(?,?,?,?,?)",
            (id, status, d.reviewer, d.note, now()),
        )
        con.commit()
    except Exception:
        con.rollback()
        raise
    return {"status": status}


@app.get("/versions/{id}/export/{kind}.{fmt}")
async def export(id: int, kind: str, fmt: Literal["md", "csv", "pdf"]) -> Response:
    v = await version(id)
    if v["status"] != "approved":
        raise HTTPException(403, "Human approval required")
    return file(
        (await project(v["project"]))["name"],
        id,
        Scope.model_validate(v["scope"]),
        kind,
        fmt,
        v["decision"],
    )
