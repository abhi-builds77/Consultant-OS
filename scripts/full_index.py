"""Run the locked knowledge cases on an already-synced local demo. No model use."""

import json
import time
from pathlib import Path

import httpx
from evaluate import check, dump, summary

with httpx.Client(base_url="http://127.0.0.1:8101", timeout=60) as client:
    stats = client.get("/api/v1/knowledge/stats").raise_for_status().json()
    if stats["live"] or stats["articles"] <= 30:
        raise RuntimeError("Use the fully synced demo instance")
    rows = []
    for i, case in enumerate(json.loads(Path("task1-knowledge-brain/evals/cases.json").read_text())):
        start = time.monotonic()
        actual, checks = check(client, 0, case, i)
        rows.append(
            dict(
                id=i + 1,
                case=case,
                checks=checks,
                passed=all(checks.values()),
                citations=[h["url"] for h in actual["citations"]],
                status=actual["status"],
                ms=round(1000 * (time.monotonic() - start), 2),
                calls=[],
            )
        )
    result = summary(rows)
    print(result)
    dump("full-index", dict(articles=stats["articles"], summary=result, rows=rows))
