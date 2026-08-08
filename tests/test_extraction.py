"""The LLM boundary: what the validator rejects, and what the lexicon can do alone.

Every test here runs with no network and passes with ``boto3`` uninstalled.
"""

from __future__ import annotations

import json

import pytest

from app.extraction import LexiconExtractor, build_requests, run_extraction, validate_candidates
from app.extraction.schema import (
    CUSTOMER_THEMES,
    OPERATIONAL_THEMES,
    THEME_VOCABULARY,
    ClientResult,
    ExtractionRequest,
    TextRecord,
)
from app.report import render_json


@pytest.fixture
def request_fixture() -> ExtractionRequest:
    return ExtractionRequest(
        source_name="feedback",
        source_file="customer_feedback.md",
        records=(
            TextRecord(locator="Review #4471", text="Love the fabric but the waistband rolls down."),
        ),
        allowed_themes=CUSTOMER_THEMES,
        guidance="test",
    )


def _candidate(**overrides) -> dict[str, object]:
    base = {
        "locator": "Review #4471",
        "theme": "fit_waistband_rolling",
        "polarity": "negative",
        "span": "the waistband rolls down",
        "confidence": 0.9,
    }
    base.update(overrides)
    return base


def test_a_valid_candidate_is_accepted(request_fixture):
    outcome = validate_candidates((_candidate(),), request_fixture)
    assert len(outcome.accepted) == 1
    assert outcome.rejections == ()
    assert outcome.accepted[0].source_file == "customer_feedback.md"


def test_hallucinated_span_is_rejected(request_fixture):
    """The most important check: a quotation that is not in the text we sent.

    Without it, a paraphrase would be printed in the report as verbatim evidence.
    """
    outcome = validate_candidates(
        (_candidate(span="the waistband rolls down constantly all day"),), request_fixture
    )
    assert outcome.accepted == ()
    assert "not a literal substring" in outcome.rejections[0]


def test_out_of_vocabulary_theme_is_rejected(request_fixture):
    outcome = validate_candidates((_candidate(theme="fit_waistband_catastrophe"),), request_fixture)
    assert outcome.accepted == ()
    assert "outside the closed vocabulary" in outcome.rejections[0]


def test_theme_from_the_wrong_source_is_rejected(request_fixture):
    """In-vocabulary but not permitted for this source, so still a schema violation."""
    outcome = validate_candidates((_candidate(theme="supply_delay"),), request_fixture)
    assert outcome.accepted == ()
    assert "not permitted for source" in outcome.rejections[0]


def test_unknown_locator_is_rejected(request_fixture):
    outcome = validate_candidates((_candidate(locator="Review #9999"),), request_fixture)
    assert outcome.accepted == ()
    assert "was not part of this request" in outcome.rejections[0]


def test_bad_polarity_and_confidence_are_rejected(request_fixture):
    assert "polarity" in validate_candidates(
        (_candidate(polarity="catastrophic"),), request_fixture
    ).rejections[0]
    assert "outside 0.0-1.0" in validate_candidates(
        (_candidate(confidence=1.7),), request_fixture
    ).rejections[0]
    assert "not a number" in validate_candidates(
        (_candidate(confidence="high"),), request_fixture
    ).rejections[0]


def test_missing_fields_and_non_objects_are_rejected(request_fixture):
    stripped = _candidate()
    del stripped["span"]
    assert "missing required field" in validate_candidates(
        (stripped,), request_fixture
    ).rejections[0]
    assert "not a JSON object" in validate_candidates(
        (["not", "an", "object"],), request_fixture  # type: ignore[arg-type]
    ).rejections[0]


def test_duplicate_locator_theme_pairs_collapse(request_fixture):
    """A verbose response must not be able to inflate a count."""
    outcome = validate_candidates((_candidate(), _candidate(confidence=0.5)), request_fixture)
    assert len(outcome.accepted) == 1
    assert "duplicate" in outcome.rejections[0]


