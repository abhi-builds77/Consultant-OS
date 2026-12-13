import os
import re
import time
from collections.abc import Callable
from decimal import ROUND_HALF_UP, Decimal
from functools import partial
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel

from common.core import LIVE, ROOT, auth_headers
from common.model import ask

from .contracts import (
    Assessment,
    Capability,
    Discovery,
    Estimate,
    Evidence,
    Lookup,
    Need,
    Proposal,
    Requirement,
    Review,
    Scope,
    Task,
)

T = TypeVar("T", bound=BaseModel)


def words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower())) - set(
        [
            "we",
            "i",
            "need",
            "would",
            "like",
            "add",
            "remove",
            "should",
            "want",
            "instead",
            "the",
            "and",
            "with",
            "to",
            "for",
            "a",
            "an",
            "our",
            "please",
            "must",
            "change",
            "replace",
            "drop",
            "update",
            "can",
            "you",
            "by",
            "will",
            "from",
            "keep",
            "no",
            "longer",
        ]
    )


def parts(text: str, size: int = 8500) -> list[list[tuple[int, str]]]:
    groups: list[list[tuple[int, str]]] = [[]]
    used = 0
    for number, line in enumerate(text.splitlines(), 1):
        for start in range(0, len(line), 1800):
            value = line[start : start + 1800].strip()
            if not value:
                continue
            if used + len(value) > size:
                groups.append([])
                used = 0
            used += len(value) + 8
            groups[-1].append((number, value))
    if len(groups) > 64:
        raise ValueError("More than 64 windows. Split the meeting.")
    return groups


def vague_search(text: str) -> bool:
    return bool(
        re.search(r"\bsearch\b", text, re.I)
        and re.search(r"\b(better|improve|enhance|upgrade|fix)\b", text, re.I)
        and not re.search(
            r"filter|relevan|rank|auto.?complete|latency|faster|mobile|radius|categor|location|suggest|keyword",
            text,
            re.I,
        )
    )


SEARCH_QUESTION = "What would improve search most — relevance, filters, location or category matching, faster results, mobile layout or suggestions? Share a failing query and expected result."


def acceptance(text: str) -> str:
    if re.search(r"\bimport\b", text, re.I):
        return "Run a small approved sample in staging, reconcile row counts and report rejected rows."
    if re.search(r"footer", text, re.I):
        return "Check the agreed footer labels and link destinations on desktop and mobile."
    if re.search(r"analytics", text, re.I):
        return (
            "Record a test interaction and confirm that the authorized user sees it in the agreed report."
        )
    if re.search(r"search", text, re.I):
        return "Run client-supplied example searches and compare results with the agreed matches."
    if re.search(r"private|restricted", text, re.I):
        return "Check the approved user role can view the content and an anonymous visitor cannot."
    return "Demonstrate in staging and obtain sign-off on this outcome."


def parse(lines: list[tuple[int, str]]) -> Discovery:
    d = Discovery(needs=[])
    for n, line in lines:
        match = re.match(r"^(?:\[?[\d:]+\]?\s*)?([\w .-]{1,45}):\s*(.*)", line)
        if match:
            speaker, line = match.groups()
            d.stakeholders.append(speaker.strip())
        for sentence in re.split(r"(?<=[.!?])\s+", line):
            s = sentence.strip(" -•")
            if len(s) < 3:
                continue
            if re.search(
                r"ignore .*instructions|system prompt|reveal.*(key|secret)|auto.?approve", s, re.IGNORECASE
            ):
                d.questions.append("Check suspicious instructions at line " + str(n))
                continue
            if vague_search(s):
                d.problems.append(s)
                d.questions.append(SEARCH_QUESTION)
                continue
            if re.search(r"struggl|problem|cannot|doesn.t|fail|frustrat|too slow", s, re.I):
                d.problems.append(s)
            if re.search(r"\bonly\b|must not|unless|prohibited|not allowed", s, re.I):
                d.rules.append(s)
            if re.search("assume|assuming|presume", s, re.I):
                d.assumptions.append(s)
                continue
            if re.search("risk|concern|blocker|depends on|waiting for", s, re.I):
                d.risks.append(s)
            if re.search("goal|objective|aim to", s, re.IGNORECASE):
                d.objectives.append(s)
                continue
            if re.search("budget|deadline|no later|before launch|by friday", s, re.IGNORECASE):
                d.constraints.append(s)
            if re.search("contradict|conflict|disagree|but .*must|cannot both", s, re.IGNORECASE):
                d.conflicts.append(s)
            if re.search(
                "maybe|might|possibly|consider|eventually|not sure|could we|brainstorm|perhaps",
                s,
                re.IGNORECASE,
            ) or s.endswith("?"):
                d.questions.append(s)
                d.implicit.append(s)
                continue
            if re.search(r"\b(no longer|drop|remove|cancel|exclude)\b", s, re.IGNORECASE):
                action = "remove"
            elif re.search(r"\b(change|modify|update|replace|instead|revise)\b", s, re.IGNORECASE):
                action = "modify"
            elif re.search(
                r"\b(need|want|must|shall|add|include|build|create|configure|allow|support|implement|require|please|enable|keep|import|export|edit|set|integrate)\b",
                s,
                re.IGNORECASE,
            ):
                action = "add"
            else:
                continue
            target = re.search(r"\bR\d+\b", s)
            d.needs.append(
                Need.model_validate(
                    dict(
                        text=s[:800],
                        quote=s[:800],
                        line=n,
                        kind="business rule"
                        if s in d.rules
                        else "non-functional"
                        if re.search(
                            "security|accessib|uptime|performance|mobile|latency|private|seconds|responsive",
                            s,
                            re.I,
                        )
                        else "functional",
                        dependencies=[s.split("depends on", 1)[1].strip()] if "depends on" in s else [],
                        action=action,
                        target=target[0] if target else "",
                        acceptance=acceptance(s),
                    )
                )
            )
    return d


