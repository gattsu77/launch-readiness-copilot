"""The extraction contract: a closed, code-owned vocabulary and the request shape.

Everything an LLM is permitted to return is defined here, in Python. The model
never invents a label, never sees a count, and never produces a number that
reaches the report. ``app/extraction/validator.py`` enforces this after every
call, for the Bedrock client and the lexicon client alike.
"""

from __future__ import annotations

from dataclasses import dataclass

# --------------------------------------------------------------------------
# Closed vocabulary
# --------------------------------------------------------------------------

POLARITIES = ("negative", "neutral", "positive")

# Customer-voice themes, extracted from review prose and return free text. Named
# after the underlying product problem so the same theme collapses across a
# review that says "waistband rolls down" and one that says "elastic at the top
# rolls" - which is the whole reason this is semantic extraction and not a count
# of the literal word waistband.
CUSTOMER_THEMES = (
    "fit_waistband_rolling",
    "fit_runs_small",
    "fit_sizing_chart_mismatch",
    "fit_true_to_size",
    "quality_pilling",
    "quality_seam_failure",
    "quality_fabric_positive",
    "wrong_item_shipped",
    "changed_mind",
)

# Operational signals, extracted from launch-note bullets and campaign task notes.
# Several of these are absence-shaped: the signal is that an update did not
# happen, which no keyword count can represent as a fact.
OPERATIONAL_THEMES = (
    "coverage_claim",
    "supply_delay",
    "unresolved_decision",
    "leadership_decision_pending",
    "unquantified_operational_impact",
    "absent_update",
    "hedged_or_slipped_eta",
    "cross_team_conflict",
    "legal_hold",
    "task_dependency",
    "content_incomplete",
)

THEME_VOCABULARY = CUSTOMER_THEMES + OPERATIONAL_THEMES

# Human-readable labels for report prose. The report never prints a raw theme key.
THEME_LABELS = {
    "fit_waistband_rolling": "waistband rolling",
    "fit_runs_small": "runs small",
    "fit_sizing_chart_mismatch": "sizing chart mismatch",
    "fit_true_to_size": "true to size",
    "quality_pilling": "fabric pilling",
    "quality_seam_failure": "seam failure",
    "quality_fabric_positive": "fabric praised",
    "wrong_item_shipped": "wrong item shipped",
    "changed_mind": "changed mind",
    "coverage_claim": "inventory coverage claim",
    "supply_delay": "supplier delay",
    "unresolved_decision": "unresolved decision",
    "leadership_decision_pending": "decision awaiting leadership",
    "unquantified_operational_impact": "unquantified operational impact",
    "absent_update": "missing update",
    "hedged_or_slipped_eta": "hedged or repeatedly slipped ETA",
    "cross_team_conflict": "cross-team conflict",
    "legal_hold": "legal hold",
    "task_dependency": "task dependency",
    "content_incomplete": "incomplete product content",
}

# Themes that describe a problem. Only these can raise a risk; the positive and
# neutral ones exist so the extractor can label a review without being forced to
# call it a complaint, which keeps the denominators honest.
NEGATIVE_CUSTOMER_THEMES = (
    "fit_waistband_rolling",
    "fit_runs_small",
    "fit_sizing_chart_mismatch",
    "quality_pilling",
    "quality_seam_failure",
)

# Maps an extracted customer theme onto the value the independent, human-written
# return_reason_category column uses for the same problem. Enables an agreement
# rate between an extracted signal and a structured one - the accuracy check on
# the extraction layer itself.
THEME_TO_RETURN_CATEGORY = {
    "fit_waistband_rolling": "Fit - Waistband",
    "fit_runs_small": "Fit - Runs Small",
    "fit_sizing_chart_mismatch": "Fit - Sizing Chart Mismatch",
    "quality_pilling": "Quality - Pilling",
    "quality_seam_failure": "Quality - Seam",
    "wrong_item_shipped": "Wrong Item Shipped",
    "changed_mind": "Changed Mind",
}


# --------------------------------------------------------------------------
# Request / response shapes
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class TextRecord:
    """One addressable piece of free text handed to an extractor."""

    locator: str
    text: str


@dataclass(frozen=True)
class ExtractionRequest:
    """One batched extraction over one source file.

    One request per text source, so a bad extraction traces to exactly one
    prompt and per-run cost is bounded by a constant rather than record count.
    """

    source_name: str
    source_file: str
    records: tuple[TextRecord, ...]
    allowed_themes: tuple[str, ...]
    guidance: str

    @property
    def locators(self) -> frozenset[str]:
        return frozenset(record.locator for record in self.records)

    def text_for(self, locator: str) -> str | None:
        for record in self.records:
            if record.locator == locator:
                return record.text
        return None


@dataclass(frozen=True)
class ClientResult:
    """Raw, unvalidated candidates from an extractor, plus what the call cost.

    Candidates are plain dicts on purpose: nothing becomes a
    :class:`~app.models.ThemeExtraction` until it has passed the validator, so
    there is no way to smuggle an unvalidated record downstream.
    """

    candidates: tuple[dict[str, object], ...] = ()
    calls: int = 0
    cache_hits: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    error: str | None = None
