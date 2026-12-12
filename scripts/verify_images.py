"""Download held-out references and check decoding without asking Claude."""

import asyncio
import io
import json
from pathlib import Path

import httpx
from app.web import Web
from PIL import Image

from common.core import digest, now


async def main() -> None:
    async with httpx.AsyncClient(timeout=20) as client:
        web = Web(client)
        results = []
        for c in json.loads(Path("task1-knowledge-brain/evals/vision.json").read_text()):
            row = {"url": c["url"], "parent": c["parent"], "at": now()}
            try:
                data = await web.fetch(c["url"], image=True)
                with Image.open(io.BytesIO(data.content)) as image:
                    row.update(
                        width=image.width,
                        height=image.height,
                        format=image.format,
                        hash=digest(data.content),
                    )
                    image.verify()
                row["status"] = "decoded"
            except Exception as e:
                row.update(status="failed", reason=type(e).__name__)
            results.append(row)
        Path("results/image-downloads.json").write_text(json.dumps(results, indent=2))
        print(sum(r["status"] == "decoded" for r in results), "decoded of", len(results))


if __name__ == "__main__":
    asyncio.run(main())
