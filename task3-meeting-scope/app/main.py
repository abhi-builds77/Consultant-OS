import asyncio
import json
import os
from typing import Any, Literal

import httpx
from agents.contracts import Lookup, Proposal, Scope, Task
from agents.workflow import Workflow, price, product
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


class Decision(BaseModel, str_strip_whitespace=True):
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
            s = await w.run(
                text, rid, old, prev[0]["id"] if prev else None, old.rate if old else p["rate"], first
            )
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
            con.execute("update projects set rate=? where id=?", (s.rate, v["project"]))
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


class RequirementEdit(BaseModel, extra="forbid", str_strip_whitespace=True):
    id: str
    text: str = Field(min_length=2, max_length=800)
    acceptance: str = Field(min_length=3, max_length=1500)


class TaskEdit(BaseModel, extra="forbid", str_strip_whitespace=True):
    id: str
    description: str = Field(min_length=3, max_length=1600)
    low: float
    likely: float
    high: float


class Revision(BaseModel, extra="forbid", str_strip_whitespace=True):
    editor: str = Field(min_length=2, max_length=100)
    note: str = Field(min_length=3, max_length=1000)
    requirements: list[RequirementEdit] = Field(min_length=1, max_length=45)
    tasks: list[TaskEdit] = Field(min_length=1, max_length=300)
    proposal: Proposal
    rate: float = Field(gt=0, le=100000, multiple_of=0.01)
    status: Literal["draft", "review", "clarification", "approved"]


@app.post("/versions/{id}/revise", status_code=201)
async def revise(id: int, edit: Revision) -> dict[str, int]:
    current = await version(id)
    project_id = current["project"]
    if current["status"] != edit.status:
        raise HTTPException(409, "Version changed. Refresh and review the latest scope.")
    s = Scope.model_validate(current["scope"])
    if [r.id for r in s.requirements] != [r.id for r in edit.requirements] or [t.id for t in s.tasks] != [
        t.id for t in edit.tasks
    ]:
        raise HTTPException(422, "Preserve item IDs. Add or remove work through a meeting.")
    if not edit.proposal.summary.strip() or not any(m.strip() for m in edit.proposal.milestones):
        raise HTTPException(422, "Include an executive summary and at least one milestone.")
    original = s.model_dump()
    touched = set()
    for r, change in zip(s.requirements, edit.requirements, strict=True):
        if (r.text, r.acceptance) != (change.text, change.acceptance):
            touched.add(r.id)
            r.edited = True
            r.text = change.text
            r.acceptance = change.acceptance
    try:
        s.tasks = [
            Task.model_validate({**t.model_dump(), **patch.model_dump()})
            for t, patch in zip(s.tasks, edit.tasks, strict=True)
        ]
    except ValueError:
        raise HTTPException(422, "Use positive quarter-hours ordered low ≤ likely ≤ high.") from None
    s.proposal = edit.proposal
    s.rate = edit.rate
    if s.model_dump() == original:
        raise HTTPException(422, "Change a requirement, estimate or proposal before saving.")
    for c in s.capabilities:
        if c.id not in touched:
            continue
        r = next(r for r in s.requirements if r.id == c.id)
        c.approach = "investigate"
        c.sources = []
        c.reason = "Edited scope. Verify the revised fit, tasks and acceptance criteria."
        try:
            evidence = await product(Lookup(question=r.text[:350]))
            if evidence.status == "answered" and evidence.confidence >= 0.52:
                c.sources = evidence.citations
                c.reason = "Candidate evidence for the revision. Verify fit before approval."
        except (httpx.HTTPError, ValueError):
            pass
        s.review.issues.append(
            f"{r.id} changed. Reconcile tasks, implementation and proposal with the new wording."
        )
    # No awaits while checking the baseline and inserting the immutable successor.
    con.execute("begin immediate")
    try:
        head = one("select status from versions where id=?", id)
        baseline = rows("select id,scope from versions where project=? and status='approved'", project_id)
        prior = baseline[0]["id"] if baseline else None
        if (
            head["status"] != edit.status
            or (id if edit.status == "approved" else s.previous) != prior
            or rows("select id from versions where project=? and status='processing'", project_id)
        ):
            raise HTTPException(409, "The project has changed or is processing. Refresh before editing.")
        base = Scope.model_validate_json(baseline[0]["scope"]) if baseline else None
        s.previous = prior
        if base:
            old = {r.id: r for r in base.requirements}
            active = {r.id: r for r in s.requirements}

            def work(scope: Scope, key: str) -> list[Task]:
                return [t for t in scope.tasks if t.requirement == key]

            modified = [
                key
                for key in active
                if key in old and (active[key] != old[key] or work(s, key) != work(base, key))
            ]
            new = [key for key in active if key not in old]
            s.changes = dict(
                new=new,
                modified=modified,
                removed=[k for k in old if k not in active],
                unchanged=[k for k in active if k in old and k not in modified],
                outside=new + modified,
            )
        s.totals = {k: sum(getattr(t, k) for t in s.tasks) for k in ("low", "likely", "high")}
        s.cost = price(s.totals["likely"], s.rate)
        s.delta_cost = round(s.cost - (base.cost if base else 0), 2)
        s.delta_hours = s.totals["likely"] - (base.totals["likely"] if base else 0)
        s.additional = max(0, s.delta_cost) if base else 0
        s.trace.append(dict(name="Human revision", model=edit.editor, valid=True, latency_ms=0, source=id))
        state = "clarification" if s.review.questions or s.review.issues or s.review.revise else "draft"
        data = s.model_dump_json()
        rid = int(
            con.execute(
                "insert into versions(project,created,status,stage,source,hash,scope,trace) values(?,?,?,?,?,?,?,'[]')",
                (
                    project_id,
                    now(),
                    state,
                    "Edited from v" + str(id),
                    current["source"],
                    digest(str(id) + data),
                    data,
                ),
            ).lastrowid
            or 0
        )
        if edit.status != "approved":
            con.execute("update versions set status='superseded' where id=?", (id,))
        con.execute(
            "insert into audit(version,action,reviewer,note,created) values(?,?,?,?,?)",
            (rid, "Edited from v" + str(id), edit.editor, edit.note, now()),
        )
        con.commit()
        return {"id": rid}
    except Exception:
        con.rollback()
        raise
