"""Refresh a small, attributed set of public excerpts for the offline demonstration."""

import asyncio
import json

import httpx
from app.web import Web, extract

from common.core import ROOT, now

ids = [
    "5000558475",
    "5000558401",
    "5000558389",
    "5000558373",
    "5000559800",
    "5000559709",
    "5000568062",
    "5000619186",
    "5000657865",
    "5000673365",
    "5000673655",
    "5000673889",
    "12000002341",
    "12000021796",
    "12000033058",
    "12000039479",
    "12000044726",
    "12000046630",
    "12000046487",
    "12000019747",
    "12000000238",
    "12000045051",
    "12000001016",
    "5000662041",
    "12000032881",
    "5000673830",
    "5000649894",
    "5000558363",
    "5000614045",
    "5000665570",
]


async def main() -> None:
    async with httpx.AsyncClient(timeout=15) as client:
        web = Web(client)
        found = await web.discover()
        print("map", len(found), flush=True)
        out = []
        for key in ids:
            url = next(u for u in found if "/" + key + "-" in u)
            try:
                page = await web.fetch(url)
                doc = extract(page.text, str(page.url))
                doc.update(
                    stamp=found[url],
                    captured=now(),
                    body=doc["body"][:1800],
                    images=doc["images"][:2],
                    links=doc["links"][:2],
                )
                print(doc["title"], len(doc["body"]), flush=True)
                out.append(doc)
            except Exception as e:
                print(type(e).__name__, str(e)[:120])
        (ROOT / "data/fixtures/excerpts.json").write_text(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
