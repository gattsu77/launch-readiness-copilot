"""The expected risks appear, with the numbers computed rather than looked up."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from app.analysis import (
    analyze_campaign,
    analyze_catalog,
    analyze_feedback,
    analyze_inventory,
    analyze_notes,
    theme_agreement,
)
from app.models import RiskClass, Severity
from app.policy import COVERAGE_SHORTFALL_MAX


def _by_key(findings):
    result: dict[str, list] = {}
    for finding in findings:
        result.setdefault(finding.problem_key, []).append(finding)
    return result


def test_no_llm_module_is_reachable_from_analysis_or_scoring():
    """The deterministic-core rule, checked against the import graph itself.

    A test rather than a convention, because the boundary is the point of the
    exercise and a stray import would silently dissolve it.
    """
    root = Path(__file__).resolve().parents[1] / "app"
    targets = list((root / "analysis").glob("*.py")) + [root / "scoring.py"]
    assert len(targets) >= 6

    offenders: list[str] = []
    for path in targets:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            else:
                continue
            for name in names:
                if name == "app.llm" or name.startswith("app.llm."):
                    offenders.append(f"{path.name} imports {name}")
    assert offenders == []


def test_sl101_extended_size_shortfall_is_found_with_computed_exposure(context):
    findings = _by_key(analyze_inventory(context))
    finding = findings["inventory-shortfall:SL-101"][0]

    assert finding.risk_class is RiskClass.SUPPLY
    assert finding.proposed_severity is Severity.CRITICAL
    assert finding.recoverable is False
    assert finding.blast_radius.skus == 6
    # Sizes read in catalog order, not coverage order.
    assert "XL, 2X, 3X" in finding.title
    assert set(finding.blast_radius.colors) == {"Onyx", "Sable"}

    # 398 unmet units at $78. Computed from the CSV joined to price_usd.
    assert finding.magnitude.kind == "unmet_demand_usd"
    assert finding.magnitude.value == pytest.approx(31_044.0)
    # The on-hand figure is disclosed because backordered inbound is not credible.
    assert "$34,788" in finding.detail
    assert "no arrival-date column" in finding.detail


def test_sl103_shortfall_is_decision_class_not_supply(context):
    """The named rule that stops a bigger dollar figure meaning a worse problem."""
    findings = _by_key(analyze_inventory(context))
    finding = findings["style-day-one-readiness:SL-103"][0]

    assert finding.risk_class is RiskClass.DECISION
    assert finding.recoverable is True
    assert finding.blast_radius.skus == 27
    assert finding.magnitude.value == pytest.approx(88_416.0)
    assert "decision to be made rather than a shipment to be chased" in finding.detail
    # Zero inbound on every SL-103 row, so there is no second figure to disclose.
    assert "$34,788" not in finding.detail


def test_only_thirty_three_rows_fall_below_the_coverage_band(sources):
    """The band sits in an observed 17.4-point gap, so its exact value is inert."""
    below = [
        row for row in sources.inventory if row.coverage_with_incoming < COVERAGE_SHORTFALL_MAX
    ]
    assert len(below) == 33
    assert {row.status for row in below} == {"backordered", "pending_buy_confirmation"}
    # Any boundary in the gap classifies all 79 rows identically.
    for candidate in (0.50, 0.55, 0.58, 0.62, 0.66):
        assert len([row for row in sources.inventory if row.coverage_with_incoming < candidate]) == 33


def test_sl103_pdp_incompleteness_is_found(context):
    findings = _by_key(analyze_catalog(context))
    finding = findings["style-day-one-readiness:SL-103"][0]

    assert finding.proposed_severity is Severity.HIGH
    locators = {ref.locator for ref in finding.evidence}
    assert locators == {
        "products[2].pdp_status",
        "products[2].description",
        "products[2].image_urls",
    }
    assert "an empty string" in finding.detail
    assert "an empty list" in finding.detail


def test_care_instructions_gap_spans_three_styles_as_one_finding(context):
    findings = _by_key(analyze_catalog(context))
    finding = findings["pdp-field:care_instructions"][0]
    assert set(finding.blast_radius.styles) == {"SL-102", "SL-103", "SL-104"}
    assert finding.magnitude.value == pytest.approx(3.0)


def test_campaign_dependency_slip_emerges_from_the_date_graph(context):
    """CMP-04's prose dependency on a blocked CMP-01, against paid_media_start_date."""
    findings = _by_key(analyze_campaign(context))
    finding = findings["campaign-dependency:CMP-01"][0]

    assert finding.proposed_severity is Severity.HIGH
    assert finding.threatened_milestone == "paid_media_start_date"
    assert finding.days_to_milestone == 8
    assert "2 days separate CMP-04's due date" in finding.severity_reason
    assert "no stated ETA" in finding.severity_reason
    assert finding.recoverable is False
    locators = {ref.locator for ref in finding.evidence}
    assert {"task CMP-01", "task CMP-04"} <= locators