def test_rejection_share_drives_the_fallback_decision(request_fixture):
    outcome = validate_candidates(
        (_candidate(), _candidate(theme="not_a_theme"), _candidate(locator="Review #1")),
        request_fixture,
    )
    assert len(outcome.accepted) == 1
    assert len(outcome.rejections) == 2
    assert outcome.rejection_share == pytest.approx(2 / 3)


def test_vocabulary_is_closed_and_partitioned():
    assert set(THEME_VOCABULARY) == set(CUSTOMER_THEMES) | set(OPERATIONAL_THEMES)
    assert not set(CUSTOMER_THEMES) & set(OPERATIONAL_THEMES)


def test_four_batched_requests_regardless_of_record_count(sources):
    """Cost is bounded by a constant, not by how many reviews exist."""
    requests = build_requests(sources)
    assert len(requests) == 4
    counts = {request.source_name: len(request.records) for request in requests}
    # 60 records, 4 calls: 20 reviews, 18 return details, 16 note bullets, 6 task notes.
    assert counts == {"feedback": 20, "returns": 18, "notes": 16, "campaign": 6}
    assert sum(counts.values()) == 60


def test_lexicon_reads_semantics_a_keyword_count_would_miss(context):
    """The two cases the sample data plants to defeat literal keyword matching."""
    waistband = {
        item.locator for item in context.themes_for("feedback", "fit_waistband_rolling")
    }
    # Review #4502 never uses the word waistband.
    assert "Review #4502" in waistband
    assert len(waistband) == 7

    # RTN-8809's detail is "Rolls down when sitting" with no waist term at all.
    returns_waistband = {
        item.locator for item in context.themes_for("returns", "fit_waistband_rolling")
    }
    assert "RTN-8809" in returns_waistband

    # Absence as a signal: nothing here says the word risk.
    absent = {item.span for item in context.themes_for("notes", "absent_update")}
    assert "No update yet" in absent
    assert "has not yet responded" in absent
    assert "does not have a new ETA" in absent


def test_lexicon_polarity_survives_two_patterns_on_one_theme(context):
    """A coverage claim saying "tight, not fine" must not be labelled positive."""
    by_locator = {
        item.locator: item.polarity for item in context.themes_for("notes", "coverage_claim")
    }
    assert by_locator["2026-02-10 bullet 1"] == "positive"
    assert by_locator["2026-02-17 bullet 1"] == "negative"
    assert by_locator["2026-02-26 bullet 2"] == "negative"


def test_every_lexicon_span_is_a_literal_substring(sources):
    """Proves the lexicon obeys the same contract the model is held to."""
    bundle = run_extraction(sources, LexiconExtractor())
    assert bundle.stats.themes_rejected == 0
    assert bundle.stats.fell_back is False

    texts: dict[str, str] = {}
    for request in build_requests(sources):
        for record in request.records:
            texts[record.locator] = record.text

    for extractions in bundle.by_source.values():
        for item in extractions:
            assert item.span in texts[item.locator], item
            assert item.theme in THEME_VOCABULARY


def test_lexicon_run_costs_nothing_and_makes_no_calls(sources):
    stats = run_extraction(sources, LexiconExtractor()).stats
    assert stats.mode == "lexicon"
    assert stats.llm_calls == 0
    assert stats.input_tokens == 0
    assert stats.estimated_cost_usd == 0.0


def test_extraction_is_deterministic(sources):
    first = run_extraction(sources, LexiconExtractor())
    second = run_extraction(sources, LexiconExtractor())
    assert first.by_source == second.by_source


# --------------------------------------------------------------------------
# Fallback, which is the only Bedrock path reachable without credentials
# --------------------------------------------------------------------------


class _FailingClient:
    """A client that fails the way an expired token or a missing boto3 does."""

    name = "bedrock"

    def __init__(self, error: str = "boto3 is not installed") -> None:
        self.error = error
        self.calls = 0

    def extract(self, request):
        self.calls += 1
        return ClientResult(error=self.error)


