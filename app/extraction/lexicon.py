"""Deterministic pattern-based extractor: the default, credential-free client.

Structurally satisfies the ``LLMClient`` protocol in ``app/llm/client.py``
without importing it, so the offline path has no dependency on the Bedrock path.
Emits the same :class:`~app.models.ThemeExtraction` shape over the same closed
vocabulary and goes through the same validator, which is what makes the two
modes swappable rather than merely similar.

Honest limitation, stated here and in the README: these patterns were written by
reading this corpus. They cover the phrasings present in ``data/`` - including
the ones that never use the obvious keyword, such as Review #4502's "elastic at
the top rolls" and RTN-8809's bare "Rolls down when sitting" - but a new
phrasing of an already-known problem will be missed, and that is exactly the gap
``--llm bedrock`` closes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.extraction.schema import ClientResult, ExtractionRequest


@dataclass(frozen=True)
class Pattern:
    theme: str
    polarity: str
    confidence: float
    regex: re.Pattern[str]


def _pattern(theme: str, polarity: str, confidence: float, expression: str) -> Pattern:
    return Pattern(theme, polarity, confidence, re.compile(expression, re.IGNORECASE))


# Ordered so the most specific phrasing wins the span for a given theme; all
# patterns for all themes are still evaluated, because one record can legitimately
# carry two themes (Review #4471 is both a waistband complaint and a sizing signal).
CUSTOMER_PATTERNS: tuple[Pattern, ...] = (
    # A waist term near a roll/dig/slip verb. The 60-character window keeps the
    # two sides in the same clause so "sizing ran small in the waist" does not match.
    _pattern(
        "fit_waistband_rolling",
        "negative",
        0.95,
        r"(?:waistband|waist|elastic(?:\s+band)?)[^.!?]{0,60}?"
        r"(?:rolls?\b|rolling|rolled|digs?\s+in|dig\s+in|"
        r"does\s+not\s+stay|doesn't\s+stay|not\s+stay\s+in\s+place)",
    ),
    _pattern(
        "fit_waistband_rolling",
        "negative",
        0.95,
        r"(?:rolls?\b|rolling)[^.!?]{0,40}?(?:waistband|waist|elastic)",
    ),
    # Bare roll language with no waist term at all, as in RTN-8809 "Rolls down
    # when sitting". Lower confidence because it relies on the observation that
    # in this corpus nothing rolls except a waistband; a garment that rolls at
    # the hem would be mislabelled.
    _pattern("fit_waistband_rolling", "negative", 0.6, r"rolls?\s+down|rolls\s+constantly"),
    _pattern(
        "fit_runs_small",
        "negative",
        0.9,
        r"(?:runs?|ran|running|sizing\s+ran)\s+(?:a\s+little\s+)?small",
    ),
    _pattern("fit_runs_small", "negative", 0.75, r"siz(?:e|ed|ing)\s+up|too\s+snug"),
    _pattern(
        "fit_sizing_chart_mismatch",
        "negative",
        0.9,
        r"siz(?:e|ing)\s+chart[^.!?]{0,40}?(?:didn't\s+match|did\s+not\s+match)"
        r"|(?:vs|versus|based\s+on)\s+(?:the\s+)?siz(?:e|ing)\s+chart",
    ),
    _pattern("fit_true_to_size", "positive", 0.9, r"true\s+to\s+size"),
    _pattern("quality_pilling", "negative", 0.95, r"pill(?:ed|ing|s)?\b"),
    _pattern("quality_seam_failure", "negative", 0.9, r"seam[^.!?]{0,30}?unravel(?:ed|led|s)?"),
    _pattern(
        "quality_fabric_positive",
        "positive",
        0.8,
        r"(?:love\s+the\s+fabric|fabric\s+feels\s+(?:amazing|premium)"
        r"|fabric\s+quality\s+is\s+nice|comfortable\s+fabric|good\s+quality)",
    ),
    _pattern("wrong_item_shipped", "negative", 0.9, r"(?:received\s+)?wrong\s+(?:size|item)"),
    _pattern("changed_mind", "neutral", 0.9, r"no\s+longer\s+(?:wanted|needed)"),
)

OPERATIONAL_PATTERNS: tuple[Pattern, ...] = (
    _pattern(
        "coverage_claim",
        "positive",
        0.9,
        r"coverage\s+\"?looks\s+fine[^\".;]*\"?",
    ),
    # Graded above the positive reading so that when a bullet contains both, the
    # statement that coverage is a problem is never overwritten by one saying it is fine.
    _pattern(
        "coverage_claim",
        "negative",
        0.95,
        r"coverage[^.;]{0,140}?\"tight,\s*not\s+fine\"|does\s+not\s+believe\s+coverage\s+is\s+fine",
    ),
    _pattern(
        "supply_delay",
        "negative",
        0.95,
        r"(?:was\s+)?delayed\s+by\s+the\s+supplier[^.;]{0,40}",
    ),
    # Absence as signal. None of these say the word risk, and a keyword count of
    # positive terms would read them as neutral status updates.
    _pattern(
        "absent_update",
        "negative",
        0.9,
        r"No\s+update\s+yet|No\s+revised\s+commit\s+date[^.;]{0,40}"
        r"|has\s+not\s+yet\s+responded|does\s+not\s+have\s+a\s+new\s+ETA"
        r"|not\s+yet\s+(?:scheduled|pulled)|have\s+not\s+been\s+pulled[^.;]{0,40}"
        r"|waiting\s+on\s+Merch\s+to\s+confirm",
    ),
    _pattern(
        "unquantified_operational_impact",
        "negative",
        0.95,
        r"could\s+be\s+reduced\s+by\s+up\s+to\s+\d+%[^.;]{0,30}[;,]?\s*still\s+confirming[^.]{0,40}",
    ),
    # Domain idiom: an ETA restated across updates is not progress. The tell is
    # the acknowledgement that the same date was given before, not the date itself.
    _pattern(
        "hedged_or_slipped_eta",
        "negative",
        0.95,
        r"targeting\s+\"[^\"]+\"\s+but\s+has\s+said\s+that\s+for\s+the\s+past[^.;]{0,30}"
        r"|expected\s+to\s+clear\s+\"[^\"]+\"",
    ),
    _pattern(
        "leadership_decision_pending",
        "negative",
        0.95,
        r"needing\s+leadership\s+sign-off[^.;]{0,40}|Question\s+raised\s+for\s+leadership",
    ),
    _pattern(
        "unresolved_decision",
        "negative",
        0.9,
        r"No\s+decision\s+made\s+in\s+this\s+meeting"
        r"|buy\s+decision\s+still\s+not\s+finalized"
        r"|buy\s+hasn't\s+been\s+finalized"
        r"|asking\s+whether\s+to\s+proceed[^.;]{0,60}"
        r"|team\s+is\s+deciding\s+whether[^.;]{0,50}",
    ),
    # Inferred conflict: two teams acting on incompatible assumptions where
    # neither writes the word disagree.
    _pattern(
        "cross_team_conflict",
        "negative",
        0.9,
        r"has\s+not\s+been\s+confirmed\s+with\s+[^.;]{0,80}?who\s+have\s+already[^.;]{0,60}",
    ),
    _pattern(
        "legal_hold",
        "negative",
        0.95,
        r"Legal\s+put\s+a\s+hold\s+on[^.;]{0,50}"
        r"|Legal\s+review\s+of[^.;]{0,60}?still\s+pending[^.;]{0,30}"
        r"|[Ww]aiting\s+on\s+final\s+legal\s+approval[^.;]{0,40}"
        r"|pending\s+legal\s+sign-off[^.;]{0,20}",
    ),
    _pattern(
        "task_dependency",
        "negative",
        0.95,
        r"[Dd]epends\s+on\s+[^.;]{0,60}|depend(?:s|ent)\s+on\s+the\s+hero\s+video",
    ),
    _pattern(
        "content_incomplete",
        "negative",
        0.9,
        r"still\s+a\s+draft\s+PDP"
        r"|still\s+in\s+draft\s+PDP\s+status"
        r"|[Cc]are\s+instructions\s+for[^.;]{0,60}?(?:are\s+)?still\s+not\s+finalized"
        r"|\d+\s+of\s+\d+\s+styles\s+missing\s+care\s+instructions"
        r"|photography\s+not\s+yet\s+scheduled",
    ),
)

ALL_PATTERNS: tuple[Pattern, ...] = CUSTOMER_PATTERNS + OPERATIONAL_PATTERNS


class LexiconExtractor:
    """Rule-based extraction with no network, no credentials, and no cost."""

    name = "lexicon"

    def __init__(self, patterns: tuple[Pattern, ...] = ALL_PATTERNS) -> None:
        self._patterns = patterns

    def extract(self, request: ExtractionRequest) -> ClientResult:
        candidates: list[dict[str, object]] = []
        for record in request.records:
            # Highest-confidence match per theme. Polarity travels with the winning
            # pattern rather than being looked up afterwards, because two patterns
            # for one theme can carry opposite polarity - a coverage claim reading
            # "looks fine" against one reading "tight, not fine".
            best: dict[str, tuple[float, str, str]] = {}
            for pattern in self._patterns:
                if pattern.theme not in request.allowed_themes:
                    continue
                match = pattern.regex.search(record.text)
                if match is None:
                    continue
                span = match.group(0).strip()
                if not span or span not in record.text:
                    continue
                existing = best.get(pattern.theme)
                if existing is None or pattern.confidence > existing[0]:
                    best[pattern.theme] = (pattern.confidence, span, pattern.polarity)

            for theme in sorted(best):
                confidence, span, polarity = best[theme]
                candidates.append(
                    {
                        "locator": record.locator,
                        "theme": theme,
                        "polarity": polarity,
                        "span": span,
                        "confidence": confidence,
                    }
                )

        return ClientResult(candidates=tuple(candidates))
