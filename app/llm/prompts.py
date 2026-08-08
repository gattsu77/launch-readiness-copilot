"""Versioned prompt templates.

The version string is part of the cache key, so editing a prompt invalidates
cached responses instead of silently mixing outputs from two prompt generations.
Bump ``PROMPT_VERSION`` on any change to the text below.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from app.extraction.schema import ExtractionRequest
from app.policy import LLM_MAX_INPUT_CHARS_PER_CALL

PROMPT_VERSION = "v2"

SYSTEM_PROMPT = (
    "You are a labelling function inside a deterministic data pipeline. "
    "You classify short pieces of text and return JSON. You never count, rank, "
    "score, summarise, or recommend, and you never write prose.\n\n"
    "Return a single JSON object of the form:\n"
    '{"extractions": [{"locator": str, "theme": str, "polarity": str, '
    '"span": str, "confidence": number}]}\n\n'
    "Rules that will be enforced by the calling program, which drops any item "
    "that breaks one:\n"
    "1. theme must be copied exactly from the allowed_themes list given below.\n"
    "2. polarity must be exactly one of: negative, neutral, positive.\n"
    "3. span must be a verbatim, character-for-character substring of the text "
    "of the record named by locator. Do not paraphrase, reword, fix "
    "punctuation, or expand contractions.\n"
    "4. locator must be copied exactly from a record in the input.\n"
    "5. confidence is a number from 0.0 to 1.0.\n"
    "6. Label every record exhaustively. This is multi-label classification, not "
    "single-label: read each clause of a record separately and emit one item for "
    "every allowed theme the record supports. Do not stop at the most salient "
    "theme. Records routinely carry two or three, because one sentence often "
    "pairs a complaint with a compliment, or a delay with a decision still open, "
    "or names both a blocked task and the team that blocks it.\n"
    "7. Emit at most one item per record per theme, and emit nothing at all for a "
    "record that supports no allowed theme.\n\n"
    "Return only the JSON object. No markdown fences, no commentary."
)


@dataclass(frozen=True)
class BuiltPrompt:
    system: str
    user: str
    records_sent: int
    truncated: bool


def build_prompt(request: ExtractionRequest) -> BuiltPrompt:
    """Render one request, dropping trailing records if the input cap is hit.

    Truncation is explicit and counted rather than silent: the caller reports how
    many records were sent, and any record not sent simply produces no extraction
    rather than a fabricated one.
    """
    header = (
        f"Source file: {request.source_file}\n"
        f"Guidance: {request.guidance}\n"
        f"allowed_themes: {json.dumps(list(request.allowed_themes))}\n\n"
        "Records:\n"
    )

    lines: list[str] = []
    budget = LLM_MAX_INPUT_CHARS_PER_CALL - len(header)
    truncated = False
    for record in request.records:
        line = json.dumps({"locator": record.locator, "text": record.text}, ensure_ascii=False)
        if len(line) + 1 > budget:
            truncated = True
            break
        lines.append(line)
        budget -= len(line) + 1

    return BuiltPrompt(
        system=SYSTEM_PROMPT,
        user=header + "\n".join(lines),
        records_sent=len(lines),
        truncated=truncated,
    )