class _HallucinatingClient:
    """A client that answers, but mostly with spans that are not in the text."""

    name = "bedrock"

    def extract(self, request):
        candidates = []
        for index, record in enumerate(request.records):
            candidates.append(
                {
                    "locator": record.locator,
                    "theme": request.allowed_themes[0],
                    "polarity": "negative",
                    # Every third candidate is real; the rest are invented.
                    "span": record.text[:12] if index % 3 == 0 else "not in the source text",
                    "confidence": 0.9,
                }
            )
        return ClientResult(candidates=tuple(candidates), calls=1)


def test_a_client_error_falls_back_per_source_and_still_extracts(sources):
    client = _FailingClient()
    bundle = run_extraction(sources, client)

    assert client.calls == 4
    assert bundle.stats.fell_back is True
    assert bundle.stats.mode == "bedrock"
    # The report is still complete: the lexicon covered every source.
    assert set(bundle.by_source) == {"feedback", "returns", "notes", "campaign"}
    assert bundle.stats.themes_accepted > 0
    assert bundle.stats.estimated_cost_usd == 0.0


def test_one_identical_cause_is_reported_once_not_once_per_source(sources):
    """Four sources failing for one reason is one thing to fix, not four."""
    reason = run_extraction(sources, _FailingClient()).stats.fallback_reason
    assert reason is not None
    assert reason.count("boto3 is not installed") == 1
    for name in ("customer_feedback.md", "returns_data.csv", "launch_notes.md"):
        assert name in reason


def test_too_many_invalid_spans_discards_the_whole_source(sources):
    """Partial compliance is not partial trust: the surviving spans go too."""
    bundle = run_extraction(sources, _HallucinatingClient())

    assert bundle.stats.fell_back is True
    assert "failed validation" in (bundle.stats.fallback_reason or "")
    assert bundle.stats.themes_rejected > 0

    # And what landed is the lexicon's output, which obeys the span contract.
    texts = {
        record.locator: record.text
        for request in build_requests(sources)
        for record in request.records
    }
    for extractions in bundle.by_source.values():
        for item in extractions:
            assert item.span in texts[item.locator]


# --------------------------------------------------------------------------
# Why a Bedrock reply failed to parse, which decides whether a retry can help
# --------------------------------------------------------------------------


class _StubRuntime:
    """Stands in for a bedrock-runtime client, so no network or boto3 is needed."""

    def __init__(self, text: str, stop_reason: str) -> None:
        self.text = text
        self.stop_reason = stop_reason

    def converse(self, **_kwargs):
        return {
            "output": {"message": {"content": [{"text": self.text}]}},
            "stopReason": self.stop_reason,
            "usage": {"inputTokens": 1571, "outputTokens": 2000},
        }


def _extract_with(text: str, stop_reason: str, request_fixture) -> ClientResult:
    from app.llm import BedrockExtractor, ResponseCache

    extractor = BedrockExtractor(
        cache=ResponseCache(enabled=False),
        runtime_client=_StubRuntime(text, stop_reason),
    )
    return extractor.extract(request_fixture)


def test_hitting_the_output_cap_is_reported_as_truncation_not_as_a_bad_model(request_fixture):
    """The two look identical after parsing fails, but only one is fixed by a retry.

    Observed live: exhaustive multi-label output on launch_notes.md ran past a
    2,000-token cap and was cut mid-JSON, which the generic message blamed on the
    model instead of on the budget.
    """
    truncated = '{"extractions": [{"locator": "Review #4471", "theme": "fit_wa'
    result = _extract_with(truncated, "max_tokens", request_fixture)

    assert result.candidates == ()
    assert "output cap" in (result.error or "")
    assert "LLM_MAX_OUTPUT_TOKENS" in (result.error or "")
    # The token counts still land, so a truncated call is not a free call.
    assert result.output_tokens == 2000


def test_a_complete_but_unparseable_reply_still_reports_a_bad_model(request_fixture):
    """Guards the new branch against absorbing every parse failure."""
    result = _extract_with("Sure! Here are the themes I found.", "end_turn", request_fixture)

    assert result.candidates == ()
    assert result.error == "model response was not the expected JSON object"


