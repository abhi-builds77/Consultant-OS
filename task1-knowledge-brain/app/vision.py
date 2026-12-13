import asyncio
import base64
import io
import json
import os
import re
import shutil
import subprocess
from typing import Any

import httpx
from PIL import Image
from pydantic import BaseModel, Field

from common.core import LIVE, ROOT, digest, now
from common.model import ask

from .store import con, index, rows
from .web import Web


class Screen(BaseModel):
    description: str = Field(min_length=5, max_length=3000)


async def describe(web: Web, url: str, title: str = "", offline: bool = False) -> dict[str, Any]:
    res = await web.fetch(url, image=True)
    with Image.open(io.BytesIO(res.content)) as img:
        mime = Image.MIME.get(img.format or "")
        if (
            img.width * img.height > 16000000
            or mime not in ("image/png", "image/jpeg", "image/webp", "image/gif")
            or mime != res.headers.get("content-type", "").split(";")[0]
        ):
            raise ValueError("Invalid image")
        img.verify()
    model = "ocr" if offline else os.getenv("CLAUDE_VISION_MODEL", "")
    key = digest(res.content + b"v2" + model.encode())
    cached = rows("select * from vision where hash=?", key)
    if offline and not cached:
        raw = await asyncio.to_thread(read_screen, res.content)
        con.execute("insert or ignore into vision values(?,?,?)", (key, raw, model))
        cached = rows("select * from vision where hash=?", key)
    if not cached:
        block = {
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": mime,
                "data": base64.b64encode(res.content).decode(),
            },
        }
        trace: list[dict[str, Any]] = []
        result = await ask(
            Screen,
            "brain",
            "screenshot",
            "VISION",
            (ROOT / "task1-knowledge-brain/prompts/vision.md").read_text(),
            {
                "source_article": title[:240],
                "task": "Read the visible screen. The article title is context only, never evidence.",
            },
            trace,
            block,
        )
        con.execute(
            "insert or ignore into vision values(?,?,?)", (key, result.description, trace[-1]["model"])
        )
        cached = rows("select * from vision where hash=?", key)
    return dict(status="ocr" if offline else "analyzed", **cached[0])


def read_screen(data: bytes) -> str:
    with Image.open(io.BytesIO(data)) as img:
        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="PNG")
    result = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", "eng"],
        input=buf.getvalue(),
        capture_output=True,
        timeout=18,
        check=True,
        env={**os.environ, "OMP_THREAD_LIMIT": "1"},
    )
    lines = [
        " ".join(line.split())
        for line in result.stdout.decode(errors="replace").splitlines()
        if re.search(r"[a-zA-Z]{4}", line)
    ]
    value = re.sub(r"\S+@\S+|\b\d{7,}\b|\b[\w-]{25,}\b", "[hidden]", "\n".join(lines))
    if len(value) < 16:
        raise ValueError("Unreadable screenshot")
    return "Screen text (OCR, verify labels)\n" + value[:1500]


con.execute("create table if not exists scans(url text primary key,checked text,state text,model text)")
busy = asyncio.Lock()
progress: dict[str, Any] = {"checked": 0, "failed": 0, "total": 0, "notice": ""}


def queue_status() -> dict[str, Any]:
    counts = rows("""select count(*) refs,count(distinct j.value->>'url') unique_images,
        count(case when j.value->>'status'='analyzed' then 1 end) analyzed,
        count(case when j.value->>'status'='ocr' then 1 end) ocr,
        count(case when s.state='failed' then 1 end) failures
        from docs d,json_each(d.meta,'$.images') j left join scans s on s.url=j.value->>'url'""")[0]
    return dict(
        **counts,
        **progress,
        running=busy.locked(),
        available=bool(os.getenv("ANTHROPIC_API_KEY") and os.getenv("CLAUDE_VISION_MODEL"))
        if LIVE
        else bool(shutil.which("tesseract")),
        mode="Claude" if LIVE else "Local OCR",
    )


async def scan(limit: int = 50, only: set[str] | None = None) -> None:
    if busy.locked():
        return
    async with busy, httpx.AsyncClient(timeout=18) as client:
        web = Web(client)
        parents: dict[str, list[str]] = {}
        titles = {}
        for doc in rows("select url,title,meta from docs where kind='article'"):
            for im in json.loads(doc["meta"]).get("images", []):
                link = im["url"]
                if only is not None and link not in only:
                    continue
                parents.setdefault(link, []).append(doc["url"])
                titles[link] = doc["title"]
        model = os.getenv("CLAUDE_VISION_MODEL", "") if LIVE else "ocr"
        done = {r["url"]: r for r in rows("select * from scans where model=?", model)}
        order = sorted(
            parents,
            key=lambda u: (u in done and done[u]["state"] == "failed", done.get(u, {}).get("checked", "")),
        )
        todo = [
            u
            for u in order
            if u not in done or done[u]["checked"][:10] < now()[:10] or done[u]["state"] == "failed"
        ][:limit]
        progress.update(checked=0, total=len(todo), failed=0, notice="")
        consecutive = 0
        for url in todo:
            try:
                info = await describe(web, url, titles[url], not LIVE)
                for parent in parents[url]:
                    current = rows("select * from docs where url=?", parent)
                    if not current:
                        continue
                    row = current[0]
                    meta = json.loads(row["meta"])
                    for im in meta["images"]:
                        if im["url"] == url and (LIVE or im.get("status") != "analyzed"):
                            im.update(info)
                    index(parent, row["title"], row["body"], **meta)
                state = "ready"
                consecutive = 0
            except Exception as exc:
                state = "failed"
                progress["failed"] += 1
                consecutive += 1
                if "Daily cap" in str(exc) or (LIVE and consecutive >= 3):
                    progress["notice"] = (
                        "Paused. Check model access and remaining daily budget before resuming."
                    )
                    con.execute("insert or replace into scans values(?,?,?,?)", (url, now(), state, model))
                    progress["checked"] += 1
                    break
            con.execute("insert or replace into scans values(?,?,?,?)", (url, now(), state, model))
            progress["checked"] += 1
