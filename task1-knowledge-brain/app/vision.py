import base64
import io
import os
from typing import Any

from PIL import Image
from pydantic import BaseModel, Field

from common.core import ROOT, digest
from common.model import ask

from .store import con, rows
from .web import Web


class Screen(BaseModel):
    description: str = Field(min_length=5, max_length=3000)


async def describe(web: Web, url: str) -> dict[str, Any]:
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
    key = digest(res.content + os.getenv("CLAUDE_VISION_MODEL", "").encode())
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
            {"task": "Describe screenshot"},
            trace,
            block,
        )
        con.execute(
            "insert or ignore into vision values(?,?,?)", (key, result.description, trace[-1]["model"])
        )
        cached = rows("select * from vision where hash=?", key)
    return dict(status="analyzed", **cached[0])
