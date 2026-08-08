"""Runs extraction: build requests, call the client, validate, fall back per source.

The fallback is per source rather than per run, so one prompt that misbehaves
does not discard the three that worked. Every failure mode - a client error, a
rejection share above the policy ceiling, or an empty result - lands the affected
source on the lexicon and records the reason in run metadata.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from app.extraction.lexicon import LexiconExtractor
from app.extraction.schema import (
    CUSTOMER_THEMES,
    OPERATIONAL_THEMES,
    ClientResult,
    ExtractionRequest,
    TextRecord,
)
from app.extraction.validator import validate_candidates
from app.loaders.sources import LoadedSources
from app.models import ExtractionStats, ThemeExtraction
from app.text import joined
from app.policy import (
    BEDROCK_INPUT_COST_PER_MTOK,
    BEDROCK_OUTPUT_COST_PER_MTOK,
    LLM_MAX_REJECTION_SHARE,
)

logger = logging.getLogger(__name__)

_CUSTOMER_GUIDANCE = (
    "Label the product problem the customer describes, not the words they used. "
    "A review that says the elastic at the top rolls is describing the same "
    "problem as one that says the waistband rolls down."
)

_OPERATIONAL_GUIDANCE = (
    "Label the operational signal in the bullet, including signals of absence: "
    "an update that has not arrived, an ETA restated across several updates, or "
    "two teams acting on incompatible assumptions without either saying so."
)


@dataclass(frozen=True)
class ExtractionBundle:
    by_source: dict[str, tuple[ThemeExtraction, ...]]
    stats: ExtractionStats

    def for_source(self, source_name: str) -> tuple[ThemeExtraction, ...]:
        return self.by_source.get(source_name, ())


def build_requests(sources: LoadedSources) -> tuple[ExtractionRequest, ...]:
    """One batched request per free-text source. Four, fixed, regardless of volume."""
    requests: list[ExtractionRequest] = []

    if sources.reviews:
        requests.append(
            ExtractionRequest(
                source_name="feedback",
                source_file=sources.source_filenames["feedback"],
                records=tuple(
                    TextRecord(locator=review.locator, text=review.text)
                    for review in sources.reviews
                ),
                allowed_themes=CUSTOMER_THEMES,
                guidance=_CUSTOMER_GUIDANCE,
            )
        )

    if sources.returns:
        requests.append(
            ExtractionRequest(
                source_name="returns",
                source_file=sources.source_filenames["returns"],
                records=tuple(
                    TextRecord(locator=record.return_id, text=record.return_reason_detail)
                    for record in sources.returns
                    if record.return_reason_detail
                ),
                allowed_themes=CUSTOMER_THEMES,
                guidance=_CUSTOMER_GUIDANCE,
            )
        )

    if sources.note_bullets:
        requests.append(
            ExtractionRequest(
                source_name="notes",
                source_file=sources.source_filenames["notes"],
                records=tuple(
                    TextRecord(locator=bullet.locator, text=bullet.text)
                    for bullet in sources.note_bullets
                ),
                allowed_themes=OPERATIONAL_THEMES,
                guidance=_OPERATIONAL_GUIDANCE,
            )
        )

    task_notes = tuple(
        TextRecord(locator=task.locator, text=task.notes)
        for task in sources.campaign_tasks
        if task.notes
    )
    if task_notes:
        requests.append(
            ExtractionRequest(
                source_name="campaign",
                source_file=sources.source_filenames["campaign"],
                records=task_notes,
                allowed_themes=OPERATIONAL_THEMES,
                guidance=_OPERATIONAL_GUIDANCE,
            )
        )

    return tuple(requests)


def _group_by_cause(fallbacks: list[tuple[str, str]]) -> dict[str, list[str]]:
    """Which sources fell back for each distinct reason, in request order."""
    by_cause: dict[str, list[str]] = {}
    for source_file, cause in fallbacks:
        by_cause.setdefault(cause, []).append(source_file)
    return by_cause


def _summarize_fallbacks(fallbacks: list[tuple[str, str]]) -> str | None:
    """The run-metadata summary of why extraction fell back, grouped by cause."""
    if not fallbacks:
        return None
    return "; ".join(
        f"{cause} ({joined(affected)})" for cause, affected in _group_by_cause(fallbacks).items()
    )


def run_extraction(sources: LoadedSources, client: object) -> ExtractionBundle:
    """Extract themes from every free-text source through ``client``.

    ``client`` need only satisfy the ``LLMClient`` protocol. The lexicon is passed
    here on the default path; ``BedrockExtractor`` is passed under ``--llm bedrock``.
    """
    lexicon = LexiconExtractor()
    requests = build_requests(sources)

    by_source: dict[str, tuple[ThemeExtraction, ...]] = {}
    accepted_total = 0
    rejected_total = 0
    rejection_reasons: list[str] = []
    fallbacks: list[tuple[str, str]] = []
    calls = 0
    cache_hits = 0
    input_tokens = 0
    output_tokens = 0

    for request in requests:
        result: ClientResult = client.extract(request)  # type: ignore[attr-defined]
        calls += result.calls
        cache_hits += result.cache_hits
        input_tokens += result.input_tokens
        output_tokens += result.output_tokens

        fallback_reason: str | None = None
        if result.error:
            fallback_reason = result.error
        else:
            outcome = validate_candidates(result.candidates, request)
            rejected_total += len(outcome.rejections)
            rejection_reasons.extend(outcome.rejections)
            if outcome.rejections:
                # Log the count and the reasons, never the model's raw response,
                # which contains source text.
                logger.warning(
                    "%s: dropped %d extraction candidate(s) that failed validation",
                    request.source_file,
                    len(outcome.rejections),
                )
            if outcome.rejection_share > LLM_MAX_REJECTION_SHARE:
                fallback_reason = (
                    f"{outcome.rejection_share:.0%} of candidates failed validation, above the "
                    f"{LLM_MAX_REJECTION_SHARE:.0%} ceiling"
                )
            elif not outcome.accepted and request.records:
                # The contract allows a record to carry no theme, so a source
                # carrying none is a valid answer rather than a failure. It can also
                # be a mute model, so the lexicon gets a look - but this only counts
                # as a fallback if the lexicon finds something the client missed.
                # Substituting empty for empty changes nothing and must not cost
                # confidence or trigger review, least of all on the default path
                # where the client already is the lexicon.
                recovered = validate_candidates(lexicon.extract(request).candidates, request)
                if recovered.accepted:
                    fallback_reason = "extractor returned no usable themes"
                else:
                    by_source[request.source_name] = outcome.accepted
            else:
                by_source[request.source_name] = outcome.accepted
                accepted_total += len(outcome.accepted)

        if fallback_reason is not None:
            fallbacks.append((request.source_file, fallback_reason))
            outcome = validate_candidates(lexicon.extract(request).candidates, request)
            by_source[request.source_name] = outcome.accepted
            accepted_total += len(outcome.accepted)
            rejected_total += len(outcome.rejections)
            rejection_reasons.extend(outcome.rejections)

    # One line per distinct cause rather than per source: a missing credential
    # fails all four for one reason, and repeating it four times buries it.
    for cause, affected in _group_by_cause(fallbacks).items():
        logger.warning("fell back to the lexicon for %s: %s", joined(affected), cause)

    mode = getattr(client, "name", "unknown")
    estimated_cost = (
        input_tokens / 1_000_000 * BEDROCK_INPUT_COST_PER_MTOK
        + output_tokens / 1_000_000 * BEDROCK_OUTPUT_COST_PER_MTOK
    )

    stats = ExtractionStats(
        mode=mode,
        model_id=getattr(client, "model_id", None),
        themes_accepted=accepted_total,
        themes_rejected=rejected_total,
        rejection_reasons=tuple(rejection_reasons),
        fell_back=bool(fallbacks),
        fallback_reason=_summarize_fallbacks(fallbacks),
        llm_calls=calls,
        cache_hits=cache_hits,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        estimated_cost_usd=round(estimated_cost, 6),
    )
    return ExtractionBundle(by_source=by_source, stats=stats)
