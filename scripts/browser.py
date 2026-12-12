"""Smoke test with temporary state, no paid services. Requires Chromium."""

import shutil
import tempfile
from pathlib import Path

from evaluate import URL, post, workers
from playwright.sync_api import sync_playwright


def main() -> None:
    with tempfile.TemporaryDirectory() as root, sync_playwright() as pw:
        work = Path(root)
        with workers("", work) as c:
            record = post(
                c,
                "/api/mail",
                sender="jess@example.test",
                subject="Footer",
                body="How do I edit the footer?",
            )
            assert record["citations"]
            b = pw.chromium.launch(executable_path=shutil.which("chromium"), args=["--no-sandbox"])
            page = b.new_page(viewport={"width": 1280, "height": 900})
            page.set_default_timeout(13000)
            errors = []
            page.on("pageerror", lambda err: errors.append(str(err)))
            page.on("dialog", lambda d: d.accept())

            def click(label: str) -> None:
                page.get_by_text(label, exact=True).first.click()

            try:
                page.goto(URL)
                page.locator(".ask input").fill("Which alpaca handles moonlight support?")
                page.locator(".ask button").click()
                click("Review ticket #1")
                page.locator("[name=expert]").fill("Local reviewer")
                page.locator("[name=answer]").fill("The duty officer covers moonlight support.")
                click("Approve & index")
                page.get_by_text("resolved", exact=True).first.wait_for()
                page.locator('nav a[href="/inbox"]').click()
                click("Footer")
                page.locator("[name=text]").fill("Hi, please check the menu manager. Thanks.")
                click("Approve & simulate")
                page.get_by_text("Flag negative feedback").wait_for()
                click("Meeting Studio")
                click("New project")
                page.locator("[name=name]").fill("Harbor")
                click("Create project")
                page.select_option("#samples", "01-discovery")
                click("Analyze meeting")
                page.locator("[name=reviewer]").fill("Operator")
                page.locator("[name=note]").fill("Exclude public identities and defer live maps.")
                click("Approve version")
                page.get_by_text("Approved exports").wait_for()
                click("Add meeting")
                page.select_option("#samples", "02-follow-up")
                click("Analyze meeting")
                click("Comparison")
                page.locator(".compare").wait_for()
                assert "R004" in page.locator("main").inner_text()
                for width in [390, 1366]:
                    page.set_viewport_size({"width": width, "height": 900})
                    for path in [
                        "/",
                        "/knowledge/library",
                        "/inbox",
                        "/inbox/learning",
                        "/inbox/automation",
                        "/inbox/audit",
                        "/review",
                        "/evaluations",
                        "/settings",
                        "/studio/1/2",
                    ]:
                        page.goto(URL + path)
                        page.locator("h1").wait_for()
                        assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth"), (
                            path,
                            width,
                        )
                assert not errors, errors
                assert c.get("/studio/versions/2/export/proposal.md").status_code == 403
                pdf = c.get("/studio/versions/1/export/proposal.pdf").raise_for_status().content
                assert pdf.startswith(b"%PDF")
                Path("/tmp/pdfs/proposal.pdf").write_bytes(pdf)
            except Exception:
                print(page.locator("body").inner_text()[-1400:], errors)
                raise
            finally:
                b.close()
        with workers("", work) as restarted:
            assert restarted.get("/api/workspace").json()["mails"][0]["status"] == "sent"
            assert restarted.get("/studio/versions/1").json()["status"] == "approved"
            assert (
                post(
                    restarted, "/api/v1/knowledge/query", question="Which alpaca handles moonlight support?"
                )["status"]
                == "answered"
            )
        print("Browser checks, export guard and three-service persistence passed")


if __name__ == "__main__":
    Path("/tmp/pdfs").mkdir(exist_ok=True)
    main()
