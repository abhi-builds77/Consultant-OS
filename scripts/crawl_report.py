"""Record measured sync and retrieval pointers, without republishing the full help center."""

import json
import time
from pathlib import Path

from app.search import engine
from app.store import con, rows

doc = rows("select * from history order by id desc limit 1")[0]
doc["counts"] = json.loads(doc["counts"])
doc["documents"] = rows(
    "select count(*) articles,sum(json_array_length(meta,'$.images')) image_refs from docs where kind='article'"
)[0]
checks = []
for question in [
    "How do I import members via CSV?",
    "How do I edit the footer?",
    "How to access webmail through the admin area?",
]:
    t = time.monotonic()
    hit = engine.search(question, 1)[0]
    checks.append(dict(question=question, url=hit["url"], ms=round((time.monotonic() - t) * 1000, 2)))
doc["checks"] = checks
doc["vectors"] = con.execute("select count(*) from chunks where vector is not null").fetchone()[0]
doc["vision"] = "not run"
print(doc)
Path("results/crawl.json").write_text(json.dumps(doc, indent=2))
