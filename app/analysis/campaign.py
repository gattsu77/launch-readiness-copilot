"""Campaign task health against the date graph.

The dependency graph is prose, not a field. Edges come from the
``task_dependency`` theme the extraction layer pulled out of ``notes``, with the
referenced task ID recovered from the verbatim span by pattern match here in
Python. The milestone a slipped task threatens is then resolved from the campaign
date graph, so the paid-media risk emerges from CMP-04's stated dependency on a
blocked CMP-01 against ``paid_media_start_date`` - not from any rule that knows
what a hero video is.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.analysis.context import AnalysisContext, parse_date
from app.loaders.sources import CampaignTask
from app.models import BlastRadius, EvidenceRef, Finding, Magnitude, RiskClass, Severity
from app.policy import (
    CAMPAIGN_BLOCKED_CHAIN_SEVERITY,
    CAMPAIGN_BLOCKED_NO_ETA_SEVERITY,
    CAMPAIGN_BLOCKED_STATUSES,
    CAMPAIGN_DEPENDENCY_SLACK_DAYS,
    CAMPAIGN_INCOMPLETE_STATUSES,
    CAMPAIGN_OVERDUE_SEVERITY,
    PDP_REQUIRED_FIELDS,
)
from app.text import counted

_TASK_ID = re.compile(r"\bCMP-\d+\b")
_STYLE_ID = re.compile(r"\bSL-\d{3}\b")

# Words in a task note that name a PDP field, so a checklist task can corroborate
# a catalog gap without either module knowing about the other.
_FIELD_ALIASES = {
    "care_instructions": ("care instruction", "care label"),
    "description": ("description", "copy"),
    "image_urls": ("photography", "imagery", "image"),
}


@dataclass(frozen=True)
class DependencyEdge:
    downstream: CampaignTask
    upstream: CampaignTask
    span: str
    locator: str


def analyze_campaign(context: AnalysisContext) -> tuple[Finding, ...]:
    tasks = context.sources.campaign_tasks
    if not tasks:
        return ()

    by_id = {task.task_id: task for task in tasks}
    edges = _dependency_edges(context, by_id)
    upstream_ids = {edge.upstream.task_id for edge in edges}

    findings: list[Finding] = []
    for edge in edges:
        finding = _chain_finding(context, edge)
        if finding is not None:
            findings.append(finding)

    for task in sorted(tasks, key=lambda item: item.task_id):
        if task.status not in CAMPAIGN_INCOMPLETE_STATUSES:
            continue
        if task.task_id in upstream_ids:
            # Already reported as the head of a dependency chain, which is the
            # more actionable framing of the same delay.
            continue
        due = parse_date(task.due_date)
        if due is not None and due < context.as_of:
            findings.append(_overdue_finding(context, task, due))
        else:
            corroboration = _corroborating_finding(context, task)
            if corroboration is not None:
                findings.append(corroboration)

    return tuple(findings)


def _dependency_edges(
    context: AnalysisContext, by_id: dict[str, CampaignTask]
) -> tuple[DependencyEdge, ...]:
    edges: list[DependencyEdge] = []
    for extraction in context.themes_for("campaign", "task_dependency"):
        downstream_id = extraction.locator.removeprefix("task ").strip()
        downstream = by_id.get(downstream_id)
        if downstream is None:
            continue
        for referenced in _TASK_ID.findall(extraction.span):
            if referenced == downstream_id or referenced not in by_id:
                continue
            edges.append(
                DependencyEdge(
                    downstream=downstream,
                    upstream=by_id[referenced],
                    span=extraction.span,
                    locator=extraction.locator,
                )
            )
    return tuple(sorted(edges, key=lambda edge: (edge.upstream.task_id, edge.downstream.task_id)))


def _chain_finding(context: AnalysisContext, edge: DependencyEdge) -> Finding | None:
    upstream, downstream = edge.upstream, edge.downstream
    if upstream.status not in CAMPAIGN_INCOMPLETE_STATUSES:
        return None

    campaign_file = context.sources.source_filenames["campaign"]
    downstream_due = parse_date(downstream.due_date)
    milestone = context.next_milestone_after(downstream_due)
    slack = (
        (milestone[1] - downstream_due).days
        if milestone is not None and downstream_due is not None
        else None
    )

    blocked = upstream.status in CAMPAIGN_BLOCKED_STATUSES
    no_eta = _has_theme_for_task(context, upstream.task_id, "absent_update") or _notes_show_no_eta(
        context, upstream
    )

    severity = CAMPAIGN_BLOCKED_CHAIN_SEVERITY
    reason = (
        f"{downstream.task_id} cannot start until {upstream.task_id} clears, and "
        f"{upstream.task_id} is {upstream.status}"
    )
    if slack is not None and slack <= CAMPAIGN_DEPENDENCY_SLACK_DAYS:
        reason += (
            f"; only {counted(slack, 'day')} separate {downstream.task_id}'s due date from "
            f"{milestone[0]}, at or under the {CAMPAIGN_DEPENDENCY_SLACK_DAYS}-day slack floor"
        )
    if blocked and no_eta:
        severity = CAMPAIGN_BLOCKED_NO_ETA_SEVERITY
        reason += "; the blocker has no stated ETA"

    evidence = [
        EvidenceRef(
            source_file=campaign_file,
            locator=downstream.locator,
            excerpt=f"{downstream.task_name} - {edge.span} (status {downstream.status}, due {downstream.due_date})",
            values={
                "task_id": downstream.task_id,
                "status": downstream.status,
                "due_date": downstream.due_date,
                "depends_on": upstream.task_id,
            },
        ),
        EvidenceRef(
            source_file=campaign_file,
            locator=upstream.locator,
            excerpt=(
                f"{upstream.task_name} is {upstream.status}, due {upstream.due_date}"
                + (f" - {upstream.notes}" if upstream.notes else "")
            ),
            values={
                "task_id": upstream.task_id,
                "status": upstream.status,
                "due_date": upstream.due_date,
            },
        ),
    ]
    evidence.extend(_note_evidence_for(context, ("hero", "paid social", "paid media", "on-model")))

    teams = tuple(sorted({upstream.owner_team, downstream.owner_team}))
    detail = (
        f"{downstream.task_id} ({downstream.task_name}, {downstream.owner_team}, due "
        f"{downstream.due_date}) states its dependency on {upstream.task_id} in prose, and "
        f"{upstream.task_id} ({upstream.task_name}, {upstream.owner_team}) is {upstream.status}."
    )
    if milestone is not None and slack is not None:
        detail += (
            f" {milestone[0]} falls on {milestone[1].isoformat()}, {counted(slack, 'day')} after "
            f"{downstream.task_id} is due, so any slip on {upstream.task_id} lands directly on "
            f"that date."
        )
    if no_eta:
        detail += " No new ETA has been given for the blocker."

    return Finding(
        finding_id=f"CMP-CHAIN-{upstream.task_id}-{downstream.task_id}",
        problem_key=f"campaign-dependency:{upstream.task_id}",
        title=f"{upstream.task_id} is {upstream.status} and gates {downstream.task_id}",
        detail=detail,
        domain="campaign",
        risk_class=RiskClass.EXECUTION,
        proposed_severity=severity,
        severity_reason=reason,
        magnitude=Magnitude(
            kind="tasks_blocked",
            value=2.0,
            label=f"2 campaign tasks ({upstream.task_id}, {downstream.task_id})",
        ),
        blast_radius=BlastRadius(teams=teams),
        evidence=tuple(evidence),
        recoverable=not (blocked and no_eta),
        recoverability_note=(
            "Not recoverable on a known schedule while the blocker has no ETA."
            if blocked and no_eta
            else "Recoverable if the blocker clears within the remaining window."
        ),
        threatened_milestone=milestone[0] if milestone else None,
        days_to_milestone=context.days_until(milestone[1]) if milestone else None,
        action=(
            f"Get a dated commitment on {upstream.task_id} from {upstream.owner_team}, and "
            f"prepare a {downstream.task_name.lower()} variant that does not depend on it so "
            f"{milestone[0] if milestone else 'the milestone'} can hold."
        ),
        action_owner=upstream.owner_team,
    )


def _overdue_finding(context: AnalysisContext, task: CampaignTask, due: object) -> Finding:
    campaign_file = context.sources.source_filenames["campaign"]
    days_late = (context.as_of - due).days  # type: ignore[operator]
    problem_key, routed_note = _route(context, task)
    milestone = context.next_milestone_after(context.as_of)

    return Finding(
        finding_id=f"CMP-OVERDUE-{task.task_id}",
        problem_key=problem_key,
        title=(
            f"{task.task_id} ({task.task_name}) is {counted(days_late, 'day')} past due "
            f"and {task.status}"
        ),
        detail=(
            f"{task.task_id} was due {task.due_date} and is still {task.status} as of "
            f"{context.as_of.isoformat()}, {counted(days_late, 'day')} late. "
            f"Owner is {task.owner_team}."
            + (f" Task note: {task.notes}" if task.notes else "")
            + routed_note
        ),
        domain="campaign",
        risk_class=RiskClass.EXECUTION,
        proposed_severity=CAMPAIGN_OVERDUE_SEVERITY,
        severity_reason=(
            f"due date {task.due_date} has already passed as of {context.as_of.isoformat()} "
            f"and the task is still {task.status}"
        ),
        magnitude=Magnitude(
            kind="tasks_blocked", value=1.0, label=f"1 campaign task ({task.task_id})"
        ),
        blast_radius=BlastRadius(teams=(task.owner_team,)),
        evidence=(
            EvidenceRef(
                source_file=campaign_file,
                locator=task.locator,
                excerpt=(
                    f"{task.task_name} is {task.status}, due {task.due_date}"
                    + (f" - {task.notes}" if task.notes else "")
                ),
                values={
                    "task_id": task.task_id,
                    "status": task.status,
                    "due_date": task.due_date,
                    "owner_team": task.owner_team,
                    "days_late": days_late,
                },
            ),
        )
        + tuple(_note_evidence_for(context, _note_markers(task))),
        recoverable=True,
        recoverability_note=(
            "Recoverable by re-planning the task or dropping it from this launch; the decision "
            "sits with the owning team."
        ),
        threatened_milestone=milestone[0] if milestone else None,
        days_to_milestone=context.days_until(milestone[1]) if milestone else None,
        action=(
            f"{task.owner_team} to either commit a new date for {task.task_id} or formally drop "
            f"it from this launch, so the plan stops carrying a date that has already passed."
        ),
        action_owner=task.owner_team,
    )


def _corroborating_finding(context: AnalysisContext, task: CampaignTask) -> Finding | None:
    """An on-time but incomplete task that confirms a problem another module found.

    Emitted only when the task's own notes name a style or a PDP field, so it
    merges into that problem's risk and raises its corroboration count instead of
    adding a separate low-value row to the report.
    """
    problem_key, routed_note = _route(context, task)
    if problem_key.startswith("campaign-task:"):
        return None

    campaign_file = context.sources.source_filenames["campaign"]
    milestone = context.next_milestone_after(parse_date(task.due_date))
    return Finding(
        finding_id=f"CMP-CORROB-{task.task_id}",
        problem_key=problem_key,
        title=f"{task.task_id} ({task.task_name}) is {task.status} on the same underlying gap",
        detail=(
            f"{task.task_id} is {task.status}, due {task.due_date}, owned by {task.owner_team}."
            + (f" Task note: {task.notes}" if task.notes else "")
            + routed_note
        ),
        domain="campaign",
        risk_class=RiskClass.EXECUTION,
        proposed_severity=Severity.MEDIUM,
        severity_reason=(
            f"checklist task {task.task_id} independently reports the same gap while still "
            f"{task.status}"
        ),
        magnitude=Magnitude(
            kind="tasks_blocked", value=1.0, label=f"1 campaign task ({task.task_id})"
        ),
        blast_radius=BlastRadius(teams=(task.owner_team,)),
        evidence=(
            EvidenceRef(
                source_file=campaign_file,
                locator=task.locator,
                excerpt=(
                    f"{task.task_name} is {task.status}, due {task.due_date}"
                    + (f" - {task.notes}" if task.notes else "")
                ),
                values={
                    "task_id": task.task_id,
                    "status": task.status,
                    "due_date": task.due_date,
                    "owner_team": task.owner_team,
                },
            ),
        ),
        recoverable=True,
        recoverability_note="Clears when the underlying gap it reports is closed.",
        threatened_milestone=milestone[0] if milestone else None,
        days_to_milestone=context.days_until(milestone[1]) if milestone else None,
        action=f"{task.owner_team} to close {task.task_id} once the underlying gap is resolved.",
        action_owner=task.owner_team,
    )


def _route(context: AnalysisContext, task: CampaignTask) -> tuple[str, str]:
    """Decide which underlying problem a task belongs to.

    Routing is what makes cross-file corroboration possible: a checklist task, a
    catalog field, and a note bullet all describing the SL-103 gap must land on
    one ``problem_key`` or the report shows the same problem three times.
    """
    notes = (task.notes or "").lower()

    for field_name in PDP_REQUIRED_FIELDS:
        if any(alias in notes for alias in _FIELD_ALIASES.get(field_name, ())):
            style_ids = _STYLE_ID.findall(task.notes or "")
            if not style_ids:
                return (
                    f"pdp-field:{field_name}",
                    f" The task independently reports the same {field_name} gap the catalog shows.",
                )

    style_ids = sorted(set(_STYLE_ID.findall(task.notes or "")))
    if len(style_ids) == 1:
        return (
            f"style-day-one-readiness:{style_ids[0]}",
            f" The task independently confirms {style_ids[0]} is not ready.",
        )
    if len(style_ids) > 1:
        return f"pdp-field:{PDP_REQUIRED_FIELDS[0]}", " The task spans several styles."

    return f"campaign-task:{task.task_id}", ""


def _note_markers(task: CampaignTask) -> tuple[str, ...]:
    """Phrases that link a task to the launch notes discussing it."""
    words = re.findall(r"[a-z]{5,}", (task.task_name or "").lower())
    return tuple(words[:3])


def _note_evidence_for(context: AnalysisContext, markers: tuple[str, ...]) -> list[EvidenceRef]:
    if not markers:
        return []
    notes_file = context.sources.source_filenames["notes"]
    refs: list[EvidenceRef] = []
    for bullet in context.sources.note_bullets:
        lowered = bullet.text.lower()
        if any(marker in lowered for marker in markers):
            refs.append(
                EvidenceRef(
                    source_file=notes_file,
                    locator=bullet.locator,
                    excerpt=bullet.text,
                    values={"date": bullet.section_date, "section": bullet.section_title},
                )
            )
    return refs[:2]


def _has_theme_for_task(context: AnalysisContext, task_id: str, theme: str) -> bool:
    return any(
        extraction.locator == f"task {task_id}"
        for extraction in context.themes_for("campaign", theme)
    )


def _notes_show_no_eta(context: AnalysisContext, task: CampaignTask) -> bool:
    """Whether the launch notes say the blocker on this task has no ETA.

    Read from the ``absent_update`` extraction rather than from a keyword scan, so
    the signal is the semantic one the extraction layer already validated.
    """
    markers = _note_markers(task)
    if not markers:
        return False
    for extraction in context.themes_for("notes", "absent_update"):
        for bullet in context.sources.note_bullets:
            if bullet.locator != extraction.locator:
                continue
            if any(marker in bullet.text.lower() for marker in markers):
                return True
    return False
