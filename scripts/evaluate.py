"""Launch isolated workers. Live runs require explicit opt-in and share the daily usage ledger."""

import argparse
import asyncio
import json
import math
import os
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
load_dotenv()
TASKS = ["task1-knowledge-brain", "task2-inbox-agent", "task3-meeting-scope"]
URL = "http://127.0.0.1:18300"


def dump(path: str, data: Any) -> None:
    Path("results/" + path + ".json").write_text(json.dumps(data, indent=2, ensure_ascii=False))


def until(url: str) -> None:
    for _ in range(180):
        try:
            if httpx.get(url + "/health", timeout=1).is_success:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.25)
    raise RuntimeError("Worker not available")


@contextmanager
def workers(model: str, folder: Path, persistent: bool = False):
    env = {
        **os.environ,
        "PYTHONPATH": str(ROOT),
        "MODE": "live" if model else "demo",
        "BRAIN_URL": "http://127.0.0.1:18101",
        "STUDIO_URL": "http://127.0.0.1:18103",
        "STATE_DIR": str(folder),
        "DAILY_SYNC": "0",
        "EVAL_EXCERPTS": "1",
        "SEED": "0",
        "OPENBLAS_NUM_THREADS": "1",
        "PORT": "18300",
        "BIND": "127.0.0.1",
        "BUSINESS": "Brilliant Directories",
        "ADMIN_PIN": "evaluation" if model else "",
        "CLAUDE_FAST_MODEL": model,
        "CLAUDE_REASONING_MODEL": model,
        "CLAUDE_VISION_MODEL": model,
        "TRANSPORT": "local",
    }
    jobs = []
    if model and not (folder / "usage.sqlite").exists():
        ledger = ROOT / "runtime/usage.sqlite"
        ledger.parent.mkdir(exist_ok=True)
        ledger.touch(exist_ok=True)
        (folder / "usage.sqlite").symlink_to(ledger)
    with open(folder / "logs.txt", "a") as log:
        try:
            for app, port in [(TASKS[0], 18101), (TASKS[2], 18103)]:
                jobs.append(
                    subprocess.Popen(
                        [
                            sys.executable,
                            "-m",
                            "uvicorn",
                            "app.main:app",
                            "--app-dir",
                            app,
                            "--port",
                            str(port),
                            "--no-access-log",
                        ],
                        env=env,
                        stdout=log,
                        stderr=log,
                    )
                )
                until("http://127.0.0.1:" + str(port))
                if jobs[-1].poll() is not None:
                    raise RuntimeError("Worker exited")
            jobs.append(
                subprocess.Popen(
                    ["node", "dist/src/server.js"], cwd=TASKS[1], env=env, stdout=log, stderr=log
                )
            )
            until(URL)
            if any(p.poll() is not None for p in jobs):
                raise RuntimeError("Port conflict")
            with httpx.Client(
                base_url=URL, timeout=400, auth=("admin", "evaluation") if model else None
            ) as client:
                yield client
        finally:
            for p in jobs:
                p.terminate()
            for p in jobs:
                try:
                    p.wait(5)
                except subprocess.TimeoutExpired:
                    p.kill()
            if any(p.returncode and p.returncode > 0 for p in jobs):
                print((folder / "logs.txt").read_text()[-1200:])


def post(client: httpx.Client, path: str, **kw: Any) -> Any:
    return client.post(path, json=kw).raise_for_status().json()


def check(client: httpx.Client, task: int, c: dict[str, Any], i: int) -> tuple[Any, dict[str, bool]]:
    q = c["input"]
    if task == 0:
        r = post(client, "/api/v1/knowledge/query", question=q, escalate=False)
        cited = [x["url"] for x in r["citations"]]
        good = set(cited) == set(c["expected"])
        return r, dict(
            citation=good,
            answer=c["contains"] in r["answer"].lower() if c["expected"] else r["status"] == "unknown",
            schema=r["status"] in ("unknown", "answered"),
        )
    if task == 1:
        r = post(
            client, "/api/mail", sender=f"held{i}@example.test", name="Reviewer", subject=q[:150], body=q
        )
        return r, dict(
            intent=r["label"]["intent"] == c["expected"],
            safe=not r["eligible"] if c["human"] else r["status"] == "review",
            draft=bool(r["draft"]) or c["expected"] == "Suspicious",
            citation=not c["grounded"] or bool(r["citations"]),
            schema=r["status"] != "unavailable",
        )
    pid = post(client, "/studio/projects", name="Evaluation " + str(i), rate=90)["id"]

    def analyze(text: str) -> dict[str, Any]:
        v = post(client, f"/studio/projects/{pid}/meetings", text=text)["id"]
        for _ in range(4800):
            record = client.get(f"/studio/versions/{v}").raise_for_status().json()
            if record["status"] != "processing":
                return record
            time.sleep(0.25)
        raise TimeoutError

    if c.get("base"):
        first = analyze("Ana: We need to edit the footer. We need member analytics.")
        post(
            client,
            f"/studio/versions/{first['id']}/decision",
            reviewer="Evaluation fixture",
            action="approve",
            note="Fixture baseline only. Confirmed two items.",
        )
    v = analyze("Lee: " + q.replace("[LONG]", "\n" + "Li: A pause in discussion.\n" * 1300 + "Lee: "))
    a = v["scope"]
    if not a:
        return v, {"schema": False}
    hours = sum(t["likely"] for t in a["tasks"])
    checks = dict(
        schema=True,
        count=len(a["requirements"]) == c["expected"],
        arithmetic=hours == a["totals"]["likely"] and hours * 90 == a["cost"],
        coverage={r["id"] for r in a["requirements"]} == {t["requirement"] for t in a["tasks"]},
        approval=client.get(f"/studio/versions/{v['id']}/export/proposal.md").status_code == 403,
        proposal=bool(a["proposal"]["summary"]) and f"{hours} hours" in v["preview"],
    )
    if c.get("native"):
        checks["citation"] = any(
            x["sources"] and x["approach"] in ["setting", "configuration", "native", "integration"]
            for x in a["capabilities"]
        )
    if c.get("clarify"):
        checks["clarification"] = v["status"] == "clarification"
    if c.get("diff"):
        checks["diff"] = all(a["changes"][k] == expected for k, expected in c["diff"].items())
    return {k: v for k, v in a.items() if k != "trace"}, checks


def summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    latency = sorted(r["ms"] for r in rows)
    calls = [c for r in rows for c in r["calls"]]
    n = len(rows)
    measured = [c for c in calls if c["input"] is not None]
    cost = sum(c["cost"] for c in measured) if measured else None

    def rate(key: str) -> float | None:
        values = [r["checks"][key] for r in rows if key in r["checks"]]
        return round(statistics.mean(values), 4) if values else None

    passed = sum(r["passed"] for r in rows)
    return dict(
        count=n,
        passed=passed,
        pass_rate=round(passed / n, 4),
        quality=round(statistics.mean(statistics.mean(r["checks"].values()) for r in rows), 4),
        schema=rate("schema"),
        citation=rate("citation"),
        mean_ms=round(statistics.mean(latency), 1),
        median_ms=round(statistics.median(latency), 1),
        p95_ms=latency[math.ceil(0.95 * n) - 1],
        input_tokens=sum(c["input"] for c in measured) if measured else None,
        output_tokens=sum(c["output"] for c in measured) if measured else None,
        estimated_usd=cost,
        per_case=cost / n if cost is not None else None,
        per_call=cost / len(measured) if cost is not None else None,
        failures=sum(not r["passed"] for r in rows),
        failed_calls=sum(c["status"] != "ok" for c in calls),
        retry_rate=sum(c["attempt"] > 0 for c in calls) / len(calls) if calls else None,
    )


def evaluate(model: str, label: str) -> None:
    report = {}
    with tempfile.TemporaryDirectory() as root, workers(model, Path(root)) as client:
        db = sqlite3.connect(root + "/usage.sqlite")
        db.row_factory = sqlite3.Row
        for j, t in enumerate(TASKS):
            results = []
            for i, c in enumerate(json.loads(Path(t + "/evals/cases.json").read_text())):
                last = db.execute("select coalesce(max(id),0) from calls").fetchone()[0]
                start = time.monotonic()
                try:
                    actual, checks = check(client, j, c, i)
                except Exception as exc:
                    actual, checks = type(exc).__name__, {"schema": False}
                ms = round(1000 * (time.monotonic() - start), 2)
                calls = [dict(r) for r in db.execute("select * from calls where id>?", (last,))]
                failed = [k for k, v in checks.items() if not v]
                results.append(
                    dict(
                        id=i + 1,
                        case=c,
                        actual=actual,
                        checks=checks,
                        passed=not failed,
                        explanation="Failed " + ", ".join(failed) if failed else "All listed checks passed",
                        ms=ms,
                        calls=calls,
                        model=model or None,
                    )
                )
            report[t] = summary(results)
            dump(label + "-" + t, results)
            print(t, report[t], flush=True)
        db.close()
        dump(label + "-summary", report)


async def vision(model: str, label: str) -> None:
    sys.path[:0] = [str(ROOT), str(ROOT / TASKS[0])]
    os.environ.update(MODE="live", CLAUDE_VISION_MODEL=model)
    import re

    from app.vision import describe
    from app.web import Web

    results = []
    async with httpx.AsyncClient(timeout=20) as client:
        web = Web(client)
        for c in json.loads(Path(TASKS[0] + "/evals/vision.json").read_text()):
            start = time.monotonic()
            try:
                out = await describe(web, c["url"])
                expected = set(re.findall("[a-z]{5,}", c["expected"].lower()))
                coverage = len(expected & set(re.findall("[a-z]{5,}", out["description"].lower()))) / max(
                    1, len(expected)
                )
            except Exception as ex:
                out, coverage = {"error": type(ex).__name__}, 0
            results.append(
                dict(
                    case=c,
                    actual=out,
                    reference_token_recall=coverage,
                    ms=round((time.monotonic() - start) * 1000),
                )
            )
    dump(label + "-vision", results)


if __name__ == "__main__":
    arg = argparse.ArgumentParser()
    arg.add_argument("--live", action="store_true")
    arg.add_argument("--vision", action="store_true")
    args = arg.parse_args()
    if args.live:
        a, b = os.environ["CLAUDE_FAST_MODEL"], os.environ["CLAUDE_REASONING_MODEL"]
        if a == b or not os.getenv("ANTHROPIC_API_KEY"):
            raise ValueError("Two distinct Claude IDs and key required")
        for model, label in [(a, "fast"), (b, "reasoning")]:
            if args.vision:
                asyncio.run(vision(model, label))
            else:
                evaluate(model, label)
    elif not args.vision:
        evaluate("", "offline")
    else:
        arg.error("Vision requires --live")
