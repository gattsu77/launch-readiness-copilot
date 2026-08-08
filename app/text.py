"""Small text helpers shared by analysis, scoring, and rendering.

Exists so grammar is handled once. A report a merchandising director reads cold
should not say "1 styles" or "3 risk(s)", and every count in it is computed, so
the pluralisation has to be computed too.
"""

from __future__ import annotations


def plural(count: int, singular: str, plural_form: str | None = None) -> str:
    """Return the noun alone, correctly inflected for ``count``."""
    if count == 1:
        return singular
    return plural_form if plural_form is not None else f"{singular}s"


def counted(count: int, singular: str, plural_form: str | None = None) -> str:
    """Return ``count`` and its noun, e.g. ``1 style`` or ``3 styles``."""
    return f"{count} {plural(count, singular, plural_form)}"


def joined(items: object) -> str:
    values = [str(item) for item in items]  # type: ignore[union-attr]
    if not values:
        return ""
    if len(values) == 1:
        return values[0]
    if len(values) == 2:
        return f"{values[0]} and {values[1]}"
    return ", ".join(values[:-1]) + f", and {values[-1]}"
