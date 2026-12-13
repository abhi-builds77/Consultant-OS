import csv
import io
from html import escape
from typing import Any

from agents.contracts import Scope
from fastapi import HTTPException, Response
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


def lines(values: list[str]) -> list[str]:
    return ["- " + v.replace("\n", " ") for v in values] or ["None recorded."]


def render(name: str, version: int, s: Scope, kind: str, decision: str = "") -> str:
    titles = {
        "scope": "Scope of work",
        "tasks": "Developer estimate",
        "proposal": "Client proposal",
        "changes": "Change request",
    }
    if kind not in titles:
        raise HTTPException(404)
    total = s.totals
    text = [
        f"# {titles[kind]}",
        f"{name} / Version {version}",
        f"{total['likely']:g} hours likely ({total['low']:g}–{total['high']:g} range) at USD {s.rate:,.2f}/hour. Estimated total USD {s.cost:,.2f}.",
    ]
    if kind in ("changes", "proposal") and s.previous:
        text += [
            "## Change from approved version " + str(s.previous),
            f"{s.delta_hours:+g} hours / USD {s.delta_cost:+,.2f}. Additional quote USD {s.additional:,.2f}.",
        ]
        for k, v in s.changes.items():
            text += [k.capitalize() + " — " + (", ".join(v) or "None")]
    if kind == "tasks":
        for t in s.tasks:
            text += [
                f"## {t.id} / {t.requirement} / {t.complexity}",
                t.description,
                "Approach — " + next(c.approach for c in s.capabilities if c.id == t.requirement),
                f"Hours low / likely / high — {t.low} / {t.likely} / {t.high}",
                "Depends on " + (", ".join(t.dependencies) or "no prior work"),
                *lines(t.risks + t.assumptions),
            ]
    else:
        text += [
            s.proposal.summary,
            "## Objectives",
            *lines(s.discovery.objectives),
            *(["## Customer problems", *lines(s.discovery.problems)] if s.discovery.problems else []),
            *(["## Business rules", *lines(s.discovery.rules)] if s.discovery.rules else []),
            "## Deliverables and acceptance",
        ]
        for r in s.requirements:
            cap = next(c for c in s.capabilities if c.id == r.id)
            text += [f"### {r.id} / {cap.approach} / {r.kind}", r.text, "Acceptance — " + r.acceptance]
            if kind == "scope":
                text += [
                    f"Original evidence — meeting {r.meeting}, line {r.line}"
                    + (" · revised by reviewer" if r.edited else ""),
                    cap.reason,
                    *lines([c.url for c in cap.sources]),
                ]
            if r.dependencies:
                text += ["Dependencies", *lines(r.dependencies)]
        for label, values in [
            ("Constraints", s.discovery.constraints),
            ("Milestones", s.proposal.milestones),
            ("Exclusions", s.proposal.exclusions),
            ("Assumptions", s.proposal.assumptions + s.discovery.assumptions),
            ("Risks", s.proposal.risks + s.discovery.risks),
        ]:
            text += ["## " + label, *lines(values)]
        if kind == "scope" and s.review.questions:
            text += ["## Clarifications for review", *lines(s.review.questions)]
        if decision:
            text += ["## Review decisions", decision]
        text += [
            "## Acceptance",
            "Work begins after written client acceptance. Changes require a separate review and sign-off.",
        ]
    return "\n\n".join(x for x in text if x)


def file(name: str, version: int, s: Scope, kind: str, fmt: str, decision: str) -> Response:
    text = render(name, version, s, kind, decision)
    headers = {"Content-Disposition": f'attachment; filename="{kind}-v{version}.{fmt}"'}
    if fmt == "md":
        return Response(text, media_type="text/markdown", headers=headers)
    if fmt == "csv" and kind == "tasks":
        out = io.StringIO()
        writer = csv.writer(out)

        def clean(x: Any) -> str:
            v = str(x)
            return "'" + v if v.lstrip().startswith(("=", "+", "-", "@")) else v

        writer.writerow(
            list(type(s.tasks[0]).model_fields.keys())
            if s.tasks
            else ["id", "requirement", "description", "dependencies", "low", "likely", "high"]
        )
        for t in s.tasks:
            writer.writerow([clean(x) for x in t.model_dump().values()])
        writer.writerow(["Total", "", "", "", s.totals["low"], s.totals["likely"], s.totals["high"]])
        return Response(out.getvalue(), media_type="text/csv", headers=headers)
    if fmt != "pdf":
        raise HTTPException(422)
    pdf = io.BytesIO()
    styles = getSampleStyleSheet()
    pdfmetrics.registerFont(TTFont("Vera", "Vera.ttf"))
    pdfmetrics.registerFont(TTFont("VeraBold", "VeraBd.ttf"))
    for style_id in ("Heading1", "Heading2", "Heading3", "BodyText"):
        style = styles[style_id]
        style.fontName = "Vera" if style_id == "BodyText" else "VeraBold"
        style.textColor = HexColor("#222541" if style_id != "Heading3" else "#6242bf")
        style.spaceAfter = 3
        style.spaceBefore = 8 if style_id != "BodyText" else 2
        if style_id == "BodyText":
            style.leading = 14
        if style_id == "Heading2":
            style.fontSize = 13
        if style_id == "Heading3":
            style.fontSize = 11
    story = []
    for line in text.split("\n\n"):
        level = len(line) - len(line.lstrip("#"))
        style = styles["Heading" + str(level)] if level in (1, 2, 3) else styles["BodyText"]
        story.extend([Paragraph(escape(line.lstrip("# ")), style), Spacer(1, 2)])

    def footer(canvas: Any, doc: Any) -> None:
        canvas.setStrokeColor(HexColor("#d8d2f7"))
        canvas.line(72, 54, 523, 54)
        canvas.setFont("Vera", 9)
        canvas.setFillColorRGB(0.34, 0.28, 0.65)
        canvas.drawString(72, 38, "ConsultantOS   /   Approved   /   " + str(doc.page))

    SimpleDocTemplate(pdf, pagesize=A4, title=kind).build(story, onFirstPage=footer, onLaterPages=footer)
    return Response(pdf.getvalue(), media_type="application/pdf", headers=headers)
