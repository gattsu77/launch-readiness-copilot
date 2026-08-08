"""JSON renderer: the same content as the markdown, shaped for downstream use.

Carries every ``EvidenceRef``, every score breakdown, and the run metadata, so a
dashboard or a regression harness can consume the report without parsing prose.
Keys are written in a fixed order and ``json.dumps`` is called with
``sort_keys=False``, so the byte output is stable across runs.
"""

from __future__ import annotations

import json
from typing import Any

from app.models import EvidenceRef, ReadinessReport, Risk
from app.report.fields import KEYS as REQUIRED_FIELD_KEYS
from app.scoring import score_breakdown


def render_json(report: ReadinessReport) -> str:
    # allow_nan=False so a non-finite number raises here rather than being written
    # as the NaN or Infinity tokens, which Python reads back and no other JSON
    # parser accepts. Loaders reject non-finite input, so this is the backstop that
    # keeps a computed one from reaching a consumer.
    return json.dumps(to_dict(report), indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def to_dict(report: ReadinessReport) -> dict[str, Any]:
    metadata = report.metadata
    extraction = metadata.extraction
    return {
        # The eight keys a consumer must find, so the payload documents itself.
        "required_fields": list(REQUIRED_FIELD_KEYS),
        "launch_name": report.launch_name,
        "overall_readiness_status": {
            "value": report.status.label,
            "reason": report.status_reason,
        },
        "executive_summary": list(report.executive_summary),
        "top_risks": [_risk(risk) for risk in report.risks],
        "evidence_citations": [
            {
                "risk_id": risk.risk_id,
                "citations": [_evidence(ref) for ref in risk.evidence],
            }
            for risk in list(report.risks) + list(report.watch_items)
        ],
        "recommended_actions": [
            {
                "action_id": action.action_id,
                "action": action.action,
                "owner": action.owner,
                "urgency": action.urgency,
                "rationale": action.rationale,
                "risk_ids": list(action.risk_ids),
            }
            for action in report.actions
        ],
        "confidence_level": {
            "value": report.confidence.level.label,
            "reducers": list(report.confidence.reducers),
            "raisers": list(report.confidence.raisers),
        },
        "human_review_required": {
            "value": "Yes" if report.escalation.required else "No",
            "triggers": list(report.escalation.triggers),
        },
        "watch_items": [_risk(risk) for risk in report.watch_items],
        "contradictions_resolved": [
            {
                "topic": item.topic,
                "resolved_position": item.resolved_position,
                "resolution_rule": item.resolution_rule,
                "superseded": list(item.superseded),
                "evidence": [_evidence(ref) for ref in item.evidence],
            }
            for item in report.contradictions
        ],
        "data_gaps": list(report.data_gaps),
        "run_metadata": {
            "as_of": metadata.as_of,
            "data_dir": metadata.data_dir,
            "policy_version": metadata.policy_version,
            "prompt_version": metadata.prompt_version,
            "extraction": {
                "mode": extraction.mode,
                "model_id": extraction.model_id,
                "themes_accepted": extraction.themes_accepted,
                "themes_rejected": extraction.themes_rejected,
                "rejection_reasons": list(extraction.rejection_reasons),
                "fell_back": extraction.fell_back,
                "fallback_reason": extraction.fallback_reason,
                "llm_calls": extraction.llm_calls,
                "cache_hits": extraction.cache_hits,
                "input_tokens": extraction.input_tokens,
                "output_tokens": extraction.output_tokens,
                "estimated_cost_usd": extraction.estimated_cost_usd,
            },
            "sources": [
                {
                    "source_file": result.source_file,
                    "status": result.status.value,
                    "record_count": result.record_count,
                    "warnings": list(result.warnings),
                }
                for result in metadata.load_results
            ],
        },
    }


def _risk(risk: Risk) -> dict[str, Any]:
    breakdown = score_breakdown(risk)
    return {
        "risk_id": risk.risk_id,
        "problem_key": risk.problem_key,
        "title": risk.title,
        "detail": risk.detail,
        "severity": risk.severity.label,
        "risk_class": risk.risk_class.label,
        "score_breakdown": {
            "severity": breakdown.severity,
            "severity_reason": breakdown.severity_reason,
            "recoverable": breakdown.recoverable,
            "recoverability_note": breakdown.recoverability_note,
            "risk_class": breakdown.risk_class,
            "magnitude_kind": breakdown.magnitude_kind,
            "magnitude_value": breakdown.magnitude_value,
            "magnitude_label": breakdown.magnitude_label,
            "corroborating_sources": list(breakdown.corroborating_sources),
            "blast_radius": breakdown.blast_radius,
            "threatened_milestone": breakdown.threatened_milestone,
            "days_to_milestone": breakdown.days_to_milestone,
            "one_line": breakdown.one_line,
        },
        "blast_radius": {
            "skus": risk.blast_radius.skus,
            "styles": list(risk.blast_radius.styles),
            "colors": list(risk.blast_radius.colors),
            "teams": list(risk.blast_radius.teams),
        },
        "corroborating_sources": list(risk.corroborating_sources),
        "contributing_findings": list(risk.contributing_findings),
        "evidence": [_evidence(ref) for ref in risk.evidence],
    }


def _evidence(ref: EvidenceRef) -> dict[str, Any]:
    return {
        "source_file": ref.source_file,
        "locator": ref.locator,
        "excerpt": ref.excerpt,
        "values": ref.values,
    }
