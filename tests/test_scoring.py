"""The policy layer: dedup, the ranking order, status, confidence, escalation."""

from __future__ import annotations

import pytest

from app.models import (
    BlastRadius,
    Confidence,
    EvidenceRef,
    Finding,
    LoadResult,
    LoadStatus,
    Magnitude,
    ReadinessStatus,
    RiskClass,
    Severity,
)
from app.policy import CORROBORATION_ESCALATION_CEILING
from app.scoring import (
    actionable_risks,
    assess_confidence,
    determine_escalation,
    merge_findings,
    overall_status,
    rank_risks,
    recommended_actions,
    score_breakdown,
    split_risks,
)


def _finding(
    *,
    finding_id: str,
    problem_key: str,
    severity: Severity,
    domain: str = "inventory",
    risk_class: RiskClass = RiskClass.SUPPLY,
    recoverable: bool = True,
    magnitude_kind: str = "unmet_demand_usd",
    magnitude_value: float = 1.0,
    source_file: str = "inventory.csv",
    locator: str = "row 1",
    action: str = "do the thing",
) -> Finding:
    return Finding(
        finding_id=finding_id,
        problem_key=problem_key,
        title=f"title for {finding_id}",
        detail=f"detail for {finding_id}",
        domain=domain,
        risk_class=risk_class,
        proposed_severity=severity,
        severity_reason=f"reason for {finding_id}",
        magnitude=Magnitude(magnitude_kind, magnitude_value, f"{magnitude_value} units"),
        blast_radius=BlastRadius(skus=1),
        evidence=(EvidenceRef(source_file, locator, "excerpt"),),
        recoverable=recoverable,
        recoverability_note="note",
        action=action,
        action_owner="Planning",
    )


# --------------------------------------------------------------------------
# Deduplication and corroboration
# --------------------------------------------------------------------------


def test_sl103_signals_collapse_into_one_risk(report):
    """Four independent files describing SL-103 must produce one risk, not four."""
    matching = [
        risk
        for risk in report.risks + report.watch_items
        if risk.problem_key == "style-day-one-readiness:SL-103"
    ]
    assert len(matching) == 1

    risk = matching[0]
    assert set(risk.corroborating_sources) == {
        "inventory.csv",
        "product_catalog.json",
        "campaign_checklist.json",
        "launch_notes.md",
    }
    assert risk.corroboration_count == 4
    # Every contributing finding is named, so the merge is auditable.
    assert len(risk.contributing_findings) >= 4
    assert any(item.startswith("INV-SL-103") for item in risk.contributing_findings)
    assert "PDP-SL-103" in risk.contributing_findings
    assert "CMP-CORROB-CMP-02" in risk.contributing_findings


def test_no_problem_appears_as_two_risks(report):
    keys = [risk.problem_key for risk in report.risks + report.watch_items]
    assert len(keys) == len(set(keys))


def test_corroboration_promotes_severity_but_not_to_critical(report):
    """care_instructions is Medium on its own and High once three files agree."""
    risk = next(
        item for item in report.risks if item.problem_key == "pdp-field:care_instructions"
    )
    assert risk.corroboration_count == 3
    assert risk.severity is Severity.HIGH
    assert "promoted from Medium" in risk.severity_reason

    # The ceiling is what stops a well-documented problem reading as a blocker.
    for item in report.risks:
        if item.severity is Severity.CRITICAL:
            assert "promoted from" not in item.severity_reason
    assert CORROBORATION_ESCALATION_CEILING is Severity.HIGH


def test_evidence_is_deduplicated_within_a_merged_risk(report):
    for risk in report.risks + report.watch_items:
        keys = [(ref.source_file, ref.locator, ref.excerpt) for ref in risk.evidence]
        assert len(keys) == len(set(keys)), risk.risk_id


def test_unrecoverable_contributor_makes_the_merged_risk_unrecoverable():
    risks = merge_findings(
        (
            _finding(finding_id="A", problem_key="p", severity=Severity.HIGH, recoverable=True),
            _finding(
                finding_id="B",
                problem_key="p",
                severity=Severity.MEDIUM,
                recoverable=False,
                domain="notes",
                source_file="launch_notes.md",
            ),
        )
    )
    assert len(risks) == 1
    assert risks[0].recoverable is False
    assert risks[0].severity is Severity.HIGH


# --------------------------------------------------------------------------
# Ranking
# --------------------------------------------------------------------------


def test_sl101_shortfall_outranks_the_missing_care_instructions(report):
    """The named regression guard on ranking changes."""
    order = [risk.problem_key for risk in report.risks]
    assert order.index("inventory-shortfall:SL-101") < order.index(
        "pdp-field:care_instructions"
    )