def test_overdue_influencer_seeding_task_is_found(context):
    findings = _by_key(analyze_campaign(context))
    finding = findings["campaign-task:CMP-05"][0]
    assert "5 days past due" in finding.title
    assert finding.proposed_severity is Severity.MEDIUM


def test_on_time_tasks_corroborate_rather_than_duplicating(context):
    """CMP-02 and CMP-06 route onto problems other modules own, not new risks."""
    findings = _by_key(analyze_campaign(context))
    assert findings["style-day-one-readiness:SL-103"][0].finding_id == "CMP-CORROB-CMP-02"
    assert findings["pdp-field:care_instructions"][0].finding_id == "CMP-CORROB-CMP-06"


def test_waistband_theme_clears_the_bar_in_both_files_independently(context):
    findings = _by_key(analyze_feedback(context))
    finding = findings["theme:fit_waistband_rolling"][0]

    assert finding.proposed_severity is Severity.HIGH
    assert "7 of 20 reviews (35%)" in finding.detail
    assert "7 of 18 returns (39%)" in finding.detail
    assert "comparable-product read" in finding.detail
    sources_cited = {ref.source_file for ref in finding.evidence}
    assert sources_cited == {"customer_feedback.md", "returns_data.csv"}


def test_immaterial_themes_do_not_become_risks(context):
    """Pilling is real but appears in 2 of 20; the threshold has to bite."""
    keys = _by_key(analyze_feedback(context))
    assert "theme:quality_pilling" not in keys
    assert "theme:quality_seam_failure" not in keys


def test_extracted_themes_agree_with_the_structured_category(context):
    """Cross-validation of an LLM-shaped signal against a human-written column."""
    agreement = theme_agreement(context)
    assert agreement.compared == 18
    assert agreement.agreed == 18
    assert agreement.rate > 0.9


def test_agreement_is_counted_once_per_return_not_once_per_theme(context):
    """The denominator has to be a number a reader can reconcile with the file.

    Counting per extraction made a multi-label return contribute twice and
    published "18 of 19 returns" over a file holding 18, in every action rationale.
    """
    agreement = theme_agreement(context)
    returns = context.sources.returns
    assert agreement.compared <= len(returns)
    assert len({record.return_id for record in returns}) == len(returns)

    # A second mapped theme on one return must not move the denominator.
    multi = [
        locator
        for locator in {item.locator for item in context.themes_for("returns")}
        if sum(1 for item in context.themes_for("returns") if item.locator == locator) > 1
    ]
    assert multi, "fixture no longer exercises the multi-label case"


def test_temporal_contradiction_resolves_to_the_most_recent_position(context):
    analysis = analyze_notes(context)
    assert len(analysis.contradictions) == 1
    contradiction = analysis.contradictions[0]

    assert "SL-101" in contradiction.topic
    assert "2026-02-26" in contradiction.resolved_position
    assert 'tight, not fine' in contradiction.resolved_position
    assert "[negative]" in contradiction.resolved_position

    # The 2/10 "looks fine" is superseded, not averaged and not first-read-wins.
    assert any("2026-02-10" in item and "looks fine" in item for item in contradiction.superseded)
    assert any("2026-02-17" in item for item in contradiction.superseded)
    assert "never averaged" in contradiction.resolution_rule

    # And it is corroborated against the number computed from the CSV.
    assert "the computed value agrees with the surviving claim" in contradiction.resolution_rule
    assert "SL-101-SAB-2X at 26%" in contradiction.resolution_rule