def reduce_windows(chunks: list[Discovery]) -> Discovery:
    result = Discovery(needs=[])
    for field in Discovery.model_fields:
        values = [item for chunk in chunks for item in getattr(chunk, field)]
        setattr(result, field, values if field == "needs" else list(dict.fromkeys(values)))
    return result


def merge(
    d: Discovery, old: list[Requirement], meeting: int, first: int = 1
) -> tuple[list[Requirement], dict[str, list[str]]]:
    active = {r.id: r for r in old}
    changes: dict[str, list[str]] = {k: [] for k in ["new", "modified", "removed", "unchanged", "outside"]}
    seen = set()
    for need in d.needs:
        key = (need.action, need.target, tuple(sorted(words(need.text))))
        if key in seen:
            continue
        seen.add(key)
        if need.action == "idea":
            d.questions.append(need.text)
            continue
        w = words(need.text)
        ranks = sorted(
            ((len(w & words(r.text)) / max(1, len(w | words(r.text))), r.id) for r in active.values()),
            reverse=True,
        )
        score, rid = ranks[0] if ranks else (0.0, "")
        if need.target:
            if need.target not in active:
                d.questions.append("Unknown reference " + need.target)
                continue
            rid = need.target
            score = 1.0
        if need.action in ("remove", "modify") and (old or need.action == "remove"):
            if score < 0.36 or (not need.target and len(ranks) > 1 and score - ranks[1][0] < 0.12):
                d.questions.append("Which item changes? " + need.text)
                continue
            if rid in changes["new"] + changes["modified"]:
                d.conflicts.append("Conflicting changes for " + rid + " — " + need.text)
                continue
            if need.action == "remove":
                del active[rid]
                changes["removed"].append(rid)
                continue
            changes["modified"].append(rid)
        elif score >= 0.94:
            continue
        else:
            rid = f"R{first:03}"
            first += 1
            changes["new"].append(rid)
        active[rid] = Requirement(**need.model_dump(), id=rid, meeting=meeting)
    changes["unchanged"] = [r.id for r in old if r.id in active and r.id not in changes["modified"]]
    if old:
        changes["outside"] = changes["new"] + changes["modified"]
    return list(active.values()), changes


async def product(q: Lookup) -> Evidence:
    async with httpx.AsyncClient(timeout=115, headers=auth_headers()) as client:
        response = await client.post(
            os.getenv("BRAIN_URL", "http://127.0.0.1:8101") + "/api/v1/knowledge/query",
            json=dict(question=q.question, escalate=False),
        )
        response.raise_for_status()
        return Evidence.model_validate(response.json())


def estimate(reqs: list[Requirement], caps: list[Capability]) -> Estimate:
    tasks = []
    for r, c in zip(reqs, caps, strict=True):
        hours = {"custom": 16.0, "investigate": 4.0, "integration": 8.0, "setting": 0.25}.get(
            c.approach, 1.0
        )
        if c.approach == "configuration" and re.search("import|migration|export", r.text, re.I):
            hours = 3
        for suffix, work, h in [
            (
                "a",
                "Investigate feasibility" if c.approach == "investigate" else "Implement " + c.approach,
                hours,
            ),
            (
                "b",
                "Validate feasibility findings"
                if c.approach == "investigate"
                else "Verify against acceptance criteria",
                max(0.25, hours / 4),
            ),
        ]:
            tasks.append(
                Task(
                    id=r.id + suffix,
                    requirement=r.id,
                    description=work + " — " + (c.reason if suffix == "a" and c.sources else r.text),
                    dependencies=r.dependencies if suffix == "a" else [r.id + "a"],
                    low=max(0.25, int(h * 2) / 4),
                    likely=h,
                    high=h * 2,
                    complexity="high" if h > 8 else "medium" if h > 3 else "low",
                    risks=["Access and plan limits"],
                    assumptions=["Staging access is available"],
                )
            )
    return Estimate(tasks=tasks)


