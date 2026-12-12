import asyncio
import json
import os
import re
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, Literal

from fastapi import BackgroundTasks, FastAPI, HTTPException
from pydantic import BaseModel, Field

from common.core import BUSINESS, LIVE, ROOT, digest, guard, now
from common.model import ask

from .search import engine, suspicious
from .store import con, drop, index, rows
from .sync import lock, sync
from .web import safe

API = "/api/v1"
K = API + "/knowledge"


def seed() -> None:
    if (
        (not LIVE or os.getenv("EVAL_EXCERPTS") == "1")
        and BUSINESS == "Brilliant Directories"
        and not rows("select * from state where k='seeded'")
        and not rows("select 1 from docs where kind='article' limit 1")
    ):
        for doc in json.loads((ROOT / "data/fixtures/excerpts.json").read_text()):
            index(**doc)
        con.execute("insert into state values('seeded',1)")


async def daily() -> None:
    while True:
        last = rows("select started from history order by id desc limit 1")
        if not last or last[0]["started"][:10] < now()[:10]:
            await sync()
        await asyncio.sleep(900)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    seed()
    con.execute("update history set status='interrupted' where status='running'")
    job = asyncio.create_task(daily()) if LIVE and os.getenv("DAILY_SYNC", "1") == "1" else None
    yield
    if job:
        job.cancel()


app = FastAPI(title="Knowledge Brain", version="1.0", lifespan=lifespan)
guard(app)


class Search(BaseModel):
    question: str = Field(min_length=2, max_length=5000)
    limit: int = Field(5, ge=1, le=10)
    kind: Literal["expert", "article", "custom"] | None = None


class Query(Search):
    session: str = Field("", max_length=100)
    escalate: bool = True


class Source(BaseModel):
    title: str
    url: str
    section: str
    image: str
    kind: str
    excerpt: str
    score: float
    coverage: float


class Grounded(BaseModel):
    supported: bool
    answer: str
    sources: list[int]


class Answer(BaseModel):
    answer: str
    confidence: float
    status: Literal["answered", "unknown", "unavailable"]
    citations: list[Source]
    model: str | None = None
    latency_ms: int
    usage: list[dict[str, Any]]
    estimated_cost_usd: float | None
    expert_ticket_id: int | None
    chat_id: int | None = None


class Ticket(BaseModel):
    question: str = Field(min_length=2, max_length=5000)
    context: str = Field("", max_length=10000)


class Resolution(BaseModel):
    answer: str = Field(min_length=2, max_length=8000)
    expert: str = Field(min_length=2, max_length=100)


class Note(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    body: str = Field(min_length=5, max_length=60000)


class Feedback(BaseModel):
    chat_id: int
    rating: Literal[-1, 1]
    note: str = Field("", max_length=1000)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "brain"}


@app.get(K + "/stats")
async def stats() -> dict[str, Any]:
    return dict(
        **rows("""select count(*) documents,count(case when kind='article' then 1 end) articles,
    (select count(*) from chunks) chunks,(select count(*) from tickets where status='open') pending,
    (select count(*) from vision) descriptions,(select count(*) from chats) questions,
    (select v from state where k='revision') revision from docs""")[0],
        syncing=lock.locked(),
        latest=history()[:1],
        business=BUSINESS,
        live=LIVE,
    )


@app.get(K + "/documents")
def documents() -> list[dict[str, Any]]:
    return rows(
        "select rowid as id,url,title,kind,updated,json_array_length(meta,'$.images') images from docs order by updated desc,title"
    )


@app.get(K + "/documents/{id}")
def document(id: int) -> dict[str, Any]:
    doc = rows("select * from docs where rowid=?", id)
    if not doc:
        raise HTTPException(404)
    return {**doc[0], "meta": json.loads(doc[0]["meta"])}


@app.get(K + "/sync-history")
def history() -> list[dict[str, Any]]:
    return [
        {**r, "counts": json.loads(r["counts"])}
        for r in rows("select * from history order by id desc limit 40")
    ]


@app.post(K + "/sync", status_code=202)
async def start(bg: BackgroundTasks, urls: list[str] | None = None) -> dict[str, str]:
    if lock.locked():
        raise HTTPException(409, "Already running")
    if urls:
        try:
            if len(urls) > 100:
                raise ValueError
            for u in urls:
                safe(u)
        except ValueError:
            raise HTTPException(422, "Check allowed HTTPS URLs") from None
    bg.add_task(sync, urls)
    return {"status": "scheduled"}


@app.post(K + "/documents")
async def add(note: Note) -> dict[str, bool]:
    if suspicious(note.body + note.title):
        raise HTTPException(422, "Instruction-like content")
    return {
        "changed": index(
            "/knowledge/library#" + digest(note.title)[:12],
            note.title,
            note.body,
            "custom",
            author="operator",
        )
    }


@app.post(K + "/search")
async def search(q: Search) -> list[Source]:
    return [Source(**r) for r in engine.search(q.question, q.limit, q.kind)]


@app.post(API + "/expert-tickets")
async def ticket(t: Ticket) -> dict[str, int]:
    existing = rows("select id from tickets where status='open' and question=?", t.question)
    rid = (
        existing[0]["id"]
        if existing
        else con.execute(
            "insert into tickets(question,context,status,created) values(?,?,'open',?)",
            (t.question, t.context, now()),
        ).lastrowid
    )
    return {"id": int(rid or 0)}


@app.get(API + "/expert-tickets")
def tickets() -> list[dict[str, Any]]:
    return [
        {**r, "revisions": rows("select * from revisions where ticket=? order by id desc", r["id"])}
        for r in rows("select * from tickets order by id desc")
    ]


