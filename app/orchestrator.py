"""The pipeline: load, extract, analyze, score, render.

This is the only module that knows the order of the stages, and the only one that
chooses which extraction client to use. It resolves ``--data-dir`` safely, treats
a single unusable source as a degradation and a total absence of input as a hard
failure, and never lets a wall clock into report content.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from app.analysis import (
    AnalysisContext,
    analyze_campaign,
    analyze_catalog,
    analyze_feedback,
    analyze_inventory,
    analyze_notes,
    orphaned_signal_findings,
    theme_agreement,
)
from app.extraction import LexiconExtractor, run_extraction
from app.loaders.sources import load_sources
from app.models import (
    Finding,
    LaunchContext,
    ReadinessReport,
    RunMetadata,
)
from app.policy import DEFAULT_AS_OF, POLICY_VERSION
from app.text import counted, joined
from app.scoring import (
    actionable_risks,
    assess_confidence,
    determine_escalation,
    merge_findings,
    overall_status,
    recommended_actions,
    split_risks,
    summarize_magnitudes,
)

logger = logging.getLogger(__name__)


class NoUsableInputError(Exception):
    """Raised when no source file yielded a usable record.

    The only hard failure in the pipeline. Anything less - one missing file, one
    malformed row - degrades the report instead.
    """


@dataclass(frozen=True)
class RunOptions:
    data_dir: Path
    as_of: str = DEFAULT_AS_OF
    llm: str = "none"
    bedrock_model_id: str | None = None
    bedrock_region: str | None = None
    use_cache: bool = True
    # An explicit extraction client, bypassing construction from the flags above.
    # The CLI never sets it; it exists so the Bedrock code path - including its
    # failure and fallback behaviour - is testable without credentials.
    client: object | None = None


def resolve_data_dir(raw: str | Path) -> Path:
    """Resolve and validate the input directory.

    SECURITY-REVIEW: user-controlled filesystem path. Resolved to an absolute
    real path and required to be an existing directory, so a traversal string or a
    symlink to a file is rejected here rather than reaching a loader.
    """
    path = Path(raw).expanduser().resolve()
    if not path.exists():
        raise NoUsableInputError(f"data directory not found: {path}")
    if not path.is_dir():
        raise NoUsableInputError(f"data directory is not a directory: {path}")
    return path


def _build_client(options: RunOptions) -> object:
    if options.client is not None:
        return options.client
    if options.llm != "bedrock":
        return LexiconExtractor()
    # Imported lazily so the offline path never touches the optional dependency.
    from app.llm import BedrockExtractor, ResponseCache

    # Present tense here read as "a fallback is happening now" rather than as the
    # policy for a call that has not been made yet. An actual fallback is a WARNING
    # naming the cause, so this line says only what is about to be attempted.
    logger.info(
        "using bedrock for extraction; a source reverts to the lexicon only if its call fails"
    )
    return BedrockExtractor(
        model_id=options.bedrock_model_id,
        region=options.bedrock_region,
        cache=ResponseCache(enabled=options.use_cache),
    )


def run(options: RunOptions) -> ReadinessReport:
    data_dir = resolve_data_dir(options.data_dir)
    as_of = date.fromisoformat(options.as_of)

    sources = load_sources(data_dir)
    if sources.usable_source_count == 0:
        raise NoUsableInputError(
            f"no usable input found in {data_dir}; expected at least one of "
            f"{', '.join(sorted(sources.source_filenames.values()))}"
        )

    bundle = run_extraction(sources, _build_client(options))

    launch = sources.launch or LaunchContext(
        launch_id="UNKNOWN",
        launch_name="Unknown launch",
        launch_date="",
        paid_media_start_date="",
        email_send_date="",
        influencer_seeding_date="",
    )
    context = AnalysisContext(
        as_of=as_of, launch=launch, sources=sources, themes=bundle.by_source
    )

    notes_analysis = analyze_notes(context)
    findings: tuple[Finding, ...] = (
        analyze_inventory(context)
        + analyze_catalog(context)
        + analyze_campaign(context)
        + analyze_feedback(context)
        + notes_analysis.findings
    )

    # A note signal supports a problem another module owns. If a source failed to
    # load there may be no such module, and the signal is carried explicitly
    # rather than dropped. Empty on a clean run.
    findings += orphaned_signal_findings(
        context, notes_analysis, frozenset(finding.problem_key for finding in findings)
    )

    risks = merge_findings(findings, notes_analysis.supporting)
    top_risks, watch_items = split_risks(risks)
    status, status_reason = overall_status(risks, sources.load_results)

    agreement = theme_agreement(context)
    confidence = assess_confidence(
        risks=risks,
        load_results=sources.load_results,
        extraction_fell_back=bundle.stats.fell_back,
        theme_agreement_rate=agreement.rate if agreement.compared else None,
        extra_reducers=notes_analysis.confidence_notes,
    )
    escalation = determine_escalation(
        risks=risks,
        status=status,
        contradictions=notes_analysis.contradictions,
        load_results=sources.load_results,
        extraction_fell_back=bundle.stats.fell_back,
    )

    from app.llm.prompts import PROMPT_VERSION

    return ReadinessReport(
        launch_name=launch.launch_name,
        status=status,
        status_reason=status_reason,
        executive_summary=_executive_summary(
            context=context,
            status_reason=status_reason,
            risks=risks,
            top_risks=top_risks,
            agreement_compared=agreement.compared,
            agreement_agreed=agreement.agreed,
        ),
        risks=top_risks,
        actions=recommended_actions(actionable_risks(risks), findings),
        confidence=confidence,
        escalation=escalation,
        watch_items=watch_items,
        data_gaps=_data_gaps(sources, bundle),
        contradictions=notes_analysis.contradictions,
        metadata=RunMetadata(
            as_of=options.as_of,
            data_dir=str(data_dir),
            extraction=bundle.stats,
            load_results=sources.load_results,
            policy_version=POLICY_VERSION,
            prompt_version=PROMPT_VERSION,
        ),
    )


def _mid_sentence(text: str) -> str:
    """Lower an initial capital so a status reason reads as a clause, not a new sentence.

    Left alone when the second character is also uppercase, which would be an
    acronym rather than sentence case.
    """
    if len(text) > 1 and text[0].isupper() and not text[1].isupper():
        return text[0].lower() + text[1:]
    return text


def _executive_summary(
    *,
    context: AnalysisContext,
    status_reason: str,
    risks: tuple,
    top_risks: tuple,
    agreement_compared: int,
    agreement_agreed: int,
) -> tuple[str, ...]:
    """Assemble the summary from computed values.

    Deliberately templated from numbers rather than generated: the summary is the
    part of the report a director quotes in a meeting, so every clause in it has to
    be traceable to a citation elsewhere in the same document.
    """
    launch = context.launch
    days_to_launch = context.days_until(launch.launch_date)
    exposure = summarize_magnitudes(risks)

    lines: list[str] = []
    opening = f"As of {context.as_of.isoformat()}, {launch.launch_name} ({launch.launch_id})"
    reason = _mid_sentence(status_reason)
    if days_to_launch is None or not launch.launch_date:
        # An absent or unparseable launch date makes the timing question
        # unanswerable. Defaulting the count to zero answered it, and wrongly:
        # "is 0 days from its  launch date" both asserted today and left a gap
        # where the date belongs.
        lines.append(
            f"{opening} has no usable launch date in the source files, so time to launch "
            f"could not be assessed, and {reason}."
        )
    else:
        lines.append(
            f"{opening} is {counted(days_to_launch, 'day')} from its {launch.launch_date} "
            f"launch date, and {reason}."
        )

    if top_risks:
        headline = top_risks[0]
        lines.append(
            f"The single most significant risk is {headline.risk_id}: {headline.title}. "
            f"It is graded {headline.severity.label} because {headline.severity_reason}."
        )

    if exposure is not None:
        if exposure.kind == "unmet_demand_usd":
            lines.append(
                f"Computed launch-week exposure across the ranked risks is {exposure.label}, "
                f"calculated from inventory.csv joined to price_usd in product_catalog.json "
                f"rather than reported by any source."
            )
        else:
            lines.append(
                f"Computed launch-week exposure across the ranked risks is {exposure.label}, "
                f"counted from inventory.csv rather than reported by any source. No unit "
                f"prices were available, so the shortfall cannot be valued in dollars."
            )

    milestones = context.milestones()
    imminent = [
        (name, value)
        for name, value in milestones
        if context.days_until(value) is not None and context.days_until(value) >= 0
    ]
    if imminent:
        rendered = joined(
            f"{name} on {value.isoformat()} in {counted(context.days_until(value) or 0, 'day')}"
            for name, value in imminent
        )
        lines.append(f"Upcoming campaign milestones: {rendered}.")

    if agreement_compared:
        lines.append(
            f"Theme extraction from free text agreed with the independent, human-written "
            f"return_reason_category column on {agreement_agreed} of {agreement_compared} "
            f"returns, which is the accuracy check on the one part of this pipeline that "
            f"interprets prose."
        )

    return tuple(lines)


def _data_gaps(sources: object, bundle: object) -> tuple[str, ...]:
    """Disclose every source problem and every dropped extraction, by name."""
    gaps: list[str] = []
    for result in sources.load_results:  # type: ignore[attr-defined]
        if not result.usable:
            gaps.append(
                f"{result.source_file}: {result.status.value} - "
                f"{'; '.join(result.warnings) or 'no detail available'}"
            )
        elif result.warnings:
            gaps.append(
                f"{result.source_file}: loaded with "
                f"{counted(len(result.warnings), 'warning')} - "
                f"{'; '.join(result.warnings)}"
            )

    stats = bundle.stats  # type: ignore[attr-defined]
    if stats.fell_back:
        gaps.append(f"theme extraction fell back to the lexicon: {stats.fallback_reason}")
    if stats.themes_rejected:
        gaps.append(
            f"{counted(stats.themes_rejected, 'extraction candidate')} failed schema "
            f"validation and were dropped"
        )

    # inventory.csv has no arrival-date column, so this gap is structural rather
    # than a parse failure, and it is disclosed on every run.
    gaps.append(
        "inventory.csv carries no inbound arrival date, so whether units_incoming lands "
        "before launch week is inferred from dated notes rather than measured"
    )
    return tuple(gaps)