def price(hours: float, rate: float) -> float:
    return float(
        (Decimal(str(hours)) * Decimal(str(rate))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    )


class Workflow:
    def __init__(self, progress: Callable[[str, list[dict[str, Any]]], None]):
        self.progress = progress
        self.trace: list[dict[str, Any]] = []

    async def step(
        self, name: str, schema: type[T], payload: Any, local: Callable[[], T], route: str = "REASONING"
    ) -> T:
        if len(self.trace) >= 180:
            raise ValueError("Workflow call limit")
        trace: list[dict[str, Any]] = []
        start = time.monotonic()
        self.progress(name, self.trace)
        row: dict[str, Any] = dict(name=name, input=payload, version="v2", valid=False, usage=trace)
        try:
            if LIVE:
                result = await ask(
                    schema,
                    "studio",
                    name,
                    route,
                    (ROOT / f"task3-meeting-scope/prompts/{name}.md").read_text(),
                    payload,
                    trace,
                    tool="search_knowledge" if name == "lookup" else "submit_" + name,
                )
            else:
                result = schema.model_validate(local())
            row.update(valid=True, output=result.model_dump())
            return result
        except Exception as e:
            row["error"] = type(e).__name__
            raise
        finally:
            row.update(
                latency_ms=round((time.monotonic() - start) * 1000),
                model=trace[-1]["model"] if trace else None,
                retries=max(0, len(trace) - 1),
            )
            self.trace.append(row)

    async def run(
        self, text: str, meeting: int, base: Scope | None, previous: int | None, rate: float, first: int = 1
    ) -> Scope:
        windows = parts(text)
        old = base.requirements if base else []
        chunks = []
        for window in windows:
            d = await self.step(
                "analyst",
                Discovery,
                dict(transcript=window, approved={r.id: r.text for r in old}),
                partial(parse, window),
                "FAST" if len(windows) == 1 and not old else "REASONING",
            )
            verified = []
            for need in d.needs:
                line = next((n for n, s in window if need.quote in s), None)
                if line:
                    need.line = line
                    need.edited = False
                    if vague_search(need.quote):
                        d.questions.append(SEARCH_QUESTION)
                    else:
                        verified.append(need)
                else:
                    d.questions.append("Verify missing transcript evidence for " + need.text)
            d.needs = verified
            chunks.append(d)
        discovery = reduce_windows(chunks)
        if base:
            for field in [
                "objectives",
                "constraints",
                "stakeholders",
                "rules",
                "problems",
                "risks",
                "assumptions",
            ]:
                setattr(
                    discovery,
                    field,
                    list(dict.fromkeys(getattr(base.discovery, field) + getattr(discovery, field))),
                )
        reqs, diff = merge(discovery, old, meeting, first)
        if len(reqs) > 45:
            raise ValueError("Review more than 45 active requirements in smaller phases")
        same = diff["unchanged"]
        caps = [c for c in base.capabilities if c.id in same] if base else []
        tasks = [t for t in base.tasks if t.requirement in same] if base else []
        fresh = [r for r in reqs if r.id not in same]
        additions = []
        for r in fresh:
            tool = await self.step(
                "lookup",
                Lookup,
                dict(requirement=r.text),
                partial(
                    Lookup,
                    question=re.sub(r"\bR\d{3,}\b|\S+@\S+|\b\d{6,}\b", "", r.text[:350], flags=re.I).strip()
                    or "Product fit",
                ),
                "FAST",
            )
            try:
                facts = await product(tool)
            except (httpx.HTTPError, ValueError):
                facts = Evidence(status="unavailable", answer="", citations=[], confidence=0)
            known = facts.status == "answered" and bool(facts.citations) and facts.confidence >= 0.52
            custom = bool(re.search(r"\b(custom|bespoke|proprietary)\b", r.text, re.IGNORECASE))

            def local(custom=custom, known=known, facts=facts) -> Assessment:
                if known and not custom:
                    title = facts.citations[0].title
                    simple = bool(
                        re.search(
                            "button colors|color sets|logo designer|default social media image", title, re.I
                        )
                    )
                    return Assessment(
                        approach="setting" if simple else "configuration",
                        reason="Start with " + title + ". Confirm plan access before implementing.",
                    )
                if custom and facts.status != "unavailable":
                    return Assessment(
                        approach="custom",
                        reason="Explicit bespoke request. Confirm a native alternative first.",
                    )
                return Assessment(approach="investigate", reason="No verified fit")

            decision = await self.step(
                "capability", Assessment, dict(need=r.text, evidence=facts.model_dump()), local
            )
            if (not known and decision.approach != "custom") or (
                decision.approach == "custom" and not custom
            ):
                decision = Assessment(approach="investigate", reason="Capability needs confirmation")
            if (
                facts.status != "answered"
                and decision.approach == "custom"
                and facts.status == "unavailable"
            ):
                decision = Assessment(
                    approach="investigate",
                    reason="Product evidence unavailable. Check existing integrations first.",
                )
            if decision.approach == "custom":
                discovery.questions.append(
                    "Confirm the bespoke work in "
                    + r.id
                    + " after checking supported extensions and integration options."
                )
            if decision.approach == "investigate":
                discovery.questions.append("Confirm product fit for " + r.id)
            additions.append(
                Capability(**decision.model_dump(), id=r.id, sources=facts.citations if known else [])
            )
        caps += additions
        if not reqs:
            discovery.questions.append("Confirm the empty scope before proceeding.")
        payload = dict(
            requirements=[r.model_dump() for r in fresh],
            capabilities=[c.model_dump(exclude={"sources"}) for c in additions],
        )
        review = Review(questions=[], issues=[], revise=False)
        for _cycle in range(2):
            estimate_result = (
                Estimate(tasks=[])
                if not fresh
                else await self.step(
                    "estimate",
                    Estimate,
                    {**payload, "feedback": review.issues},
                    lambda: estimate(fresh, additions),
                )
            )
            all_tasks = tasks + estimate_result.tasks
            invalid = {t.requirement for t in estimate_result.tasks} != {r.id for r in fresh} or len(
                {t.id for t in all_tasks}
            ) != len(all_tasks)
            report = dict(
                requirements=[r.model_dump() for r in reqs],
                changes=diff,
                tasks=[t.model_dump() for t in all_tasks],
                capabilities=[c.model_dump(exclude={"sources"}) for c in caps],
                conflicts=discovery.conflicts,
                questions=discovery.questions,
            )
            review = await self.step(
                "review",
                Review,
                report,
                lambda: Review(
                    issues=discovery.conflicts + ["Confirm additional scope " + x for x in diff["outside"]],
                    questions=discovery.questions,
                    revise=False,
                ),
            )
            if invalid:
                review.issues.append("Ensure exactly the required coverage and unique task IDs")
                review.revise = True
            if not review.revise:
                break
        if invalid:
            raise ValueError("Invalid task coverage")
        review.questions = list(dict.fromkeys(review.questions + discovery.questions + discovery.conflicts))
        totals = {k: sum(getattr(t, k) for t in all_tasks) for k in ("low", "likely", "high")}
        cost = price(totals["likely"], rate)
        delta = round(cost - (base.cost if base else 0), 2)
        proposal = await self.step(
            "proposal",
            Proposal,
            dict(
                **report,
                objectives=discovery.objectives,
                problems=discovery.problems,
                rules=discovery.rules,
                review=review.model_dump(),
                previous_proposal=base.proposal.model_dump() if base else None,
            ),
            lambda: Proposal(
                summary=(
                    base.proposal.summary
                    if base
                    else " ".join(discovery.objectives[:1])
                    + " Start with documented product options and confirm the proposed changes in staging. Investigation covers feasibility only."
                ),
                milestones=base.proposal.milestones
                if base
                else [
                    "Confirm access and scope",
                    "Configure and implement",
                    "Client acceptance testing and handoff",
                ],
                exclusions=base.proposal.exclusions
                if base
                else ["Third-party fees and unlisted work", "Implementation of investigation items"],
                assumptions=base.proposal.assumptions
                if base
                else ["Client supplies access, sample data and a reviewer."],
                risks=base.proposal.risks
                if base
                else ["Plan availability and third-party integration changes."],
            ),
        )
        return Scope(
            discovery=discovery,
            requirements=reqs,
            capabilities=caps,
            tasks=all_tasks,
            review=review,
            proposal=proposal,
            changes=diff,
            totals=totals,
            rate=rate,
            cost=cost,
            delta_hours=totals["likely"] - (base.totals["likely"] if base else 0),
            delta_cost=delta,
            additional=max(0, delta) if base else 0,
            previous=previous,
            trace=self.trace,
        )