def test_a_surviving_claim_the_numbers_disagree_with_is_not_called_agreement(context):
    """Recency picks the winner; it does not make the winner right.

    The computed check previously fired only when a shortfall existed and the
    caller appended "the computed value agrees with the surviving claim"
    unconditionally, so a positive latest claim was reported as corroborated by the
    26% shortfall that refutes it.
    """
    scoped = _context_with_note_themes(
        context,
        [
            ("2026-02-17 bullet 1", "coverage_claim", "negative"),
            ("2026-02-26 bullet 2", "coverage_claim", "positive"),
        ],
    )
    analysis = analyze_notes(scoped)
    assert len(analysis.contradictions) == 1
    rule = analysis.contradictions[0].resolution_rule
    assert "contradicts the surviving claim" in rule
    assert "agrees with the surviving claim" not in rule
    assert "SL-101-SAB-2X at 26%" in rule
    assert "claim_contradicts_computed" in analysis.confidence_notes


def test_a_surviving_negative_claim_the_numbers_confirm_is_called_agreement(context):
    scoped = _context_with_note_themes(
        context,
        [
            ("2026-02-10 bullet 1", "coverage_claim", "positive"),
            ("2026-02-26 bullet 2", "coverage_claim", "negative"),
        ],
    )
    analysis = analyze_notes(scoped)
    rule = analysis.contradictions[0].resolution_rule
    assert "agrees with the surviving claim" in rule
    assert "contradicts" not in rule
    assert "claim_contradicts_computed" not in analysis.confidence_notes


def test_a_team_reversing_its_own_assessment_reduces_confidence(context):
    analysis = analyze_notes(context)
    assert "reversed_assessment" in analysis.confidence_notes


def test_unresolved_leadership_decision_is_found_and_graded_critical(context):
    findings = _by_key(analyze_notes(context).findings)
    finding = findings["launch-date-decision"][0]
    assert finding.proposed_severity is Severity.CRITICAL
    assert finding.evidence[0].locator == "2026-02-26 bullet 3"
    assert "unresolved_decision" in finding.confidence_notes


def test_unquantified_blocker_is_carried_at_full_severity_with_less_confidence(context):
    findings = _by_key(analyze_notes(context).findings)
    finding = findings["dc-migration-capacity"][0]
    assert finding.proposed_severity is Severity.HIGH
    assert "still confirming with the 3PL" in finding.detail
    assert "rather than discounted to the low end" in finding.detail
    assert "unquantified_impact" in finding.confidence_notes


def test_repeatedly_slipped_eta_is_detected_rather_than_accepted(context):
    analysis = analyze_notes(context)
    findings = [
        finding
        for finding in analysis.findings
        if "has said that for the past two updates" in finding.detail
    ]
    assert findings
    assert "slipped_eta" in analysis.confidence_notes


def test_cross_team_conflict_is_inferred_without_the_word_disagree(context):
    findings = [
        finding
        for finding in analyze_notes(context).findings
        if finding.finding_id.startswith("NOTE-cross_team_conflict")
    ]
    assert len(findings) == 1
    assert findings[0].problem_key == "style-day-one-readiness:SL-103"
    assert "No bullet uses the word disagree" in findings[0].detail


# --------------------------------------------------------------------------
# Themes landing where the lexicon did not put them, which is what a live model
# does. Both cases below were produced by Bedrock and neither was reachable from
# the lexicon's own output.
# --------------------------------------------------------------------------


def _context_with_note_themes(context, claims):
    """A copy of ``context`` whose note themes are exactly ``claims``.

    ``claims`` is a list of ``(locator, theme, polarity)``; the span is taken from
    the bullet so it still satisfies the substring contract.
    """
    import dataclasses

    from app.models import ThemeExtraction

    bullets = {bullet.locator: bullet for bullet in context.sources.note_bullets}
    notes_file = context.sources.source_filenames["notes"]
    themes = dict(context.themes)
    themes["notes"] = tuple(
        ThemeExtraction(
            source_file=notes_file,
            locator=locator,
            theme=theme,
            polarity=polarity,
            span=bullets[locator].text[:40],
            confidence=0.9,
        )
        for locator, theme, polarity in claims
    )
    return dataclasses.replace(context, themes=themes)