def test_committed_supply_shortfall_outranks_the_larger_contingent_one(report):
    """SL-103's $88,416 must not outrank SL-101's $31,044 on dollars alone.

    Both are Critical. SL-101 wins because nobody on the launch team can fix a
    supplier PO with no commit date, while SL-103's larger exposure is contingent
    on a decision the team itself controls.
    """
    order = [risk.problem_key for risk in report.risks]
    sl101 = order.index("inventory-shortfall:SL-101")
    sl103 = order.index("style-day-one-readiness:SL-103")
    assert sl101 < sl103

    by_key = {risk.problem_key: risk for risk in report.risks}
    assert by_key["inventory-shortfall:SL-101"].magnitude.value < (
        by_key["style-day-one-readiness:SL-103"].magnitude.value
    )
    assert by_key["inventory-shortfall:SL-101"].recoverable is False
    assert by_key["style-day-one-readiness:SL-103"].recoverable is True


def test_severity_dominates_every_other_factor(report):
    ranks = [risk.severity.rank for risk in report.risks]
    assert ranks == sorted(ranks)


def test_magnitude_orders_within_a_severity_and_kind():
    risks = rank_risks(
        merge_findings(
            (
                _finding(
                    finding_id="SMALL",
                    problem_key="small",
                    severity=Severity.HIGH,
                    magnitude_value=10.0,
                ),
                _finding(
                    finding_id="BIG",
                    problem_key="big",
                    severity=Severity.HIGH,
                    magnitude_value=99.0,
                ),
            )
        )
    )
    assert [risk.problem_key for risk in risks] == ["big", "small"]


def test_ranking_is_a_total_order_with_no_ties(report):
    """Stability requires the key to be unique, or reruns can permute."""
    from app.scoring import _rank_key

    keys = [_rank_key(risk) for risk in report.risks + report.watch_items]
    assert len(keys) == len(set(keys))


def test_every_risk_prints_its_own_derivation(report):
    for risk in report.risks:
        breakdown = score_breakdown(risk)
        assert breakdown.severity == risk.severity.label
        assert breakdown.severity_reason
        assert breakdown.magnitude_label
        assert breakdown.corroborating_sources
        for fragment in ("severity", "magnitude", "blast radius", "confirmed by"):
            assert fragment in breakdown.one_line


def test_watch_items_are_the_risks_below_the_top_cut(report):
    top, watch = split_risks(report.risks + report.watch_items)
    assert len(top) == len(report.risks)
    assert not {risk.risk_id for risk in top} & {risk.risk_id for risk in watch}
    assert any(risk.severity is Severity.LOW for risk in watch)
    # The cut is by rank, so nothing in the watch list outranks the top list.
    assert max(risk.severity.rank for risk in top) <= min(risk.severity.rank for risk in watch)


def test_a_medium_risk_pushed_off_the_displayed_list_still_gets_an_action(report):
    """Being ninth on a list of eight says nothing about whether anyone must act.

    CMP-05 is Medium and five days overdue. Generating actions from the displayed
    Top Risks dropped it from the only section that tells anyone to do something.
    """
    all_risks = report.risks + report.watch_items
    cmp_05 = next(risk for risk in all_risks if risk.risk_id == "RISK-CAMPAIGN-TASK-CMP-05")
    assert cmp_05 not in report.risks, "fixture no longer exercises the off-the-list case"
    assert cmp_05.severity is Severity.MEDIUM
    assert cmp_05.risk_id in {risk_id for action in report.actions for risk_id in action.risk_ids}


def test_every_medium_or_worse_risk_with_an_action_receives_one(report):
    actioned = {risk_id for action in report.actions for risk_id in action.risk_ids}
    for risk in actionable_risks(report.risks + report.watch_items):
        assert risk.risk_id in actioned, risk.risk_id


def test_the_action_floor_excludes_low_severity_noise(report):
    all_risks = report.risks + report.watch_items
    eligible = actionable_risks(all_risks)
    assert all(risk.severity is not Severity.LOW for risk in eligible)
    assert any(risk.severity is Severity.LOW for risk in all_risks)


def test_action_ids_run_without_gaps(report):
    assert [action.action_id for action in report.actions] == [
        f"ACT-{index:02d}" for index in range(1, len(report.actions) + 1)
    ]


# --------------------------------------------------------------------------
# Status, confidence, escalation
# --------------------------------------------------------------------------


