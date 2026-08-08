"""The gate every extraction candidate must pass before it can reach analysis.

Five checks, all enforced in Python against the request that produced the
candidate. A candidate failing any of them is dropped and counted with a reason;
the count drives the per-source fallback in ``app/extraction/runner.py``.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.extraction.schema import POLARITIES, THEME_VOCABULARY, ExtractionRequest
from app.models import ThemeExtraction


@dataclass(frozen=True)
class ValidationOutcome:
    accepted: tuple[ThemeExtraction, ...]
    rejections: tuple[str, ...]

    @property
    def rejection_share(self) -> float:
        total = len(self.accepted) + len(self.rejections)
        return len(self.rejections) / total if total else 0.0


def validate_candidates(
    candidates: tuple[dict[str, object], ...], request: ExtractionRequest
) -> ValidationOutcome:
    accepted: list[ThemeExtraction] = []
    rejections: list[str] = []
    seen: set[tuple[str, str]] = set()

    for index, candidate in enumerate(candidates):
        error = _reject_reason(candidate, request)
        if error is not None:
            rejections.append(f"{request.source_file} candidate {index}: {error}")
            continue

        locator = str(candidate["locator"])
        theme = str(candidate["theme"])
        key = (locator, theme)
        if key in seen:
            # One record labelled with one theme twice is one signal, not two.
            # Deduplicated here so downstream counts cannot be inflated by a
            # verbose model response.
            rejections.append(
                f"{request.source_file} candidate {index}: duplicate {theme} for {locator}"
            )
            continue
        seen.add(key)

        accepted.append(
            ThemeExtraction(
                source_file=request.source_file,
                locator=locator,
                theme=theme,
                polarity=str(candidate["polarity"]),
                span=str(candidate["span"]),
                confidence=float(candidate["confidence"]),  # type: ignore[arg-type]
            )
        )

    accepted.sort(key=lambda item: (item.locator, item.theme))
    return ValidationOutcome(accepted=tuple(accepted), rejections=tuple(rejections))


def _reject_reason(candidate: object, request: ExtractionRequest) -> str | None:
    if not isinstance(candidate, dict):
        return "not a JSON object"

    for field in ("locator", "theme", "polarity", "span", "confidence"):
        if field not in candidate:
            return f"missing required field {field!r}"

    locator = candidate["locator"]
    if not isinstance(locator, str) or locator not in request.locators:
        # A locator naming a record that was never sent is a fabricated citation.
        return f"locator {locator!r} was not part of this request"

    theme = candidate["theme"]
    if not isinstance(theme, str) or theme not in THEME_VOCABULARY:
        return f"theme {theme!r} is outside the closed vocabulary"
    if theme not in request.allowed_themes:
        return f"theme {theme!r} is not permitted for source {request.source_name}"

    polarity = candidate["polarity"]
    if not isinstance(polarity, str) or polarity not in POLARITIES:
        return f"polarity {polarity!r} is not one of {', '.join(POLARITIES)}"

    span = candidate["span"]
    if not isinstance(span, str) or not span.strip():
        return "span is empty"
    source_text = request.text_for(str(locator))
    if source_text is None or span not in source_text:
        # The single most important check: a span that is not a literal substring
        # of the text we sent is a hallucinated quotation, and it would have been
        # printed in the report as evidence.
        return f"span is not a literal substring of {locator}"

    confidence = candidate["confidence"]
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
        return "confidence is not a number"
    if not 0.0 <= float(confidence) <= 1.0:
        return f"confidence {confidence} is outside 0.0-1.0"

    return None
