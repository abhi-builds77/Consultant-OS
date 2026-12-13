import os
import tempfile

os.environ.update(STATE_DIR=tempfile.mkdtemp(), MODE="demo")
from unittest.mock import patch

import httpx
import pytest
from agents.contracts import Task
from agents.workflow import merge, parse, parts, reduce_windows
from app.main import app
from fastapi.testclient import TestClient


def test_long_window():
    text = (
        "Ana: We need red shoes.\n"
        + "Taylor: All right.\n" * 5000
        + "Rae: We need red shoes. We must display green hats. Maybe a blog?"
    )
    windows = parts(text)
    assert len(windows) > 8
    d = reduce_windows([parse(w) for w in windows])
    assert len(merge(d, [], 3)[0]) == 2 and d.questions


def test_invalid():
    with pytest.raises(ValueError):
        Task(
            id="a",
            requirement="R",
            description="work",
            low=9,
            likely=3,
            high=5,
            complexity="low",
            risks=[],
            assumptions=[],
        )


def test_flow():
    c = TestClient(app)
    p = c.post("/projects", json={"name": "Demo"}).json()["id"]
    endpoint = f"/projects/{p}/meetings"

    async def mock(self, url, json):
        assert url.endswith("/api/v1/knowledge/query")
        return httpx.Response(
            200,
            json={
                "status": "answered",
                "answer": "Menu Manager",
                "confidence": 0.9,
                "citations": [dict(title="Footer", url="https://example.org", excerpt="Menu Manager")],
            },
            request=httpx.Request("POST", url),
        )

    with patch("httpx.AsyncClient.post", mock):
        id = c.post(
            endpoint, json={"text": "Pia: We need footer links. We want a custom bridge. Maybe a blog?"}
        ).json()["id"]
        url = f"/versions/{id}"
        v = c.get(url).json()
        assert v["status"] == "clarification"
        assert v["scope"]["capabilities"][0]["approach"] == "configuration"
        assert c.get(url + "/export/proposal.pdf").status_code == 403
        decision = dict(action="approve", reviewer="Sam")
        assert c.post(url + "/decision", json=decision).status_code == 422
        decision["note"] = "No blog, proceed as scoped."
        assert c.post(url + "/decision", json=decision).is_success
        assert c.get(url + "/export/proposal.pdf").content.startswith(b"%PDF")
        assert c.get(url + "/export/tasks.csv").is_success
        second = c.post(
            endpoint, json={"text": "Pia: Change R001 to a compact footer. Remove R002. We need analytics."}
        ).json()["id"]
        other = f"/versions/{second}"
        follow = c.get(other).json()["scope"]
        assert (
            follow["changes"]["removed"] == ["R002"]
            and follow["changes"]["modified"] == ["R001"]
            and follow["changes"]["new"] == ["R003"]
        )
        assert follow["delta_cost"] == (follow["totals"]["likely"] - v["scope"]["totals"]["likely"]) * 90
        assert c.post(other + "/decision", json=decision).is_success
        assert c.get(url).json()["status"] == "superseded"
        assert c.get(url + "/export/tasks.csv").status_code == 403
        assert c.post(other + "/decision", json=decision).status_code == 409
    assert c.post(f"/projects/{p}/upload", files={"file": ("bad.exe", b"bad")}).status_code == 422


def test_conflict():
    d = parse([(1, "Client: We need a map. Remove the map.")])
    assert merge(d, [], 1)[0] and d.conflicts


async def test_brain_failure_does_not_claim_feature(monkeypatch):
    from agents import workflow

    async def unavailable(_q):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(workflow, "product", unavailable)
    outcome = await workflow.Workflow(lambda *_: None).run(
        "Client: We need an invoice portal.", 55, None, None, 50
    )
    assert outcome.capabilities[0].approach == "investigate"
    assert outcome.review.questions and outcome.totals["likely"] == 5


def test_vague_search_and_dependencies():
    discovery = parse([(1, "Client: We need to make the website search better.")])
    assert not merge(discovery, [], 1)[0]
    assert "filters" in discovery.questions[0] and "mobile" in discovery.questions[0]
    rule = parse([(1, "Pia: We need private profiles without showing addresses.")])
    assert rule.needs[0].action == "add" and rule.needs[0].kind == "non-functional"