def test_status_ladder_is_driven_by_the_worst_severity_present():
    def status_for(*severities: Severity) -> ReadinessStatus:
        findings = tuple(
            _finding(finding_id=f"F{index}", problem_key=f"p{index}", severity=severity)
            for index, severity in enumerate(severities)
        )
        return overall_status(merge_findings(findings))[0]

    assert status_for(Severity.CRITICAL, Severity.LOW) is ReadinessStatus.NOT_READY
    assert status_for(Severity.HIGH, Severity.MEDIUM) is ReadinessStatus.AT_RISK
    assert status_for(Severity.MEDIUM, Severity.LOW) is ReadinessStatus.READY_WITH_WATCH_ITEMS
    assert status_for(Severity.LOW) is ReadinessStatus.READY
    assert overall_status(())[0] is ReadinessStatus.READY


def _load_result(source_file: str, status: LoadStatus) -> LoadResult:
    return LoadResult(source_file=source_file, status=status, record_count=0, warnings=())


def test_an_unreadable_source_cannot_produce_an_optimistic_verdict():
    """"We looked and found nothing" and "we could not look" both yield no risks.

    Reading risk counts alone turned the second into a Ready headline, which is a
    launch signal manufactured from absent evidence.
    """
    broken = (
        _load_result("inventory.csv", LoadStatus.MISSING),
        _load_result("launch_notes.md", LoadStatus.FAILED),
        _load_result("campaign_checklist.json", LoadStatus.OK),
    )
    status, reason = overall_status((), broken)
    assert status is ReadinessStatus.INSUFFICIENT_DATA
    assert "readiness could not be assessed" in reason
    assert "inventory.csv" in reason and "launch_notes.md" in reason

    watch = merge_findings(
        (_finding(finding_id="F", problem_key="p", severity=Severity.MEDIUM),)
    )
    assert overall_status(watch, broken)[0] is ReadinessStatus.INSUFFICIENT_DATA


def test_missing_sources_never_improve_a_pessimistic_verdict():
    """A found risk stays found. Only the optimistic end of the ladder is gated."""
    broken = (_load_result("inventory.csv", LoadStatus.MISSING),)
    for severity, expected in (
        (Severity.CRITICAL, ReadinessStatus.NOT_READY),
        (Severity.HIGH, ReadinessStatus.AT_RISK),
    ):
        risks = merge_findings(
            (_finding(finding_id="F", problem_key="p", severity=severity),)
        )
        assert overall_status(risks, broken)[0] is expected


def test_a_degraded_source_still_permits_a_ready_verdict():
    """Degraded means read with warnings, which is data. Missing and failed are not."""
    results = (
        _load_result("inventory.csv", LoadStatus.DEGRADED),
        _load_result("launch_notes.md", LoadStatus.OK),
    )
    assert overall_status((), results)[0] is ReadinessStatus.READY


def test_insufficient_data_ranks_worse_than_ready_and_better_than_at_risk():
    assert ReadinessStatus.READY_WITH_WATCH_ITEMS.rank < ReadinessStatus.INSUFFICIENT_DATA.rank
    assert ReadinessStatus.INSUFFICIENT_DATA.rank < ReadinessStatus.AT_RISK.rank


def test_status_reason_reads_grammatically_for_one_and_for_many():
    single = overall_status(
        merge_findings((_finding(finding_id="F", problem_key="p", severity=Severity.CRITICAL),))
    )[1]
    assert "1 Critical risk is open" in single

    plural = overall_status(
        merge_findings(
            (
                _finding(finding_id="F1", problem_key="p1", severity=Severity.CRITICAL),
                _finding(finding_id="F2", problem_key="p2", severity=Severity.CRITICAL),
            )
        )
    )[1]
    assert "2 Critical risks are open" in plural


def test_confidence_is_itemised_and_names_every_reason(report):
    assert report.confidence.level is Confidence.MEDIUM
    reducers = " ".join(report.confidence.reducers)
    assert "reversed over time" in reducers
    assert "no inbound arrival date" in reducers
    assert "unconfirmed range" in reducers
    assert "restated across multiple updates" in reducers
    assert "already-live Soft Lounge line" in reducers

    raisers = " ".join(report.confidence.raisers)
    assert "All six source files loaded without warnings" in raisers
    assert "return_reason_category" in raisers


def test_a_clean_run_with_no_reducers_is_high_confidence():
    assessment = assess_confidence(
        risks=(),
        load_results=(LoadResult("inventory.csv", LoadStatus.OK, 1),),
        extraction_fell_back=False,
        theme_agreement_rate=1.0,
    )
    assert assessment.level is Confidence.HIGH


def test_a_failed_source_and_a_fallback_drop_confidence_to_low():
    assessment = assess_confidence(
        risks=(),
        load_results=(LoadResult("inventory.csv", LoadStatus.FAILED, 0, ("boom",)),),
        extraction_fell_back=True,
        theme_agreement_rate=None,
        extra_reducers=("reversed_assessment", "unquantified_impact"),
    )
    assert assessment.level is Confidence.LOW
    assert len(assessment.reducers) == 4
    assert assessment.raisers == ()


