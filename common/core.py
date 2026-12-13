import base64
import hashlib
import hmac
import json
import os
import sqlite3
import time
from collections import defaultdict, deque
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.getenv("STATE_DIR", ROOT / "runtime"))
DATA.mkdir(parents=True, exist_ok=True)
LIVE = os.getenv("MODE", "demo") == "live"
BUSINESS = os.getenv("BUSINESS", "Brilliant Directories")


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def digest(s: bytes | str) -> str:
    return hashlib.sha256(s if isinstance(s, bytes) else s.encode()).hexdigest()


def db(name: str) -> sqlite3.Connection:
    con = sqlite3.connect(
        DATA / (name + ".sqlite"), timeout=15, isolation_level=None, check_same_thread=False
    )
    con.row_factory = sqlite3.Row
    con.executescript("PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON;")
    return con


def log(event: str, **kw: Any) -> None:
    print(json.dumps(dict(at=now(), event=event, **kw)), flush=True)


def auth_headers() -> dict[str, str]:
    pin = os.getenv("ADMIN_PIN", "")
    return {"Authorization": "Basic " + base64.b64encode(("admin:" + pin).encode()).decode()} if pin else {}


def guard(app: FastAPI) -> None:
    clients: dict[str, deque[float]] = defaultdict(deque)

    @app.middleware("http")
    async def protect(request: Request, call_next: Any) -> Any:
        expected = auth_headers().get("Authorization", "")
        if request.url.path != "/health" and (LIVE or expected):
            if not expected or not hmac.compare_digest(
                expected.encode(), request.headers.get("authorization", "").encode()
            ):
                return JSONResponse(
                    {"detail": "Administrator access required"}, 401, headers={"WWW-Authenticate": "Basic"}
                )
        start = time.monotonic()
        queue = clients[request.client.host if request.client else "unknown"]
        while queue and start - queue[0] > 60:
            queue.popleft()
        if len(queue) > 500:
            return JSONResponse({"detail": "Slow down"}, 429)
        queue.append(start)
        if int(request.headers.get("content-length", "0")) > 2100000:
            return JSONResponse({"detail": "Too large"}, 413)
        if request.method != "GET" and request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse({}, 403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "private, no-store"
        log(
            "request",
            route=getattr(request.scope.get("route"), "path", "none"),
            status=response.status_code,
            ms=round(1000 * (time.monotonic() - start)),
        )
        return response

    @app.exception_handler(Exception)
    async def safe(_: Request, error: Exception) -> JSONResponse:
        log("failure", kind=type(error).__name__)
        return JSONResponse({"detail": "Operation failed. Check configuration and retry."}, 503)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, error: RequestValidationError) -> JSONResponse:
        fields = ", ".join(".".join(map(str, e["loc"][1:]))[:80] for e in error.errors()[:3])
        return JSONResponse(
            {"detail": "Check the format and limits for " + (fields or "this request")}, 422
        )