@app.post(API + "/expert-tickets/{id}/resolve")
async def resolve(id: int, data: Resolution) -> dict[str, str]:
    item = rows("select question from tickets where id=?", id)
    if not item:
        raise HTTPException(404)
    if suspicious(data.answer):
        raise HTTPException(422, "Unsafe answer")
    index("/review#" + str(id), item[0]["question"], data.answer, "expert", expert=data.expert)
    con.execute(
        "insert into revisions(ticket,answer,expert,created) values(?,?,?,?)",
        (id, data.answer, data.expert, now()),
    )
    con.execute("update tickets set status='resolved' where id=?", (id,))
    return {"status": "resolved"}


@app.post(API + "/expert-tickets/{id}/revoke")
async def revoke(id: int) -> dict[str, str]:
    drop("/review#" + str(id))
    con.execute("update tickets set status='open' where id=?", (id,))
    return {"status": "open"}


@app.post(API + "/expert-tickets/{id}/rollback/{version}")
async def rollback(id: int, version: int) -> dict[str, str]:
    rev = rows("select answer,expert from revisions where ticket=? and id=?", id, version)
    if not rev:
        raise HTTPException(404)
    return await resolve(id, Resolution(**rev[0]))


@app.post(API + "/feedback")
async def feedback(f: Feedback) -> dict[str, bool]:
    if not rows("select 1 from chats where id=?", f.chat_id):
        raise HTTPException(404)
    con.execute(
        "insert into feedback(chat,rating,note,created) values(?,?,?,?)",
        (f.chat_id, f.rating, f.note, now()),
    )
    return {"recorded": True}


@app.get(K + "/chat/{session}")
def chat(session: str) -> list[dict[str, Any]]:
    return [
        {**r, "response": json.loads(r["response"])}
        for r in rows("select * from chats where session=? order by id desc limit 40", session)
    ][::-1]


def validate(result: Grounded, hits: list[Source]) -> list[Source]:
    if (
        not result.supported
        or not result.sources
        or not result.answer.strip()
        or re.search(r"https?://", result.answer)
    ):
        return []
    if any(i < 1 or i > len(hits) for i in result.sources):
        return []
    return [hits[i - 1] for i in dict.fromkeys(result.sources)]


@app.post(K + "/query")
async def query(q: Query) -> Answer:
    start_time = time.monotonic()
    prior = chat(q.session)[-2:] if q.session else []
    question = q.question
    if prior and re.search(
        r"\b(it|that|those|these|also|them|there)\b|^(and |what about)", question, re.IGNORECASE
    ):
        question = prior[-1]["question"][:500] + " " + question
    hits = [Source(**h) for h in engine.search(question, q.limit, q.kind)]
    citations: list[Source] = []
    trace: list[dict[str, Any]] = []
    message = "I don’t know from the available evidence."
    failed = False
    if hits and hits[0].score >= 0.28 and not suspicious(question):
        if LIVE:
            try:
                complex_query = len(question) > 160 or bool(
                    re.search(r"\b(and|compare|versus|refund|policy)\b", question, re.IGNORECASE)
                )
                data = await ask(
                    Grounded,
                    "brain",
                    "synthesis" if complex_query else "lookup",
                    "REASONING" if complex_query else "FAST",
                    (ROOT / "task1-knowledge-brain/prompts/answer.md").read_text(),
                    dict(
                        question=question,
                        context=[r["question"] for r in prior],
                        evidence=[dict(n=i + 1, title=h.title, text=h.excerpt) for i, h in enumerate(hits)],
                    ),
                    trace,
                )
                citations = validate(data, hits)
                if citations:
                    message = data.answer
            except Exception:
                message = "Claude is unavailable. Review the evidence or retry."
                failed = True
        elif hits[0].coverage >= 0.58 and hits[0].score >= 0.37:
            citations = [hits[0]]
            message = hits[0].excerpt
        if not LIVE and hits[0].coverage < 0.95 and re.search(r"\s+(?:and|versus|vs)\s+", question, re.I):
            facets = re.split(r"\s+(?:and|versus|vs)\s+", question, flags=re.I)[:3]
            separate = [
                engine.search(re.sub(r"^(compare|contrast) ", "", f, flags=re.I), 1, q.kind) for f in facets
            ]
            if all(
                group and group[0]["coverage"] >= 0.5 and group[0]["score"] >= 0.35 for group in separate
            ):
                evidence = {group[0]["url"]: Source(**group[0]) for group in separate}
                if len(evidence) > 1 and len(evidence) <= q.limit:
                    citations = list(evidence.values())
                    message = "\n\n".join(f"{h.title}\n{h.excerpt[:550]}" for h in citations)
    tid = None
    if not citations and q.escalate:
        tid = (await ticket(Ticket(question=question[:5000], context=json.dumps([h.title for h in hits]))))[
            "id"
        ]
    result = Answer(
        answer=message,
        confidence=min((h.score for h in citations), default=0),
        status="answered" if citations else ("unavailable" if failed else "unknown"),
        citations=citations,
        model=trace[-1]["model"] if trace else None,
        latency_ms=round((time.monotonic() - start_time) * 1000),
        usage=trace,
        estimated_cost_usd=sum(t["estimated_cost_usd"] for t in trace)
        if trace and all(t["estimated_cost_usd"] is not None for t in trace)
        else None,
        expert_ticket_id=tid,
    )
    if q.session:
        result.chat_id = con.execute(
            "insert into chats(session,question,response,created) values(?,?,?,?)",
            (q.session, q.question, result.model_dump_json(), now()),
        ).lastrowid
    return result