def test_a_note_title_names_the_problem_the_bullet_is_about(context):
    """A theme-level title constant named the wrong entity when the theme moved.

    Live Bedrock labelled the influencer-seeding bullet ``supply_delay``, and the
    risk came out titled "A replenishment PO is late" - true of SL-101, false of
    CMP-05, which has no PO behind it.
    """
    scoped = _context_with_note_themes(
        context, [("2026-02-26 bullet 1", "supply_delay", "negative")]
    )
    findings = _by_key(analyze_notes(scoped).findings)
    finding = findings["campaign-task:CMP-05"][0]

    assert "CMP-05" in finding.title
    assert "replenishment PO" not in finding.title
    assert "replenishment PO" not in finding.detail
    # And it does not borrow SL-101's corroboration either.
    assert "computed coverage shortfall" not in finding.detail

    # The same theme on the bullet it belongs to still names SL-101.
    sl101 = _by_key(
        analyze_notes(
            _context_with_note_themes(
                context, [("2026-02-17 bullet 1", "supply_delay", "negative")]
            )
        ).findings
    )["inventory-shortfall:SL-101"][0]
    assert "SL-101" in sl101.title
    assert "computed coverage shortfall" in sl101.detail


def test_a_contradiction_survives_the_opposing_claim_being_labelled_differently(context):
    """Detection keyed on coverage_claim alone, so a different valid label emptied it.

    The 2/17 Ops flag and the 2/26 walk-back are equally well described as
    cross_team_conflict, and a live model chose that label for both.
    """
    scoped = _context_with_note_themes(
        context,
        [
            ("2026-02-10 bullet 1", "coverage_claim", "positive"),
            ("2026-02-17 bullet 1", "cross_team_conflict", "negative"),
            ("2026-02-26 bullet 2", "cross_team_conflict", "negative"),
        ],
    )
    analysis = analyze_notes(scoped)

    assert len(analysis.contradictions) == 1
    contradiction = analysis.contradictions[0]
    assert "SL-101" in contradiction.topic
    # Still resolved by date, to the most recent claim.
    assert "2026-02-26" in contradiction.resolved_position
    assert any("2026-02-10" in item for item in contradiction.superseded)


def test_agreeing_that_something_is_broken_is_not_a_contradiction(context):
    """Two teams both reporting trouble is corroboration; nothing was reversed."""
    scoped = _context_with_note_themes(
        context,
        [
            ("2026-02-17 bullet 1", "coverage_claim", "negative"),
            ("2026-02-26 bullet 2", "cross_team_conflict", "negative"),
        ],
    )
    analysis = analyze_notes(scoped)

    assert analysis.contradictions == ()
    assert "reversed_assessment" not in analysis.confidence_notes


def test_one_bullet_carrying_two_claim_themes_counts_once(context):
    """Otherwise "the latest claim" would depend on theme iteration order."""
    scoped = _context_with_note_themes(
        context,
        [
            ("2026-02-10 bullet 1", "coverage_claim", "positive"),
            ("2026-02-26 bullet 2", "coverage_claim", "negative"),
            ("2026-02-26 bullet 2", "cross_team_conflict", "negative"),
            ("2026-02-26 bullet 2", "supply_delay", "negative"),
        ],
    )
    contradiction = analyze_notes(scoped).contradictions[0]

    # Three themes on one bullet, but the bullet appears once across both lists.
    appearances = [contradiction.resolved_position, *contradiction.superseded]
    assert sum("2026-02-26" in item for item in appearances) == 1
    assert len(contradiction.evidence) == 2


def test_every_note_bullet_routes_to_a_named_problem(context):
    """No signal is quietly discarded for want of a home."""
    from app.analysis.notes import route_bullet

    for bullet in context.sources.note_bullets:
        assert route_bullet(bullet.text) != "notes-signal:unrouted", bullet.locator
