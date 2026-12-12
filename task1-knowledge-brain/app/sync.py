import asyncio
import json
import os

import httpx

from common.core import LIVE, log, now

from .store import con, drop, index, rows
from .web import Web, canonical, extract

lock = asyncio.Lock()


async def sync(urls: list[str] | None = None, web: Web | None = None) -> None:
    if lock.locked():
        return
    async with lock, httpx.AsyncClient(timeout=20) as client:
        crawler = web or Web(client)
        start = now()
        counts = dict(
            total=0, checked=0, updated=0, removed=0, failed=0, images_failed=0, categories=0, folders=0
        )
        rid = con.execute(
            "insert into history(started,status,counts) values(?,'running','{}')", (start,)
        ).lastrowid
        status = "complete"
        try:
            pages = {canonical(u): "__custom__" for u in urls} if urls else await crawler.discover()
            paths = os.getenv("ARTICLE_PATH", "/articles/")
            articles = {url: stamp for url, stamp in pages.items() if urls or paths in url}
            if not articles:
                raise ValueError("No articles")
            counts.update(
                total=len(articles),
                folders=sum("/folders/" in u for u in pages),
                categories=sum(
                    "/solutions/" in u and "/folders/" not in u and u not in articles for u in pages
                ),
            )
            old = {r["source"]: r for r in rows("select * from checkpoint")}

            def retire(source: str) -> None:
                last = old[source]["url"]
                con.execute("delete from checkpoint where source=?", (source,))
                if not rows("select 1 from checkpoint where url=?", last):
                    drop(last)
                    counts["removed"] += 1

            async def process(source: str, stamp: str) -> None:
                prev = old.get(source)
                headers = {}
                if prev and stamp == prev["stamp"]:
                    if prev["etag"]:
                        headers["If-None-Match"] = prev["etag"]
                    if prev["modified"]:
                        headers["If-Modified-Since"] = prev["modified"]
                page = await crawler.fetch(source, headers)
                if page.status_code in (404, 410):
                    if prev:
                        retire(source)
                    return
                if page.status_code == 304 and prev:
                    current = rows("select * from docs where url=?", prev["url"])[0]
                    doc = dict(
                        url=current["url"],
                        title=current["title"],
                        body=current["body"],
                        **json.loads(current["meta"]),
                    )
                else:
                    doc = extract(page.text, str(page.url))
                doc["stamp"] = stamp
                if LIVE:
                    from .vision import describe

                    for im in doc["images"]:
                        try:
                            im.update(await describe(crawler, im["url"]))
                        except Exception as exc:
                            im.pop("description", None)
                            im["status"] = "failed"
                            counts["images_failed"] += 1
                            log("image_failed", kind=type(exc).__name__)
                if index(**doc):
                    counts["updated"] += 1
                if prev and prev["url"] != doc["url"]:
                    retire(source)
                con.execute(
                    "insert or replace into checkpoint values(?,?,?,?,?,?)",
                    (
                        source,
                        doc["url"],
                        stamp,
                        page.headers.get("etag", prev["etag"] if prev else ""),
                        page.headers.get("last-modified", prev["modified"] if prev else ""),
                        start,
                    ),
                )

            last = rows("select * from history where id<? order by id desc limit 1", rid)
            resume = last[0]["started"] if last and last[0]["status"] in ("interrupted", "running") else ""
            todo = iter(articles.items())

            async def worker() -> None:
                for source, stamp in todo:
                    try:
                        if not (
                            resume
                            and old.get(source, {}).get("seen", "") >= resume
                            and old[source]["stamp"] == stamp
                        ):
                            await process(source, stamp)
                    except Exception as exc:
                        counts["failed"] += 1
                        log("article_failed", kind=type(exc).__name__)
                    counts["checked"] += 1
                    con.execute("update history set counts=? where id=?", (json.dumps(counts), rid))

            await asyncio.gather(
                *(worker() for _ in range(max(1, min(8, int(os.getenv("CONCURRENCY", "3"))))))
            )
            if not urls:
                missing = {u for u in old if old[u]["stamp"] != "__custom__"} - articles.keys()
                if len(missing) > max(5, len(old) * 0.25):
                    raise ValueError("Suspicious shrink")
                for u in missing:
                    retire(u)
            if counts["failed"] or counts["images_failed"]:
                status = "partial"
        except asyncio.CancelledError:
            status = "interrupted"
            raise
        except Exception as exc:
            status = "failed"
            log("sync_failed", kind=type(exc).__name__)
        finally:
            con.execute(
                "update history set status=?,finished=?,counts=? where id=?",
                (status, now(), json.dumps(counts), rid),
            )
            log("sync", status=status, **counts)


if __name__ == "__main__":
    asyncio.run(sync())
