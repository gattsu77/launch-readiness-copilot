"""Shared loader plumbing: bounded reads, encoding handling, and typed coercion."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

# Inputs are operator-supplied files, not trusted content. Reads are bounded so a
# malformed or hostile file cannot exhaust memory before parsing rejects it.
MAX_FILE_BYTES = 8 * 1024 * 1024

ENCODING = "utf-8"


class LoaderError(Exception):
    """A source file could not be read or parsed at all.

    Carries a message safe to show the operator; callers turn it into a
    ``LoadResult`` with ``LoadStatus.FAILED`` rather than propagating.
    """


@dataclass(frozen=True)
class CoercionOutcome:
    """Result of coercing one field, keeping the failure instead of raising."""

    value: object | None
    warning: str | None


def read_text(path: Path) -> str:
    """Read a text file with an explicit encoding and a bounded size.

    Undecodable bytes are replaced rather than fatal, so one bad byte degrades a
    single record instead of failing the whole source.
    """
    # SECURITY-REVIEW: filesystem read of an operator-supplied path. The caller
    # (app/orchestrator.py) resolves --data-dir and rejects paths that escape it.
    if not path.exists():
        raise LoaderError(f"{path.name} not found")
    size = path.stat().st_size
    if size == 0:
        raise LoaderError(f"{path.name} is empty")
    if size > MAX_FILE_BYTES:
        raise LoaderError(f"{path.name} exceeds the {MAX_FILE_BYTES} byte read limit")
    try:
        return path.read_text(encoding=ENCODING, errors="replace")
    except OSError as exc:
        raise LoaderError(f"{path.name} could not be read: {exc.strerror}") from exc


def coerce_int(
    raw: str, field: str, locator: str, *, minimum: int | None = None
) -> CoercionOutcome:
    text = (raw or "").strip()
    if text == "":
        return CoercionOutcome(None, f"{locator}: {field} is empty")
    try:
        value = int(text)
    except ValueError:
        return CoercionOutcome(None, f"{locator}: {field} is not an integer ({text!r})")
    # A parseable number can still be an impossible one. Unchecked, a negative
    # unit count flows straight into a coverage ratio and produces a launch verdict
    # from data the warehouse could not have produced.
    if minimum is not None and value < minimum:
        return CoercionOutcome(None, f"{locator}: {field} is below {minimum} ({value})")
    return CoercionOutcome(value, None)


def coerce_float(
    raw: object, field: str, locator: str, *, minimum: float | None = None
) -> CoercionOutcome:
    if raw is None or (isinstance(raw, str) and raw.strip() == ""):
        return CoercionOutcome(None, f"{locator}: {field} is empty")
    try:
        value = float(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return CoercionOutcome(None, f"{locator}: {field} is not a number ({raw!r})")
    # NaN and infinity parse cleanly, survive arithmetic, and then serialise as
    # tokens no JSON parser accepts.
    if not math.isfinite(value):
        return CoercionOutcome(None, f"{locator}: {field} is not finite ({raw!r})")
    if minimum is not None and value < minimum:
        return CoercionOutcome(None, f"{locator}: {field} is below {minimum} ({value})")
    return CoercionOutcome(value, None)


def coerce_str(raw: object, field: str, locator: str) -> CoercionOutcome:
    if raw is None:
        return CoercionOutcome(None, f"{locator}: {field} is null")
    text = str(raw).strip()
    if text == "":
        return CoercionOutcome(None, f"{locator}: {field} is empty")
    return CoercionOutcome(text, None)
