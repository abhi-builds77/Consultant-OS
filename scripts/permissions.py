"""Exercise simulated delivery and style learning on disposable HTTP services."""

import json
import tempfile
from pathlib import Path

from evaluate import post, workers

with tempfile.TemporaryDirectory() as root, workers("", Path(root)) as c:

    def email(i: int) -> dict:
        return post(
            c,
            "/api/mail",
            sender=f"operator{i}@example.test",
            subject="Footer",
            body="How do I edit the footer?",
        )

    def send(m: dict, text: str) -> None:
        post(c, "/api/mail/" + m["id"], action="send", text=text)

    def snapshot() -> dict:
        return c.get("/api/workspace").json()["policies"][0]

    audit = []
    for i in range(20):
        m = email(i)
        assert m["status"] == "review"
        send(m, m["draft"])
        key = m["key"]
        attempt = c.post("/api/policy", json={"key": key, "action": "enable"})
        assert attempt.status_code == (200 if i == 19 else 409)
        audit.append(
            dict(human_approvals=i + 1, enable_status=attempt.status_code, enabled=snapshot()["enabled"])
        )
    automatic = email(21)
    assert automatic["status"] == "automatic" and snapshot()["streak"] == 20
    post(c, "/api/policy", action="stop")
    assert email(22)["status"] == "review"
    post(c, "/api/mail/" + automatic["id"], action="negative", feedback="Wrong category")
    assert snapshot()["streak"] == 0 and not snapshot()["enabled"]
    for i in [23, 24]:
        m = email(i)
        send(m, m["draft"].replace("Hello", "Hi"))
    post(c, "/api/policy", key=key, action="test")
    report = snapshot()["result"]
    assert report["passed"]
    post(c, "/api/policy", key=key, action="approve")
    assert email(25)["draft"].startswith("Hi")
    post(c, "/api/policy", key=key, action="rollback")
    assert email(26)["draft"].startswith("Hello")
    Path("results/permissions.json").write_text(
        json.dumps(
            dict(
                boundary=audit,
                automatic=automatic["status"],
                kill_switch=True,
                revoked=True,
                style=report,
                rollback=True,
            ),
            indent=2,
        )
    )
    print("19 denied, 20 enabled, simulation, kill switch, revocation, style change and rollback verified.")
