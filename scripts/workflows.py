"""Exercise revisions, cross-module links and file ingestion in a disposable browser workspace."""

import shutil
import tempfile
from pathlib import Path

from evaluate import URL, post, workers
from playwright.sync_api import sync_playwright
from reportlab.pdfgen.canvas import Canvas


def main() -> None:
    with tempfile.TemporaryDirectory() as folder, workers("", Path(folder)) as c, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"), args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 1350, "height": 860})
        page.set_default_timeout(12000)
        page.on("dialog", lambda d: d.accept())
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        mail = post(
            c, "/api/mail", sender="case@example.test", subject="Footer", body="How do I edit the footer?"
        )

        def click(s: str) -> None:
            page.get_by_text(s, exact=True).first.click()

        def field(name: str, value: str) -> None:
            page.locator("dialog [name=" + name + "]").fill(value)

        def decision() -> None:
            page.locator("[name=reviewer]").fill("QA operator")
            page.locator("main [name=note]").fill("Check brand guidelines before launch.")
            click("Approve version")
            page.get_by_text("Approved exports", exact=True).wait_for()

        try:
            page.goto(URL + "/knowledge/chat")
            click("My customers cannot pay for their membership.")
            page.locator(".cite").first.wait_for()
            page.screenshot(path="/tmp/payment.png")
            click("New chat")
            page.locator(".starters").wait_for()
            page.locator(".history button").first.click()
            page.locator(".cite").first.wait_for()
            click("Add document")
            pdf = Path(folder) / "Operations handbook.pdf"
            canvas = Canvas(str(pdf))
            canvas.drawString(60, 680, "Blue jay requests go to the morning shift.")
            canvas.save()
            page.locator("#knowledgeFile").set_input_files(str(pdf))
            click("Index document")
            page.get_by_text("Operations handbook", exact=True).wait_for()
            answer = post(c, "/api/v1/knowledge/query", question="Blue jay requests", kind="custom")
            assert "morning shift" in answer["answer"]
            page.goto(URL + "/inbox/message/" + mail["id"])
            click("Link to project")
            click("New project")
            field("name", "Cedar")
            click("Create project")
            page.get_by_text("Linked conversations", exact=True).wait_for()
            page.locator("[name=text]").fill("Cleo: We need to edit the footer.")
            click("Analyze meeting")
            decision()
            click("Edit version")
            field("r0", "Edit the footer and update contact links.")
            field("a0", "All links open the intended page.")
            field("t0", "Update the footer links in staging.")
            field("m0", "1.5")
            field("rate", "100")
            field("summary", "Update the footer to help visitors find support.")
            field("editor", "Demo consultant")
            field("note", "Include contact links")
            assert "$175.00" in page.locator("#subtotal").inner_text()
            click("Save new version")
            page.get_by_text("Scope v2", exact=True).wait_for()
            assert c.get("/studio/versions/2/export/proposal.pdf").status_code == 403
            assert c.get("/studio/versions/1/export/proposal.pdf").status_code == 200
            assert c.get("/studio/versions/1").json()["scope"]["cost"] == 112.5
            new = c.get("/studio/versions/2").json()["scope"]
            assert (
                new["cost"] == 175 and new["delta_cost"] == 62.5 and new["changes"]["modified"] == ["R001"]
            )
            page.screenshot(path="/tmp/review.png")
            decision()
            assert c.get("/studio/versions/1/export/proposal.pdf").status_code == 403
            assert "find support" in c.get("/studio/versions/2/export/proposal.md").text
            assert (
                c.post(
                    "/api/mail/" + mail["id"],
                    json={"action": "dispatch", "recipient": mail["sender"], "text": "x"},
                ).status_code
                == 409
            )
            for path in [
                "/knowledge/chat",
                "/knowledge/sync",
                "/inbox/message/" + mail["id"],
                "/studio/1/2",
            ]:
                page.set_viewport_size({"width": 390, "height": 850})
                page.goto(URL + path)
                page.locator("h1").wait_for()
                assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth"), path
            assert not errors, errors
        except Exception:
            print(page.locator("body").inner_text()[-1100:], errors)
            page.screenshot(path="/tmp/failed.png")
            raise
        finally:
            browser.close()
    print(
        "Verified session history, PDF ingestion, project link, immutable draft, pricing, renewed approval and mobile layouts."
    )


if __name__ == "__main__":
    main()