def test_the_report_records_which_model_produced_the_themes(sources):
    """"Mode: bedrock" does not identify an extractor; the model ID is overridable."""
    from app.llm import BedrockExtractor, ResponseCache

    extractor = BedrockExtractor(
        model_id="test.model-v9",
        cache=ResponseCache(enabled=False),
        runtime_client=_StubRuntime("not json", "end_turn"),
    )
    # Falls back to the lexicon, and still names the model that was asked.
    assert run_extraction(sources, extractor).stats.model_id == "test.model-v9"

    # The lexicon has no model, so the field stays empty rather than inventing one.
    assert run_extraction(sources, LexiconExtractor()).stats.model_id is None


def test_the_output_cap_leaves_room_for_the_densest_source():
    """launch_notes.md needed just over 2,000 tokens once labelling went exhaustive."""
    from app.policy import LLM_MAX_OUTPUT_TOKENS

    assert LLM_MAX_OUTPUT_TOKENS >= 4_000


def test_the_prompt_asks_for_every_applicable_theme_not_just_the_clearest(sources):
    """Live Bedrock read a leading 'at most one' cap as one theme per record.

    That halved the multi-label rate and dropped a real risk below its
    materiality line, so the instruction is asserted rather than left to prose.
    """
    from app.llm.prompts import SYSTEM_PROMPT

    assert "multi-label" in SYSTEM_PROMPT
    assert "exhaustively" in SYSTEM_PROMPT

    # The lexicon shows the shape the prompt is asking the model to match.
    multi = sum(
        1
        for extractions in run_extraction(sources, LexiconExtractor()).by_source.values()
        for count in _locator_counts(extractions).values()
        if count > 1
    )
    assert multi > 0


def _locator_counts(extractions) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in extractions:
        counts[item.locator] = counts.get(item.locator, 0) + 1
    return counts


def test_a_fallback_run_still_produces_all_eight_fields(data_dir):
    """The end-to-end consequence: a dead LLM costs confidence, not a report."""
    from app.orchestrator import RunOptions, run
    from app.report.fields import KEYS

    report = run(RunOptions(data_dir=data_dir, llm="bedrock", client=_FailingClient()))

    assert report.metadata.extraction.fell_back is True
    assert report.escalation.required is True
    assert any("fell back to the lexicon" in item for item in report.escalation.triggers)
    assert any("fell back to the deterministic lexicon" in item for item in report.confidence.reducers)

    payload = json.loads(render_json(report))
    for key in KEYS:
        assert key in payload
    assert payload["top_risks"]


# --------------------------------------------------------------------------
# An empty result is an answer, not a failure
# --------------------------------------------------------------------------


class _SilentClient:
    """Returns a well-formed, empty extraction, which the contract permits."""

    name = "silent"

    def extract(self, request):
        return ClientResult(candidates=(), calls=1)


def test_a_source_with_no_applicable_theme_is_not_a_fallback(tmp_path, data_dir):
    """The contract says a record may carry no theme, so a source may carry none.

    Treating emptiness as failure also made the default offline run "fall back to
    the lexicon" from the lexicon: an identical rerun, recorded as a degradation,
    charged against confidence, and escalated for human review.
    """
    import json as json_module

    from app.orchestrator import RunOptions, run

    data = json_module.loads((data_dir / "campaign_checklist.json").read_text())
    for task in data["campaign_tasks"]:
        task["status"] = "complete"
        task["notes"] = "Done."
    (tmp_path / "campaign_checklist.json").write_text(json_module.dumps(data))

    report = run(RunOptions(data_dir=tmp_path))
    assert report.metadata.extraction.fell_back is False
    assert report.metadata.extraction.fallback_reason is None
    assert not any("lexicon" in item for item in report.confidence.reducers)
    assert not any("lexicon" in item for item in report.escalation.triggers)


def test_an_empty_reply_is_only_a_fallback_when_the_lexicon_finds_more(sources):
    """A mute model is still worth catching, but only when substitution changes something."""
    bundle = run_extraction(sources, _SilentClient())
    assert bundle.stats.fell_back is True
    assert bundle.stats.themes_accepted > 0

    # And the recorded reason names emptiness rather than a client error.
    assert "no usable themes" in (bundle.stats.fallback_reason or "")
