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

from .search import engine, lexical, suspicious
from .store import con, drop, index, rows
from .sync import lock, sync
from .vision import busy, queue_status, scan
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
        last = rows("select started,status from history order by id desc limit 1")
        if (
            not last
            or last[0]["started"][:10] < now()[:10]
            or last[0]["status"] in ("interrupted", "failed")
        ):
            await sync()
        if (
            LIVE
            and os.getenv("CLAUDE_VISION_MODEL")
            and os.getenv("ANTHROPIC_API_KEY")
            and not busy.locked()
        ):
            await scan(min(1000, max(0, int(os.getenv("VISION_BATCH", "50")))))
        await asyncio.sleep(900)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    seed()
    con.execute("update history set status='interrupted' where status='running'")
    warm = asyncio.create_task(asyncio.to_thread(engine.refresh))
    job = asyncio.create_task(daily()) if os.getenv("DAILY_SYNC", "1" if LIVE else "0") == "1" else None
    yield
    if job:
        job.cancel()
    await warm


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
    answer: str = Field(max_length=3600)
    sources: list[int] = Field(max_length=10)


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
        daily=os.getenv("DAILY_SYNC", "1" if LIVE else "0") == "1",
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
    if (
        not note.title.strip()
        or not note.body.strip()
        or "\0" in note.body
        or suspicious(note.body + note.title)
    ):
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
    return [Source(**r) for r in await asyncio.to_thread(engine.search, q.question, q.limit, q.kind)]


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
    if not data.answer.strip() or not data.expert.strip() or suspicious(data.answer):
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
        or suspicious(result.answer)
        or re.search(r"https?://", result.answer)
    ):
        return []
    markers = {int(x) for x in re.findall(r"\[(\d+)\]", result.answer)}
    if markers and markers != set(result.sources):
        return []
    if any(i < 1 or i > len(hits) for i in result.sources):
        return []
    return [hits[i - 1] for i in dict.fromkeys(result.sources)]


@app.post(K + "/query")
async def query(q: Query) -> Answer:
    start_time = time.monotonic()
    prior = chat(q.session)[-3:] if q.session else []
    question = q.question.strip()
    if len(question) < 2:
        raise HTTPException(422, "Enter a question")
    casual = bool(
        re.fullmatch(
            r"(hi|hello|hey|thank you|thanks|ok|okay|good (morning|afternoon|evening)|help)[. !?]*",
            question,
            re.I,
        )
    )
    ambiguous = bool(
        re.search(r"\bsearch\b", question, re.I)
        and re.search(r"\b(improve|better|fix|enhance)\b", question, re.I)
        and not re.search(
            "rank|filters?|relevance|mobile|slow|location|predictive|distance", question, re.I
        )
    )
    if prior and re.search(
        r"\b(it|that|those|these|them|its)\b|^(and |what about|why[? ]*$|which one|how so|next|can you explain|where exactly)",
        question,
        re.I,
    ):
        last = prior[-1]
        cited = last["response"]["citations"]
        topic = cited[0]["title"] if cited else last["question"][:350]
        question = topic + " " + question
    hits, groups, trouble = (
        ([], [], False)
        if casual or ambiguous
        else await asyncio.to_thread(retrieve, question, q.limit, q.kind)
    )
    if hits and any(
        w in lexical(question) and w not in lexical(hits[0].title + " " + hits[0].excerpt)
        for w in (
            "multilingual",
            "restricted",
            "private",
            "free",
            "automatic",
            "unlimited",
            "warranty",
            "refund",
            "offline",
            "integration",
            "recurring",
        )
    ):
        if not LIVE and not groups:
            hits = []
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
                        context=[
                            {
                                "asked": r["question"][:350],
                                "previous_topics": [c["title"] for c in r["response"]["citations"]],
                            }
                            for r in prior
                        ],
                        evidence=[
                            dict(n=i + 1, title=h.title, kind=h.kind, section=h.section, text=h.excerpt)
                            for i, h in enumerate(hits)
                        ],
                    ),
                    trace,
                )
                citations = validate(data, hits)
                if citations:
                    numbers = {n: i + 1 for i, n in enumerate(dict.fromkeys(data.sources))}
                    message = re.sub(r"\[(\d+)\]", lambda m: f"[{numbers[int(m[1])]}]", data.answer)
            except Exception:
                message = "Claude is unavailable. Review the evidence or retry."
                failed = True
        elif groups or (hits[0].coverage >= 0.58 and hits[0].score >= 0.39):
            citations = groups or [hits[0]]
            if len(citations) == 1 and citations[0].kind != "article":
                message = citations[0].excerpt
            else:
                message = "\n\n".join(
                    f"{h.title} [{i + 1}]\n{guide(h, question, 550 if len(citations) > 1 else 900)}"
                    for i, h in enumerate(citations)
                )
                if trouble:
                    message = payment_checks(citations) or message
                    message += "\n\nSuggested checks\nIf only one plan fails, compare its settings with a working plan. If all paid plans fail, start with the gateway. What error appears, and at which step? Leave out card and account details."
    tid = None
    if casual:
        message = "I can help with setup, troubleshooting and verified policies. What are you trying to do?"
    elif ambiguous:
        message = "What should improve first — relevance, filters, location or category matching, speed, mobile layout or suggestions? Share a search term and the result you expected."
    elif not citations and not failed and not suspicious(question):
        message += " Which screen or feature are you using, and what result did you expect?"
    if not citations and q.escalate and not failed and not casual:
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


