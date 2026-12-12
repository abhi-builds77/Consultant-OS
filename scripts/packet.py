"""Typeset the four assignment Markdown files in seven fixed sections."""

import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph

DEST = Path(sys.argv[1] if len(sys.argv) > 1 else "output/pdf/ConsultantOS.pdf")
DEST.parent.mkdir(exist_ok=True, parents=True)
for f, file in [("Sans", "Vera.ttf"), ("Bold", "VeraBd.ttf")]:
    pdfmetrics.registerFont(TTFont(f, file))
canvas = Canvas(str(DEST), pagesize=A4)
canvas.setTitle("ConsultantOS | Capstone review copy")
W, H = A4
M = 48
width = W - 2 * M
ink = "#1e223a"
violet = "#6040da"
muted = "#575e72"


def label(x, y, s, size=10, color=ink, font="Sans"):
    canvas.setFillColor(HexColor(color))
    canvas.setFont(font, size)
    canvas.drawString(x, y, s)


def box(x, y, w, h, color, r=6):
    canvas.setFillColor(HexColor(color))
    canvas.roundRect(x, y, w, h, r, fill=1, stroke=0)


def diagram(y):
    box(M, y - 126, width, 126, "#f5f3ff")
    left = M + 16
    for col, (a, b) in enumerate(
        [("Inbox Agent", "TypeScript"), ("Meeting Studio", "Python"), ("Knowledge Brain", "Python")]
    ):
        x = left + col * 165
        box(x, y - 57, 137, 40, "#ffffff")
        label(x + 9, y - 33, a, 10.2, violet, "Bold")
        label(x + 9, y - 46, b, 8, muted)
        if col < 2:
            label(x + 140, y - 39, "-->", 10, violet)
    canvas.setStrokeColor(HexColor(violet))
    canvas.line(left + 70, y - 57, left + 70, y - 71)
    canvas.line(left + 70, y - 71, left + 400, y - 71)
    canvas.line(left + 400, y - 71, left + 400, y - 57)
    canvas.line(left + 396, y - 62, left + 400, y - 57)
    canvas.line(left + 404, y - 62, left + 400, y - 57)
    label(
        left, y - 91, "HTTP links the three services. Each owns a separate SQLite database.", 9, ink, "Bold"
    )
    label(left, y - 108, "All three use Claude in live mode and share one usage ledger.", 9, muted)
    return y - 136


def render(text, y, sz):
    code = False
    mermaid = False
    header = False
    for line in text.splitlines():
        if line.startswith("```"):
            if mermaid:
                y = diagram(y)
            mermaid = "mermaid" in line
            code = not code
            continue
        if mermaid or not line.strip():
            continue
        if line.startswith("|"):
            if "---" in line:
                continue
            cells = line.strip("|").split("|")
            box(M, y - 24, width, 23, "#f2f0ff" if not header else "#f7f8fb", 2)
            for x, c in zip([12, 165, 245, 330, 420], cells, strict=True):
                label(
                    M + x,
                    y - 16,
                    c.strip(),
                    9.2,
                    violet if not header else ink,
                    "Bold" if not header else "Sans",
                )
            y -= 25
            header = True
            continue
        if header:
            y -= 14
            header = False
        h1 = line.startswith("# ")
        h2 = line.startswith("## ")
        value = escape(re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line.lstrip("# ")))
        value = re.sub(r"`([^`]+)`", r'<font face="Courier" color="#4936a3">\1</font>', value)
        face = "Bold" if h1 or h2 else "Courier" if code else "Sans"
        size = 19 if h1 else 12.2 if h2 else 9.1 if code else sz
        style = ParagraphStyle(
            "body",
            fontName=face,
            fontSize=size,
            leading=size * 1.44,
            textColor=HexColor(ink if not h2 else violet),
        )
        if h2:
            y -= 5
        par = Paragraph(value, style)
        _, height = par.wrap(width - (22 if code else 0), H)
        y -= height
        if code:
            box(M, y - 2, width, height + 4, "#f2f1fa", 2)
        par.drawOn(canvas, M + (11 if code else 0), y)
        y -= 12 if h1 else 4 if code else 7
    return y


page = 0
for src, title in [
    ("README", "GETTING STARTED"),
    ("DESIGN", "PRODUCT DESIGN"),
    ("EVALS", "EVALUATION"),
    ("AI_LOG", "AI USE"),
]:
    for block in Path(src + ".md").read_text().split("<!-- page -->"):
        page += 1
        box(M, H - 56, 18, 18, violet, 5)
        label(M + 5, H - 51, "C", 10, "#ffffff", "Bold")
        label(M + 26, H - 52, "ConsultantOS", 11, ink, "Bold")
        label(W - M - 115, H - 52, title, 8, violet, "Bold")
        canvas.setStrokeColor(HexColor("#e3e0f0"))
        canvas.line(M, H - 69, W - M, H - 69)
        canvas.line(M, 51, W - M, 51)
        label(M, 32, "CAPSTONE   /   REVIEW COPY", 8, muted, "Bold")
        label(W - M - 34, 32, f"{page:02d} / 07", 8, muted)
        bottom = render(block, H - 88, 10.3 if src == "EVALS" else 11.0)
        print(src, page, "bottom", int(bottom))
        if bottom < 50:
            raise ValueError("Page overflow")
        canvas.showPage()
assert page == 7
canvas.save()