def test_escalation_names_the_triggers_that_fired(report):
    assert report.escalation.required is True
    triggers = report.escalation.triggers
    assert "An unresolved decision is awaiting leadership sign-off" in triggers
    assert "At least one Critical-severity risk was identified" in triggers
    assert "Overall readiness status is At Risk or worse" in triggers
    # Nothing failed to load and nothing fell back on this run.
    assert not any("missing, empty, or failed to parse" in item for item in triggers)
    assert not any("fell back to the lexicon" in item for item in triggers)


def test_escalation_fires_on_a_data_source_failure_alone():
    escalation = determine_escalation(
        risks=(),
        status=ReadinessStatus.READY,
        contradictions=(),
        load_results=(LoadResult("inventory.csv", LoadStatus.MISSING, 0, ("not found",)),),
        extraction_fell_back=False,
    )
    assert escalation.required is True
    assert escalation.triggers == ("A source file is missing, empty, or failed to parse",)


def test_escalation_fires_on_an_extraction_fallback_alone():
    escalation = determine_escalation(
        risks=(),
        status=ReadinessStatus.READY,
        contradictions=(),
        load_results=(LoadResult("inventory.csv", LoadStatus.OK, 1),),
        extraction_fell_back=True,
    )
    assert escalation.required is True
    assert "fell back to the lexicon" in escalation.triggers[0]


def test_a_clean_ready_launch_needs_no_human_review():
    escalation = determine_escalation(
        risks=merge_findings((_finding(finding_id="F", problem_key="p", severity=Severity.LOW),)),
        status=ReadinessStatus.READY,
        contradictions=(),
        load_results=(LoadResult("inventory.csv", LoadStatus.OK, 1),),
        extraction_fell_back=False,
    )
    assert escalation.required is False
    assert escalation.triggers == ()


# --------------------------------------------------------------------------
# Recommended actions
# --------------------------------------------------------------------------


def test_actions_follow_risk_order_and_carry_a_named_owner(report):
    assert report.actions
    assert [action.action_id for action in report.actions] == [
        f"ACT-{index:02d}" for index in range(1, len(report.actions) + 1)
    ]
    for action in report.actions:
        assert action.owner != "Unassigned"
        assert action.risk_ids
        assert action.urgency in ("immediate", "this week", "before launch")

    assert report.actions[0].risk_ids == (report.risks[0].risk_id,)
    assert "SL-101 replenishment PO" in report.actions[0].action


def test_duplicate_actions_are_emitted_once():
    risks = merge_findings(
        (
            _finding(finding_id="A", problem_key="p1", severity=Severity.HIGH, action="same"),
            _finding(finding_id="B", problem_key="p2", severity=Severity.HIGH, action="same"),
        )
    )
    findings = (
        _finding(finding_id="A", problem_key="p1", severity=Severity.HIGH, action="same"),
        _finding(finding_id="B", problem_key="p2", severity=Severity.HIGH, action="same"),
    )
    assert len(recommended_actions(risks, findings)) == 1


def test_urgency_reflects_days_to_the_threatened_milestone(report):
    # Actions are not limited to the displayed Top Risks, so watch items count too.
    by_risk = {risk.risk_id: risk for risk in report.risks + report.watch_items}
    for action in report.actions:
        risk = by_risk[action.risk_ids[0]]
        if risk.days_to_milestone is not None and risk.days_to_milestone <= 7:
            assert action.urgency == "immediate"
        elif risk.days_to_milestone is not None and risk.days_to_milestone <= 14:
            assert action.urgency == "this week"


def test_risk_ids_are_derived_from_the_problem_and_stable(report):
    by_key = {risk.problem_key: risk.risk_id for risk in report.risks}
    assert by_key["inventory-shortfall:SL-101"] == "RISK-INVENTORY-SHORTFALL-SL-101"
    assert by_key["pdp-field:care_instructions"] == "RISK-PDP-FIELD-CARE-INSTRUCTIONS"
    for risk_id in by_key.values():
        assert "--" not in risk_id
        assert not risk_id.endswith("-")


def test_report_carries_the_expected_headline_values(report):
    assert report.status is ReadinessStatus.NOT_READY
    assert report.confidence.level is Confidence.MEDIUM
    assert report.escalation.required is True
    assert len(report.risks) == 8
    assert report.risks[0].problem_key == "inventory-shortfall:SL-101"
    assert report.risks[0].magnitude.value == pytest.approx(31_044.0)
