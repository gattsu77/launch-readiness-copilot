"""Markdown renderer: the report a merchandising director reads cold.

The eight required headings appear in order and by name. Extras (Data Gaps,
Contradictions Resolved, Watch Items, Run Metadata) come after them and never
replace one.
"""

from __future__ import annotations

from app.models import ReadinessReport, Risk
from app.report.fields import HEADINGS as REQUIRED_FIELDS
from app.scoring import score_breakdown
from app.text import counted


def render_markdown(report: ReadinessReport) -> str:
    lines: list[str] = ["# Launch Readiness Report", ""]

    lines += [f"## {REQUIRED_FIELDS[0]}", "", report.launch_name, ""]

    lines += [
        f"## {REQUIRED_FIELDS[1]}",
        "",
        f"**{report.status.label}** - {report.status_reason}.",
        "",
    ]

    lines += [f"## {REQUIRED_FIELDS[2]}", ""]
    if report.executive_summary:
        # One blank line between each, so markdown renders them as separate
        # paragraphs instead of collapsing five findings into one wall of text.
        for paragraph in report.executive_summary:
            lines += [paragraph, ""]
    else:
        lines += ["No summary could be produced from the available inputs.", ""]

    lines += [f"## {REQUIRED_FIELDS[3]}", ""]
    if not report.risks:
        lines += ["No risks above the watch-item threshold were identified.", ""]
    for index, risk in enumerate(report.risks, start=1):
        lines += _risk_block(index, risk)

    lines += [f"## {REQUIRED_FIELDS[4]}", ""]
    lines += _evidence_section(report)

    lines += [f"## {REQUIRED_FIELDS[5]}", ""]
    if not report.actions:
        lines += ["No actions were derived; no risks were identified.", ""]
    for action in report.actions:
        lines += [
            f"**{action.action_id} - {action.action}**",
            "",
            f"- Owner: {action.owner}",
            f"- Urgency: {action.urgency}",
            f"- Why: {action.rationale}",
            f"- Addresses: {', '.join(action.risk_ids)}",
            "",
        ]

    lines += [f"## {REQUIRED_FIELDS[6]}", "", f"**{report.confidence.level.label}**", ""]
    if report.confidence.reducers:
        lines += ["What reduced confidence:", ""]
        lines += [f"- {reason}" for reason in report.confidence.reducers]
        lines += [""]
    if report.confidence.raisers:
        lines += ["What supported confidence:", ""]
        lines += [f"- {reason}" for reason in report.confidence.raisers]
        lines += [""]

    lines += [
        f"## {REQUIRED_FIELDS[7]}",
        "",
        f"**{'Yes' if report.escalation.required else 'No'}**",
        "",
    ]
    if report.escalation.triggers:
        lines += ["Triggers that fired:", ""]
        lines += [f"- {trigger}" for trigger in report.escalation.triggers]
        lines += [""]
    else:
        lines += ["No escalation trigger fired.", ""]

    if report.contradictions:
        lines += ["## Contradictions Resolved", ""]
        for contradiction in report.contradictions:
            lines += [
                f"### {contradiction.topic}",
                "",
                f"- **Resolved position:** {contradiction.resolved_position}",
                f"- **Rule applied:** {contradiction.resolution_rule}",
            ]
            for superseded in contradiction.superseded:
                lines.append(f"- **Superseded:** {superseded}")
            lines.append("")

    if report.watch_items:
        lines += [
            "## Watch Items",
            "",
            "Risks that fell below the Top Risks cut. Monitored, not actioned pre-launch.",
            "",
        ]
        for risk in report.watch_items:
            lines += [
                f"- **{risk.risk_id}** ({risk.severity.label}) - {risk.title}. "
                f"{risk.magnitude.label}.",
            ]
        lines.append("")

    if report.data_gaps:
        lines += ["## Data Gaps and Caveats", ""]
        lines += [f"- {gap}" for gap in report.data_gaps]
        lines.append("")

    lines += _metadata_section(report)

    return "\n".join(lines).rstrip() + "\n"


def _risk_block(index: int, risk: Risk) -> list[str]:
    breakdown = score_breakdown(risk)
    return [
        f"### {index}. {risk.title}",
        "",
        f"- **Risk ID:** {risk.risk_id}",
        f"- **Severity:** {risk.severity.label} ({risk.risk_class.label} class)",
        f"- **Magnitude:** {risk.magnitude.label}",
        f"- **Blast radius:** {risk.blast_radius.label}",
        f"- **Confirmed by:** {', '.join(risk.corroborating_sources)}",
        f"- **Recoverability:** {risk.recoverability_note}",
        *(
            [
                f"- **Threatens:** {risk.threatened_milestone} in "
                f"{counted(risk.days_to_milestone, 'day')}"
            ]
            if risk.threatened_milestone and risk.days_to_milestone is not None
            else []
        ),
        f"- **Why it ranks here:** {breakdown.one_line}",
        "",
        risk.detail,
        "",
    ]


def _evidence_section(report: ReadinessReport) -> list[str]:
    lines: list[str] = []
    groups = list(report.risks) + list(report.watch_items)
    if not groups:
        return ["No evidence was collected because no risks were identified.", ""]

    for risk in groups:
        lines += [f"### {risk.risk_id} - {risk.title}", ""]
        for ref in risk.evidence:
            lines.append(f"- `{ref.source_file}`, {ref.locator}: {ref.excerpt}")
        lines.append("")
    return lines


def _metadata_section(report: ReadinessReport) -> list[str]:
    metadata = report.metadata
    extraction = metadata.extraction
    lines = [
        "## Run Metadata",
        "",
        f"- **As-of date:** {metadata.as_of} (fixed from the latest dated note; no wall-clock "
        f"time enters this report)",
        f"- **Policy version:** {metadata.policy_version}",
        f"- **Prompt version:** {metadata.prompt_version}",
        f"- **Extraction mode:** {extraction.mode}",
    ]
    if extraction.model_id is not None:
        lines.append(f"- **Model:** `{extraction.model_id}`")
    lines += [
        f"- **Themes accepted / rejected:** {extraction.themes_accepted} / "
        f"{extraction.themes_rejected}",
        f"- **LLM calls / cache hits:** {extraction.llm_calls} / {extraction.cache_hits}",
        f"- **Tokens in / out:** {extraction.input_tokens} / {extraction.output_tokens}",
        f"- **Estimated LLM cost:** ${extraction.estimated_cost_usd:.6f}",
    ]
    if extraction.fell_back:
        lines.append(f"- **Fell back to lexicon:** yes - {extraction.fallback_reason}")
    lines.append("")
    lines += ["| Source file | Status | Records | Warnings |", "| --- | --- | --- | --- |"]
    for result in metadata.load_results:
        lines.append(
            f"| `{result.source_file}` | {result.status.value} | {result.record_count} | "
            f"{len(result.warnings)} |"
        )
    lines.append("")
    return lines
