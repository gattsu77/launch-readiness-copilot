"""The policy layer: deduplication, severity resolution, ordering, status,
confidence, and escalation.

Every function here is pure. Given the same findings it returns the same risks in
the same order, with no clock, no filesystem, and no network. It imports
``app.policy`` for the numbers and ``app.models`` for the types, and imports
nothing from ``app.llm`` - which is what makes the deterministic-core boundary a
property of the code rather than a claim in a README.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.models import (
    Confidence,
    ConfidenceAssessment,
    Contradiction,
    Escalation,
    EvidenceRef,
    Finding,
    LoadResult,
    LoadStatus,
    Magnitude,
    ReadinessStatus,
    RecommendedAction,
    Risk,
    Severity,
)
from app.policy import (
    ACTION_SEVERITY_FLOOR,
    ACTION_URGENCY_IMMEDIATE_DAYS,
    ACTION_URGENCY_THIS_WEEK_DAYS,
    CONFIDENCE_RAISER_LABELS,
    CONFIDENCE_REDUCER_LABELS,
    CONFIDENCE_STEP_DOWN_AT,
    CORROBORATION_ESCALATION_CEILING,
    CORROBORATION_ESCALATION_MIN,
    DOMAIN_TITLE_PRECEDENCE,
    ESCALATION_TRIGGER_LABELS,
    STATUS_AT_RISK_HIGH_MIN,
    STATUS_NOT_READY_CRITICAL_MIN,
    STATUS_WATCH_MEDIUM_MIN,
    TOP_RISK_LIMIT,
    WATCH_ITEM_MAX_SEVERITY,
    escalate,
    magnitude_kind_rank,
    risk_class_rank,
)
from app.text import counted, joined

_SEVERITY_ORDER = (Severity.CRITICAL, Severity.HIGH, Severity.MEDIUM, Severity.LOW)


@dataclass(frozen=True)
class ScoreBreakdown:
    """The printed derivation behind one risk's placement.

    Emitted verbatim into the JSON report and condensed to one line in the
    markdown, so a reviewer whose issue placed fourth can see the five factors
    that put it there.
    """

    severity: str
    severity_reason: str
    recoverable: bool
    recoverability_note: str
    risk_class: str
    magnitude_kind: str
    magnitude_value: float
    magnitude_label: str
    corroborating_sources: tuple[str, ...]
    blast_radius: str
    threatened_milestone: str | None
    days_to_milestone: int | None

    @property
    def one_line(self) -> str:
        parts = [
            f"severity {self.severity} because {self.severity_reason}",
            f"magnitude {self.magnitude_label}",
            f"blast radius {self.blast_radius}",
            f"confirmed by {counted(len(self.corroborating_sources), 'source file')}",
            (
                "not recoverable inside the launch window"
                if not self.recoverable
                else "recoverable inside the launch window"
            ),
        ]
        if self.threatened_milestone and self.days_to_milestone is not None:
            parts.append(
                f"{counted(self.days_to_milestone, 'day')} to {self.threatened_milestone}"
            )
        return "; ".join(parts)


def merge_findings(
    findings: tuple[Finding, ...],
    supporting: dict[str, tuple[EvidenceRef, ...]] | None = None,
) -> tuple[Risk, ...]:
    """Collapse findings sharing a ``problem_key`` into one risk.

    One underlying problem seen in four files becomes one risk carrying four
    evidence groups, never four risks. Severity is the hardest any contributor
    proposed, then promoted one step if enough independent files agree.
    """
    supporting = supporting or {}
    groups: dict[str, list[Finding]] = {}
    for finding in findings:
        groups.setdefault(finding.problem_key, []).append(finding)

    risks: list[Risk] = []
    for problem_key in sorted(groups):
        members = sorted(groups[problem_key], key=_title_precedence)
        extra = supporting.get(problem_key, ())
        risks.append(_merge_group(problem_key, members, extra))
    return rank_risks(tuple(risks))


def _merge_group(
    problem_key: str, members: list[Finding], extra: tuple[EvidenceRef, ...]
) -> Risk:
    lead = members[0]

    evidence = _dedupe_evidence(
        tuple(ref for member in members for ref in member.evidence) + extra
    )
    sources = tuple(sorted({ref.source_file for ref in evidence}))

    base_severity = min((member.proposed_severity for member in members), key=lambda s: s.rank)
    severity = base_severity
    severity_reason = next(
        member.severity_reason for member in members if member.proposed_severity is base_severity
    )
    if len(sources) >= CORROBORATION_ESCALATION_MIN:
        promoted = escalate(base_severity)
        if promoted.rank < CORROBORATION_ESCALATION_CEILING.rank:
            promoted = CORROBORATION_ESCALATION_CEILING
        if promoted.rank < severity.rank:
            severity = promoted
            severity_reason = (
                f"{severity_reason}; promoted from {base_severity.label} because "
                f"{counted(len(sources), 'independent source file')} confirm the same problem "
                f"({joined(sources)})"
            )

    # The widest magnitude any contributor computed, by kind precedence then value,
    # so a merged risk is sized by its hardest number rather than its first.
    magnitude = min(
        (member.magnitude for member in members),
        key=lambda item: (magnitude_kind_rank(item.kind), -item.value),
    )

    # Corroborating signals are deduplicated by sentence: two note bullets can
    # legitimately produce the same finding title on different dates, and the
    # report should say so once.
    detail = lead.detail
    corroborations: list[str] = []
    for member in members[1:]:
        if member.detail == lead.detail:
            continue
        sentence = f"{member.title} ({member.domain})."
        if sentence not in corroborations:
            corroborations.append(sentence)
    if corroborations:
        detail += " Corroborating signals: " + " ".join(corroborations)

    # A risk is unrecoverable if any contributor says so: the hardest constraint
    # on the problem governs, not the average of the constraints.
    unrecoverable = [member for member in members if not member.recoverable]
    recoverable = not unrecoverable
    recoverability_note = (
        unrecoverable[0].recoverability_note if unrecoverable else lead.recoverability_note
    )

    dated = [member for member in members if member.days_to_milestone is not None]
    soonest = min(dated, key=lambda member: (member.days_to_milestone, member.finding_id)) if dated else None

    return Risk(
        risk_id=_risk_id(problem_key),
        problem_key=problem_key,
        title=lead.title,
        detail=detail,
        severity=severity,
        severity_reason=severity_reason,
        risk_class=lead.risk_class,
        magnitude=magnitude,
        blast_radius=_widest_blast_radius(members),
        evidence=evidence,
        corroborating_sources=sources,
        recoverable=recoverable,
        recoverability_note=recoverability_note,
        threatened_milestone=soonest.threatened_milestone if soonest else None,
        days_to_milestone=soonest.days_to_milestone if soonest else None,
        contributing_findings=tuple(member.finding_id for member in members),
        confidence_notes=tuple(
            sorted({note for member in members for note in member.confidence_notes})
        ),
    )


def rank_risks(risks: tuple[Risk, ...]) -> tuple[Risk, ...]:
    """Order risks by the documented factor sequence in ``app/policy.py``."""
    return tuple(sorted(risks, key=_rank_key))


def _rank_key(risk: Risk) -> tuple[int, int, int, int, float, str]:
    return (
        risk.severity.rank,
        0 if not risk.recoverable else 1,
        risk_class_rank(risk.risk_class),
        magnitude_kind_rank(risk.magnitude.kind),
        -risk.magnitude.value,
        risk.risk_id,
    )


def score_breakdown(risk: Risk) -> ScoreBreakdown:
    return ScoreBreakdown(
        severity=risk.severity.label,
        severity_reason=risk.severity_reason,
        recoverable=risk.recoverable,
        recoverability_note=risk.recoverability_note,
        risk_class=risk.risk_class.label,
        magnitude_kind=risk.magnitude.kind,
        magnitude_value=round(risk.magnitude.value, 4),
        magnitude_label=risk.magnitude.label,
        corroborating_sources=risk.corroborating_sources,
        blast_radius=risk.blast_radius.label,
        threatened_milestone=risk.threatened_milestone,
        days_to_milestone=risk.days_to_milestone,
    )


def split_risks(risks: tuple[Risk, ...]) -> tuple[tuple[Risk, ...], tuple[Risk, ...]]:
    """Separate Top Risks from Watch Items so the headline list stays actionable."""
    top = tuple(
        risk for risk in risks if risk.severity.rank < WATCH_ITEM_MAX_SEVERITY.rank
    )[:TOP_RISK_LIMIT]
    watch = tuple(risk for risk in risks if risk not in top)
    return top, watch


def actionable_risks(risks: tuple[Risk, ...]) -> tuple[Risk, ...]:
    """Every risk severe enough to warrant an action, ignoring the display limit.

    Kept separate from ``split_risks`` because being pushed off a list of eight is a
    statement about page length, not about whether anyone needs to act.
    """
    return tuple(
        risk for risk in risks if risk.severity.rank <= ACTION_SEVERITY_FLOOR.rank
    )


def overall_status(
    risks: tuple[Risk, ...], load_results: tuple[LoadResult, ...] = ()
) -> tuple[ReadinessStatus, str]:
    """The headline verdict, which incomplete inputs may worsen but never improve.

    Risk counts alone cannot distinguish "we looked and found nothing" from "we
    could not look", and both produce an empty risk list. So an optimistic verdict
    has to clear a second bar: the sources that would have carried a risk were
    actually readable.
    """
    counts = {severity: 0 for severity in _SEVERITY_ORDER}
    for risk in risks:
        counts[risk.severity] += 1

    if counts[Severity.CRITICAL] >= STATUS_NOT_READY_CRITICAL_MIN:
        count = counts[Severity.CRITICAL]
        return (
            ReadinessStatus.NOT_READY,
            f"{counted(count, 'Critical risk')} "
            f"{'is' if count == 1 else 'are'} open, each of which gates the launch on its own",
        )
    if counts[Severity.HIGH] >= STATUS_AT_RISK_HIGH_MIN:
        count = counts[Severity.HIGH]
        return (
            ReadinessStatus.AT_RISK,
            f"{counted(count, 'High risk')} {'is' if count == 1 else 'are'} open with no "
            f"Critical risk",
        )
    # Below this line the verdict would be optimistic, so unreadable sources now
    # decide it. A Critical or High finding survives a partial read - the evidence
    # for it was found - but "nothing to worry about" cannot be concluded from files
    # nobody could open.
    unusable = tuple(
        result.source_file
        for result in load_results
        if result.status in (LoadStatus.FAILED, LoadStatus.MISSING)
    )
    if unusable:
        return (
            ReadinessStatus.INSUFFICIENT_DATA,
            f"no risk above Low severity was found, but {counted(len(unusable), 'source file')} "
            f"could not be read ({joined(unusable)}), so readiness could not be assessed",
        )

    if counts[Severity.MEDIUM] >= STATUS_WATCH_MEDIUM_MIN:
        count = counts[Severity.MEDIUM]
        return (
            ReadinessStatus.READY_WITH_WATCH_ITEMS,
            f"{counted(count, 'Medium risk')} {'is' if count == 1 else 'are'} open, "
            f"none launch-gating",
        )
    return ReadinessStatus.READY, "No risk above Low severity was identified"


def assess_confidence(
    *,
    risks: tuple[Risk, ...],
    load_results: tuple[LoadResult, ...],
    extraction_fell_back: bool,
    theme_agreement_rate: float | None,
    extra_reducers: tuple[str, ...] = (),
) -> ConfidenceAssessment:
    """Derive confidence from named reducers net of named raisers."""
    reducers: set[str] = set(extra_reducers)
    for risk in risks:
        reducers.update(risk.confidence_notes)

    if any(not result.usable or result.warnings for result in load_results):
        reducers.add("data_gap")
    if extraction_fell_back:
        reducers.add("extraction_fallback")

    raisers: set[str] = set()
    if all(result.status.value == "ok" for result in load_results) and load_results:
        raisers.add("all_sources_loaded")
    if theme_agreement_rate is not None and theme_agreement_rate >= 0.8:
        raisers.add("structured_cross_validation")
    if any(
        risk.corroboration_count >= CORROBORATION_ESCALATION_MIN
        for risk in risks
        if risk.severity in (Severity.CRITICAL, Severity.HIGH)
    ):
        raisers.add("multi_source_corroboration")

    net = len(reducers) - len(raisers)
    medium_at, low_at = CONFIDENCE_STEP_DOWN_AT
    if net >= low_at:
        level = Confidence.LOW
    elif net >= medium_at:
        level = Confidence.MEDIUM
    else:
        level = Confidence.HIGH

    return ConfidenceAssessment(
        level=level,
        reducers=tuple(
            CONFIDENCE_REDUCER_LABELS.get(key, key) for key in sorted(reducers)
        ),
        raisers=tuple(CONFIDENCE_RAISER_LABELS.get(key, key) for key in sorted(raisers)),
    )


def determine_escalation(
    *,
    risks: tuple[Risk, ...],
    status: ReadinessStatus,
    contradictions: tuple[Contradiction, ...],
    load_results: tuple[LoadResult, ...],
    extraction_fell_back: bool,
) -> Escalation:
    """Pure function over named triggers. The report prints which ones fired."""
    fired: list[str] = []

    if any(risk.problem_key == "launch-date-decision" for risk in risks):
        fired.append("leadership_decision_open")
    if any(risk.severity is Severity.CRITICAL for risk in risks):
        fired.append("critical_risk")
    if any(not contradiction.resolved_position for contradiction in contradictions):
        fired.append("unresolved_contradiction")
    if status.rank >= ReadinessStatus.AT_RISK.rank:
        fired.append("status_at_risk_or_worse")
    if any(not result.usable for result in load_results):
        fired.append("data_source_failure")
    if extraction_fell_back:
        fired.append("extraction_fallback")

    return Escalation(
        required=bool(fired),
        triggers=tuple(ESCALATION_TRIGGER_LABELS.get(key, key) for key in fired),
    )


def recommended_actions(
    risks: tuple[Risk, ...], findings: tuple[Finding, ...]
) -> tuple[RecommendedAction, ...]:
    """One action per risk, in risk order, carrying the owner the finding named.

    Actions come from the findings rather than being generated, so the "what
    should the business do next" answer is as traceable as the risks are.
    """
    by_key: dict[str, list[Finding]] = {}
    for finding in findings:
        by_key.setdefault(finding.problem_key, []).append(finding)

    actions: list[RecommendedAction] = []
    seen: set[str] = set()
    for risk in risks:
        candidates = [
            finding
            for finding in sorted(by_key.get(risk.problem_key, ()), key=_title_precedence)
            if finding.action
        ]
        if not candidates:
            continue
        chosen = candidates[0]
        if chosen.action in seen:
            continue
        seen.add(chosen.action)
        # Numbered over emitted actions rather than over risks, so a risk that
        # contributes no action does not leave a hole in the sequence.
        actions.append(
            RecommendedAction(
                action_id=f"ACT-{len(actions) + 1:02d}",
                action=chosen.action,
                owner=chosen.action_owner or "Unassigned",
                urgency=_urgency(risk.days_to_milestone),
                rationale=(
                    f"{risk.risk_id} is {risk.severity.label} because {risk.severity_reason}"
                ),
                risk_ids=(risk.risk_id,),
            )
        )
    return tuple(actions)


def _urgency(days: int | None) -> str:
    if days is None:
        return "before launch"
    if days <= ACTION_URGENCY_IMMEDIATE_DAYS:
        return "immediate"
    if days <= ACTION_URGENCY_THIS_WEEK_DAYS:
        return "this week"
    return "before launch"


def _title_precedence(finding: Finding) -> tuple[int, int, str]:
    domain_rank = (
        DOMAIN_TITLE_PRECEDENCE.index(finding.domain)
        if finding.domain in DOMAIN_TITLE_PRECEDENCE
        else len(DOMAIN_TITLE_PRECEDENCE)
    )
    return (finding.proposed_severity.rank, domain_rank, finding.finding_id)


def _dedupe_evidence(refs: tuple[EvidenceRef, ...]) -> tuple[EvidenceRef, ...]:
    """Keep one reference per (file, locator, excerpt), preserving attach order.

    Several extraction themes on one note bullet, plus the contradiction that
    bullet participates in, all cite the same record. Without this the report
    prints the same citation four times under one risk.
    """
    seen: set[tuple[str, str, str]] = set()
    unique: list[EvidenceRef] = []
    for ref in refs:
        key = (ref.source_file, ref.locator, ref.excerpt)
        if key in seen:
            continue
        seen.add(key)
        unique.append(ref)
    return tuple(unique)


def _widest_blast_radius(members: list[Finding]):
    from app.models import BlastRadius

    return BlastRadius(
        skus=max(member.blast_radius.skus for member in members),
        styles=tuple(sorted({item for member in members for item in member.blast_radius.styles})),
        colors=tuple(sorted({item for member in members for item in member.blast_radius.colors})),
        teams=tuple(sorted({item for member in members for item in member.blast_radius.teams})),
    )


def _risk_id(problem_key: str) -> str:
    """Stable, readable ID derived from the problem key.

    Derived rather than sequential so a risk keeps the same ID across runs even
    when the set of risks changes, which is what makes report diffs meaningful.
    """
    slug = "".join(
        character if character.isalnum() else "-" for character in problem_key.upper()
    )
    while "--" in slug:
        slug = slug.replace("--", "-")
    return f"RISK-{slug.strip('-')}"


def summarize_magnitudes(risks: tuple[Risk, ...]) -> Magnitude | None:
    """Total launch-week shortfall across the risks that quantified one.

    Reported in dollars when the catalog supplied prices and in units when it
    did not, so losing the price join costs precision rather than the figure.
    """
    dollars = [risk.magnitude.value for risk in risks if risk.magnitude.kind == "unmet_demand_usd"]
    if dollars:
        total = sum(dollars)
        return Magnitude(
            kind="unmet_demand_usd",
            value=total,
            label=(
                f"${total:,.0f} of unmet launch-week demand across "
                f"{counted(len(dollars), 'risk')}"
            ),
        )

    units = [risk.magnitude.value for risk in risks if risk.magnitude.kind == "unmet_units"]
    if not units:
        return None
    total = sum(units)
    return Magnitude(
        kind="unmet_units",
        value=total,
        label=(
            f"{total:,.0f} units of unmet launch-week demand across "
            f"{counted(len(units), 'risk')}"
        ),
    )
