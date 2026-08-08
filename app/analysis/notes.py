"""Notes-derived operational signals: the messiest file and the highest-value one.

Four things happen here, all driven off validated theme extractions rather than
raw keyword scans:

* dated claims on one topic are checked against each other and resolved by an
  explicit rule, never averaged and never first-read-wins;
* an unresolved decision awaiting leadership becomes a named risk that always escalates;
* an impact stated as an unconfirmed range stays a risk with an unknown size,
  rather than being discounted to the low end or accepted at the high end;
* signals that support a problem another module already found are returned as
  extra evidence on that problem, not as new risks.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.analysis.context import AnalysisContext, pct
from app.extraction.schema import THEME_LABELS
from app.loaders.sources import MarkdownNoteBullet
from app.models import (
    BlastRadius,
    Contradiction,
    EvidenceRef,
    Finding,
    Magnitude,
    RiskClass,
    Severity,
)
from app.policy import (
    CONTRADICTION_CLAIM_THEMES,
    CONTRADICTION_RESOLUTION_RULE,
    COVERAGE_SHORTFALL_MAX,
    CROSS_TEAM_CONFLICT_SEVERITY,
    LEADERSHIP_DECISION_SEVERITY,
    ORPHANED_SIGNAL_SEVERITY,
    SLIPPED_ETA_SEVERITY,
    UNQUANTIFIED_BLOCKER_SEVERITY,
)
from app.text import counted, joined

# Which underlying problem a note bullet is about. Order matters: the first match
# wins, so the 2026-02-26 leadership question routes to the launch-date decision
# rather than to the DC migration it happens to mention. This is routing, not
# thresholding, which is why it lives beside the analysis that uses it.
_TOPIC_ROUTES: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"leadership sign-off|question raised for leadership|launch date hold|one-week delay",
            re.IGNORECASE,
        ),
        "launch-date-decision",
    ),
    (re.compile(r"care instruction|care label", re.IGNORECASE), "pdp-field:care_instructions"),
    (
        re.compile(r"hero campaign video|hero video|paid social|paid media|on-model", re.IGNORECASE),
        "campaign-dependency:CMP-01",
    ),
    (re.compile(r"influencer|seeding", re.IGNORECASE), "campaign-task:CMP-05"),
    (
        re.compile(r"wms migration|migration window|outbound capacity|dc-louisville", re.IGNORECASE),
        "dc-migration-capacity",
    ),
    (re.compile(r"waistband|sizing faq|fit question", re.IGNORECASE), "theme:fit_waistband_rolling"),
    (re.compile(r"\bSL-103\b"), "style-day-one-readiness:SL-103"),
    (
        re.compile(r"\bSL-101\b|extended[- ]size|coverage|replenishment po", re.IGNORECASE),
        "inventory-shortfall:SL-101",
    ),
)

# Themes that raise a risk of their own. Everything else the extractor found is
# corroboration on a problem some other module owns.
_FINDING_THEMES = (
    "leadership_decision_pending",
    "unquantified_operational_impact",
    "cross_team_conflict",
    "hedged_or_slipped_eta",
    "supply_delay",
    "unresolved_decision",
)

_TEAM_NAMES = (
    "Planning",
    "Ops",
    "Merch",
    "Merchandising",
    "Legal",
    "CX",
    "Creative",
    "Marketing",
    "E-commerce",
    "Fulfillment",
)

_STYLE_ID = re.compile(r"\bSL-\d{3}\b")


@dataclass(frozen=True)
class NotesAnalysis:
    findings: tuple[Finding, ...] = ()
    contradictions: tuple[Contradiction, ...] = ()
    supporting: dict[str, tuple[EvidenceRef, ...]] = field(default_factory=dict)
    confidence_notes: tuple[str, ...] = ()


def analyze_notes(context: AnalysisContext) -> NotesAnalysis:
    bullets = {bullet.locator: bullet for bullet in context.sources.note_bullets}
    if not bullets:
        return NotesAnalysis()

    findings: list[Finding] = []
    supporting: dict[str, list[EvidenceRef]] = {}
    confidence_notes: list[str] = []

    for extraction in sorted(
        context.themes_for("notes"), key=lambda item: (item.locator, item.theme)
    ):
        bullet = bullets.get(extraction.locator)
        if bullet is None:
            continue
        problem_key = route_bullet(bullet.text)
        evidence = _bullet_evidence(context, bullet, extraction.theme, extraction.span)

        if extraction.theme in _FINDING_THEMES:
            findings.append(_signal_finding(context, bullet, extraction, problem_key, evidence))
        else:
            supporting.setdefault(problem_key, []).append(evidence)

        if extraction.theme == "hedged_or_slipped_eta":
            confidence_notes.append("slipped_eta")
        elif extraction.theme == "unquantified_operational_impact":
            confidence_notes.append("unquantified_impact")
        elif extraction.theme == "leadership_decision_pending":
            confidence_notes.append("unresolved_decision")

    contradictions, contradiction_notes, contradiction_evidence = _resolve_contradictions(context)
    confidence_notes.extend(contradiction_notes)
    for key, refs in contradiction_evidence.items():
        supporting.setdefault(key, []).extend(refs)

    return NotesAnalysis(
        findings=tuple(findings),
        contradictions=contradictions,
        supporting={key: tuple(value) for key, value in sorted(supporting.items())},
        confidence_notes=tuple(sorted(set(confidence_notes))),
    )


def orphaned_signal_findings(
    context: AnalysisContext, analysis: NotesAnalysis, owned_keys: frozenset[str]
) -> tuple[Finding, ...]:
    """Note signals about a problem no other module was able to claim.

    A corroborating signal normally attaches to the finding raised by whichever
    module owns the structured source: the CMP-01 legal hold supports the
    dependency risk that ``analyze_campaign`` computes from the checklist. If
    that file is missing or unparseable there is no finding to attach to, and
    without this the signal would disappear from the report entirely.

    On a clean run this returns nothing, so it changes the degraded path only.
    The signal is carried at Medium and says plainly that it rests on prose
    alone, because the file that would have sized it could not be read.
    """
    notes_file = context.sources.source_filenames["notes"]
    milestone = context.next_milestone_after(context.as_of)

    findings: list[Finding] = []
    for problem_key, refs in sorted(analysis.supporting.items()):
        if problem_key in owned_keys or not refs:
            continue

        locators = joined(ref.locator for ref in refs)
        themes = sorted({str(ref.values.get("theme", "")) for ref in refs} - {""})
        labels = joined(THEME_LABELS.get(theme, theme) for theme in themes)
        teams = tuple(
            sorted({name for ref in refs for name in _TEAM_NAMES if name in ref.excerpt})
        )

        findings.append(
            Finding(
                finding_id=f"NOTE-ORPHAN-{problem_key}",
                problem_key=problem_key,
                title=f"{_topic_label(problem_key)} is reported in the notes and nowhere else",
                detail=(
                    f"{notes_file} raises this at {locators} ({labels}), but the structured "
                    f"source that would size it could not be read, so there is nothing to "
                    f"check the prose against. It is carried at reduced severity and reduced "
                    f"confidence rather than dropped, because losing a source should narrow "
                    f"what this report can say, not what it reports."
                ),
                domain="notes",
                risk_class=RiskClass.EXECUTION,
                proposed_severity=ORPHANED_SIGNAL_SEVERITY,
                severity_reason=(
                    f"attested only in {notes_file}; the structured source for this problem "
                    f"is unavailable, so the impact could not be computed"
                ),
                magnitude=Magnitude(
                    kind="signal_count",
                    value=float(len(refs)),
                    label=counted(len(refs), "unverifiable note signal"),
                ),
                blast_radius=BlastRadius(teams=teams),
                evidence=refs,
                recoverable=True,
                recoverability_note=(
                    "Unknown: recoverability cannot be assessed without the missing source."
                ),
                threatened_milestone=milestone[0] if milestone else None,
                days_to_milestone=context.days_until(milestone[1]) if milestone else None,
                action=(
                    "Restore the missing source file and rerun, then confirm this signal "
                    "against it before acting on it."
                ),
                action_owner=teams[0] if teams else "Merchandising",
                confidence_notes=("unverifiable_note_signal",),
            )
        )
    return tuple(findings)


def route_bullet(text: str) -> str:
    for pattern, problem_key in _TOPIC_ROUTES:
        if pattern.search(text):
            return problem_key
    return "notes-signal:unrouted"


def _signal_finding(
    context: AnalysisContext,
    bullet: MarkdownNoteBullet,
    extraction: object,
    problem_key: str,
    evidence: EvidenceRef,
) -> Finding:
    theme = extraction.theme  # type: ignore[attr-defined]
    span = extraction.span  # type: ignore[attr-defined]
    label = THEME_LABELS.get(theme, theme)
    teams = tuple(name for name in _TEAM_NAMES if name in bullet.text)

    severity, risk_class, recoverable, recoverability, action, owner, title, detail = _grade(
        context, bullet, theme, span, teams, problem_key
    )

    notes: list[str] = []
    if theme == "hedged_or_slipped_eta":
        notes.append("slipped_eta")
    elif theme == "unquantified_operational_impact":
        notes.append("unquantified_impact")
    elif theme == "leadership_decision_pending":
        notes.append("unresolved_decision")

    milestone = context.next_milestone_after(context.as_of)

    return Finding(
        finding_id=f"NOTE-{theme}-{bullet.section_date}-{bullet.bullet_index}",
        problem_key=problem_key,
        title=title,
        detail=detail,
        domain="notes",
        risk_class=risk_class,
        proposed_severity=severity,
        severity_reason=(
            f"{label} recorded in {context.sources.source_filenames['notes']} at {bullet.locator}, "
            f"the most recent statement on this topic"
        ),
        magnitude=Magnitude(kind="signal_count", value=1.0, label=f"1 note signal ({label})"),
        blast_radius=BlastRadius(styles=_styles_in(bullet.text), teams=teams),
        evidence=(evidence,),
        recoverable=recoverable,
        recoverability_note=recoverability,
        threatened_milestone=milestone[0] if milestone else None,
        days_to_milestone=context.days_until(milestone[1]) if milestone else None,
        action=action,
        action_owner=owner,
        confidence_notes=tuple(notes),
    )


def _grade(
    context: AnalysisContext,
    bullet: MarkdownNoteBullet,
    theme: str,
    span: str,
    teams: tuple[str, ...],
    problem_key: str,
) -> tuple[Severity, RiskClass, bool, str, str, str, str, str]:
    notes_file = context.sources.source_filenames["notes"]
    # The entity comes from the bullet's own routing and the condition from the
    # theme, so a theme landing on an unexpected bullet cannot name the wrong thing.
    topic = _topic_label(problem_key)

    if theme == "leadership_decision_pending":
        return (
            LEADERSHIP_DECISION_SEVERITY,
            RiskClass.DECISION,
            True,
            (
                "Recoverable only by a decision, and the notes state the decision is needed "
                "before the week of 3/9."
            ),
            (
                "Put the hold-or-delay decision in front of leadership with the coverage and "
                "campaign-dependency numbers attached, and record the outcome so every team "
                "plans against the same date."
            ),
            "Leadership",
            f"{topic}: a decision is waiting on leadership sign-off with no owner of record",
            (
                f"{notes_file} at {bullet.locator} records the question going to leadership and no "
                f"answer coming back: {span!r}. Every other risk in this report is priced against "
                f"a 2026-03-15 date that the team itself has not committed to, so this is the "
                f"first thing to resolve rather than the last."
            ),
        )

    if theme == "unquantified_operational_impact":
        return (
            UNQUANTIFIED_BLOCKER_SEVERITY,
            RiskClass.OPERATIONAL,
            False,
            (
                "Not recoverable by the launch team: the migration window and the 3PL's capacity "
                "are both outside its control, and neither has been confirmed."
            ),
            (
                "Get a written capacity number from the 3PL and a decision on whether the "
                "migration window moves. Until one of those exists, plan launch-week outbound "
                "against the low end."
            ),
            "Ops",
            f"{topic}: the impact is stated but not confirmed",
            (
                f"{notes_file} at {bullet.locator} states the impact as a ceiling with an open "
                f"qualifier: {span!r}. That is a real risk with an unknown size. It is carried at "
                f"full severity with reduced confidence rather than discounted to the low end of "
                f"the range or accepted at the high end, because neither reading is supported yet."
            ),
        )

    if theme == "cross_team_conflict":
        return (
            CROSS_TEAM_CONFLICT_SEVERITY,
            RiskClass.DECISION,
            True,
            (
                "Recoverable, but the cost rises with every asset built against the assumption "
                "that has not been confirmed."
            ),
            (
                "Get Merchandising, E-commerce, and Marketing in one place to confirm whether the "
                "style ships day-one, before more creative is produced against the assumption "
                "that it does."
            ),
            "Merchandising",
            f"{topic}: teams are working from incompatible assumptions and nobody has flagged it",
            (
                f"{notes_file} at {bullet.locator} records one team leaning one way while others "
                f"have already committed work the other way: {span!r}. No bullet uses the word "
                f"disagree, so this is inferred from the two positions being incompatible rather "
                f"than from anyone reporting a conflict."
            ),
        )

    if theme == "hedged_or_slipped_eta":
        return (
            SLIPPED_ETA_SEVERITY,
            RiskClass.EXECUTION,
            True,
            (
                "Recoverable in a day once the blocking sign-off lands, but the stated date has "
                "already been given more than once."
            ),
            (
                "Ask the owning team for a dated commitment rather than a relative one, and treat "
                "the current ETA as unfunded until it is met."
            ),
            "Merchandising",
            f"{topic}: the date has been restated across updates and is not evidence of progress",
            (
                f"{notes_file} at {bullet.locator} restates a date the same owner has already "
                f"given: {span!r}. The date is recorded but not accepted, because the note itself "
                f"says it has been given before."
            ),
        )

    if theme == "supply_delay":
        return (
            Severity.HIGH,
            RiskClass.SUPPLY,
            False,
            "Not recoverable by the launch team; it depends on a supplier commitment.",
            (
                "Escalate to the supplier for a committed arrival date and decide the size-level "
                "fallback if it does not land before launch week."
            ),
            "Planning",
            f"{topic}: a delay is reported and not resolved",
            (
                f"{notes_file} at {bullet.locator} reports the delay in the reporting team's own "
                f"terms: {span!r}."
                # Only true where a coverage number exists to corroborate; claiming it
                # for any delayed thing is how this became a false statement about a
                # campaign task that has no PO behind it.
                + (
                    " This is the dated corroboration behind the computed coverage shortfall."
                    if problem_key.startswith("inventory-shortfall:")
                    else " Nothing in the structured sources sizes this delay, so it is carried"
                    " on the note alone."
                )
            ),
        )

    return (
        Severity.MEDIUM,
        RiskClass.DECISION,
        True,
        "Recoverable: the blocker is a decision the team controls.",
        "Name an owner and a date for the outstanding decision so it stops travelling between meetings.",
        (teams[0] if teams else "Merchandising"),
        f"{topic}: an outstanding decision is recorded without an owner or a date",
        (
            f"{notes_file} at {bullet.locator} records a decision still open: {span!r}. It is "
            f"carried as a risk because the plan downstream of it assumes an answer."
        ),
    )


def _resolve_contradictions(
    context: AnalysisContext,
) -> tuple[tuple[Contradiction, ...], list[str], dict[str, list[EvidenceRef]]]:
    """Find dated claims on one topic that disagree, and resolve them by date.

    Grouped by the problem the claim is about, so two teams talking about the same
    coverage question are compared while two teams talking about different things
    are not. Any theme in ``CONTRADICTION_CLAIM_THEMES`` can carry a position, so
    the section does not depend on one label winning a multi-label choice.
    """
    bullets = {bullet.locator: bullet for bullet in context.sources.note_bullets}
    notes_file = context.sources.source_filenames["notes"]

    # One claim per bullet: a bullet carrying both coverage_claim and
    # cross_team_conflict is making a single statement, and counting it twice would
    # make the ordering of "latest claim" depend on theme iteration order.
    best: dict[tuple[str, str], tuple[MarkdownNoteBullet, str, str, int]] = {}
    for theme_rank, theme in enumerate(CONTRADICTION_CLAIM_THEMES):
        for extraction in context.themes_for("notes", theme):
            bullet = bullets.get(extraction.locator)
            if bullet is None:
                continue
            key = (route_bullet(bullet.text), bullet.locator)
            existing = best.get(key)
            if existing is None or theme_rank < existing[3]:
                best[key] = (bullet, extraction.polarity, extraction.span, theme_rank)

    groups: dict[str, list[tuple[MarkdownNoteBullet, str, str]]] = {}
    for (problem_key, _), (bullet, polarity, span, _) in best.items():
        groups.setdefault(problem_key, []).append((bullet, polarity, span))

    contradictions: list[Contradiction] = []
    confidence_notes: list[str] = []
    evidence_by_key: dict[str, list[EvidenceRef]] = {}

    for problem_key, claims in sorted(groups.items()):
        polarities = {polarity for _, polarity, _ in claims}
        # A contradiction needs someone to have said the problem was fine. Two
        # teams both reporting trouble is corroboration, not disagreement.
        if "positive" not in polarities or len(polarities) < 2:
            continue

        ordered = sorted(claims, key=lambda item: (item[0].section_date, item[0].bullet_index))
        latest_bullet, latest_polarity, latest_span = ordered[-1]
        superseded = ordered[:-1]

        computed = _computed_coverage_check(context, problem_key)
        resolution = CONTRADICTION_RESOLUTION_RULE
        if computed is not None:
            computed_polarity, computed_detail = computed
            if computed_polarity == latest_polarity:
                resolution += (
                    f"; the computed value agrees with the surviving claim ({computed_detail})"
                )
            else:
                # Recency picked the winner and the numbers disagree with it. Saying
                # so is the whole point of citing the computed value.
                resolution += (
                    f"; the computed value contradicts the surviving claim "
                    f"({computed_detail}), so the structured source is the one to "
                    f"act on and this needs a human"
                )
                confidence_notes.append("claim_contradicts_computed")

        contradictions.append(
            Contradiction(
                topic=_topic_label(problem_key),
                resolved_position=(
                    f"{latest_bullet.section_date} ({latest_bullet.section_title}): {latest_span!r} "
                    f"[{latest_polarity}]"
                ),
                resolution_rule=resolution,
                superseded=tuple(
                    f"{bullet.section_date} ({bullet.section_title}): {span!r} [{polarity}]"
                    for bullet, polarity, span in superseded
                ),
                evidence=tuple(
                    EvidenceRef(
                        source_file=notes_file,
                        locator=bullet.locator,
                        excerpt=bullet.text,
                        values={
                            "date": bullet.section_date,
                            "claim": span,
                            "polarity": polarity,
                            "standing": (
                                "resolved" if bullet is latest_bullet else "superseded"
                            ),
                        },
                    )
                    for bullet, polarity, span in ordered
                ),
            )
        )

        evidence_by_key.setdefault(problem_key, []).extend(contradictions[-1].evidence)

        # A team walking back its own earlier assessment is a specific, named
        # reason to trust the current position less than its recency suggests.
        if _same_team_reversal(ordered):
            confidence_notes.append("reversed_assessment")

    return tuple(contradictions), confidence_notes, evidence_by_key


def _same_team_reversal(
    ordered: list[tuple[MarkdownNoteBullet, str, str]],
) -> bool:
    teams_by_claim = [
        (next((name for name in _TEAM_NAMES if name in bullet.text), None), polarity)
        for bullet, polarity, _ in ordered
    ]
    for index, (team, polarity) in enumerate(teams_by_claim):
        if team is None:
            continue
        for later_team, later_polarity in teams_by_claim[index + 1 :]:
            if later_team == team and later_polarity != polarity:
                return True
    return False


def _computed_coverage_check(
    context: AnalysisContext, problem_key: str
) -> tuple[str, str] | None:
    """What the CSV says about this problem, as ``(polarity, description)``.

    Returns the polarity the numbers support so the caller can compare it with the
    claim that survived, rather than assuming corroboration. Previously this
    returned a description only when a shortfall existed and the caller appended
    "the computed value agrees with the surviving claim" unconditionally, which
    asserted agreement with a positive claim while quoting a 26% shortfall against
    it.
    """
    if not problem_key.startswith("inventory-shortfall:"):
        return None
    product_id = problem_key.split(":", 1)[1]
    rows = [
        row
        for row in context.sources.inventory
        if row.product_id == product_id and row.has_launch_week_demand
    ]
    if not rows:
        return None
    shortfall = [row for row in rows if row.coverage_with_incoming < COVERAGE_SHORTFALL_MAX]
    if not shortfall:
        return (
            "positive",
            f"all {len(rows)} {product_id} SKUs with launch-week demand are at or above "
            f"the {pct(COVERAGE_SHORTFALL_MAX)} shortfall band",
        )
    worst = min(shortfall, key=lambda row: (row.coverage_with_incoming, row.sku))
    return (
        "negative",
        f"{len(shortfall)} of {len(rows)} {product_id} SKUs are below the "
        f"{pct(COVERAGE_SHORTFALL_MAX)} shortfall band, worst {worst.sku} at "
        f"{pct(worst.coverage_with_incoming)}",
    )


# A readable name for each problem a bullet can route to. Keyed off the same
# static problem keys as _TOPIC_ROUTES, because a note title that names an entity
# must name the one the bullet is actually about: a theme-level title constant is
# wrong the moment its theme lands on a different bullet.
_TOPIC_LABELS: dict[str, str] = {
    "launch-date-decision": "The launch date",
    "pdp-field:care_instructions": "Care instructions in the PDP",
    "campaign-dependency:CMP-01": "CMP-01 (hero campaign video)",
    "campaign-task:CMP-05": "CMP-05 (influencer seeding shipment)",
    "dc-migration-capacity": "Launch-week outbound capacity at DC-Louisville",
    "theme:fit_waistband_rolling": "Waistband rolling on the live Soft Lounge line",
    "notes-signal:unrouted": "A note signal with no matching problem",
}


def _topic_label(problem_key: str) -> str:
    if problem_key.startswith("inventory-shortfall:"):
        return f"{problem_key.split(':', 1)[1]} launch-week inventory coverage"
    if problem_key.startswith("style-day-one-readiness:"):
        return f"{problem_key.split(':', 1)[1]} day-one readiness"
    return _TOPIC_LABELS.get(problem_key, problem_key)


def _bullet_evidence(
    context: AnalysisContext, bullet: MarkdownNoteBullet, theme: str, span: str
) -> EvidenceRef:
    return EvidenceRef(
        source_file=context.sources.source_filenames["notes"],
        locator=bullet.locator,
        excerpt=bullet.text,
        values={
            "date": bullet.section_date,
            "section": bullet.section_title,
            "theme": theme,
            "span": span,
        },
    )


def _styles_in(text: str) -> tuple[str, ...]:
    return tuple(sorted(set(_STYLE_ID.findall(text))))
