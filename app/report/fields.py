"""The eight fields the brief requires, named once for both renderers.

The markdown headings and the JSON keys are the same eight things spelled two
ways. Keeping the pairing here means a renderer cannot quietly drop a field or
let the two spellings drift apart.
"""

from __future__ import annotations

REQUIRED_FIELDS: tuple[tuple[str, str], ...] = (
    ("Launch Name", "launch_name"),
    ("Overall Readiness Status", "overall_readiness_status"),
    ("Executive Summary", "executive_summary"),
    ("Top Risks", "top_risks"),
    ("Evidence / Citations", "evidence_citations"),
    ("Recommended Actions", "recommended_actions"),
    ("Confidence Level", "confidence_level"),
    ("Human Review Required (Yes/No)", "human_review_required"),
)

HEADINGS: tuple[str, ...] = tuple(heading for heading, _ in REQUIRED_FIELDS)
KEYS: tuple[str, ...] = tuple(key for _, key in REQUIRED_FIELDS)