@app.get(K + "/sessions")
def conversations() -> list[dict[str, Any]]:
    return rows("""select session,question,created from chats where id in
    (select max(id) from chats group by session) order by id desc limit 80""")


@app.get(K + "/screens")
def screens() -> dict[str, Any]:
    return queue_status()


@app.post(K + "/screens", status_code=202)
async def analyze_screens(bg: BackgroundTasks, limit: int = 25) -> dict[str, str]:
    if busy.locked():
        raise HTTPException(409, "A batch is already running.")
    if not 1 <= limit <= 500 or not queue_status()["available"]:
        raise HTTPException(
            422, "Choose 1–500 screens and configure a vision model or install Tesseract in demo mode."
        )
    bg.add_task(scan, limit)
    return {"status": "scheduled"}


def retrieve(question: str, limit: int, kind: str | None) -> tuple[list[Source], list[Source], bool]:
    if suspicious(question):
        return [], [], False
    if re.search(r"\b(add|build|make)\s+(?:an? |new |static )*pages?\b", question, re.I):
        question += " create web page"
    words = lexical(question)
    hits = [Source(**h) for h in engine.search(question, limit, kind)]
    if hits and hits[0].kind == "expert" and hits[0].coverage == 1:
        return hits, [], False
    trouble = bool(
        words & {"payment", "checkout", "billing"}
        and re.search(
            r"fail|cannot|can.t|unable|declin|issue|stuck|not work|error|enable payment", question, re.I
        )
    )
    facets = re.split(r"\s+(?:and|versus|vs)\s+|\?\s+", question, flags=re.I)[:3]
    if trouble:
        facets = ["Payment settings setup payment gateway", "create paid membership plans"]
    elif (
        len(facets) < 2
        or not hits
        or (words <= lexical(hits[0].title) and "compare" not in question.lower())
    ):
        return hits, [], False
    groups: dict[str, Source] = {}
    for f in facets:
        group = engine.search(f, 1, kind)
        if not group or group[0]["coverage"] < 0.58 or group[0]["score"] < 0.49:
            return hits, [], False
        item = Source(**group[0])
        groups[item.url] = item
    if len(groups) < 2:
        return hits, [], False
    sources = list(groups.values())[:limit]
    return (sources + [h for h in hits if h.url not in groups])[:limit], sources, trouble


def payment_checks(citations: list[Source]) -> str:
    """Use the observed control names only when both passages actually contain them."""
    if len(citations) != 2:
        return ""
    gateway, plan = citations
    if not all(
        s in gateway.excerpt.lower() for s in ["finance » payment settings", "add new payment gateway"]
    ):
        return ""
    if not all(s in plan.excerpt.lower() for s in ["finance » membership plans", "sign-up price"]):
        return ""
    return (
        "Check two settings before changing the checkout. The documentation cannot identify the cause of this particular failure.\n\n"
        "1. In Finance » Payment Settings, check the connected gateway. The Add New Payment Gateway menu lists the available options. [1]\n"
        "2. In Finance » Membership Plans, open the affected plan and check the sign-up price. A free plan skips the payment step. [2]"
    )


def guide(source: Source, question: str, limit: int) -> str:
    if source.image:
        return source.excerpt[:limit]
    lines = [
        s.strip() for s in re.split(r"\n|(?<=[.!?])\s+(?=[A-Z])", source.excerpt) if len(s.strip()) > 12
    ]
    if not lines:
        return source.excerpt[:limit]
    words = lexical(question)

    def relevance(i: int) -> float:
        s = lines[i]
        return (
            len(words & lexical(s)) / max(1, len(words))
            + 0.55
            * bool(
                re.search(
                    r"navigate|go to|select|click|open |enter |choose|must |only |removed|»|important",
                    s,
                    re.I,
                )
            )
            + 0.6 * (i == 0)
            - 0.035 * i
        )

    lines = [
        s
        for s in lines
        if not re.match(
            r"^(this article (explains|covers|reviews)|see the steps below|click here|https?://|related articles|the following explains)",
            s,
            re.I,
        )
    ] or lines
    keep: list[int] = []
    for i in sorted(range(len(lines)), key=relevance, reverse=True):
        if len(keep) >= 6:
            break
        if any(lines[i] in lines[j] or lines[j] in lines[i] for j in keep):
            continue
        if sum(len(lines[j]) + 1 for j in keep) + len(lines[i]) <= limit:
            keep.append(i)
    return "\n".join(dict.fromkeys(lines[i] for i in sorted(keep))) or source.excerpt[:limit]


class Upload(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    data: str = Field(max_length=1900000)


@app.post(K + "/upload")
async def upload_pdf(file: Upload) -> dict[str, bool]:
    import base64
    import subprocess
    import sys

    try:
        data = base64.b64decode(file.data, validate=True)
        if not data.startswith(b"%PDF-") or len(data) > 1400000:
            raise ValueError
        result = await asyncio.to_thread(
            subprocess.run,
            [sys.executable, "-I", str(ROOT / "task1-knowledge-brain/app/upload.py")],
            env={"LANG": "C.UTF-8"},
            input=data,
            capture_output=True,
            check=True,
            timeout=10,
        )
        return await add(Note(title=file.title, body=result.stdout.decode().strip()))
    except (ValueError, subprocess.SubprocessError):
        raise HTTPException(
            422, "Use a text PDF under 1.4 MB, 80 pages and 60,000 characters, without encryption."
        ) from None
