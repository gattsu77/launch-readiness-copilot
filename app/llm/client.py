"""The swappable extractor boundary.

Anything satisfying :class:`LLMClient` can be handed to
``app.extraction.runner.run_extraction``. Two implementations ship:
``LexiconExtractor`` (default, offline, zero cost) and ``BedrockExtractor``
(opt-in). Nothing under ``app/analysis/`` or ``app/scoring.py`` imports this
package, which is what keeps the deterministic core deterministic.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.extraction.schema import ClientResult, ExtractionRequest


@runtime_checkable
class LLMClient(Protocol):
    """Turns one batch of free text into unvalidated theme candidates.

    Implementations must not raise for an expected failure: a missing library, an
    expired token, a throttle, or a timeout comes back as
    ``ClientResult(error=...)`` so the runner can fall back for that source alone.
    """

    name: str

    def extract(self, request: ExtractionRequest) -> ClientResult: ...
