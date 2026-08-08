"""What every analysis module receives, and the date arithmetic they share.

The context carries structured records and *validated* theme extractions only.
No analysis module can reach an LLM client, because there is none in here to
reach - which is the enforcement mechanism behind the deterministic-core rule.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from app.loaders.sources import LoadedSources, Product
from app.models import LaunchContext, ThemeExtraction


@dataclass(frozen=True)
class AnalysisContext:
    as_of: date
    launch: LaunchContext
    sources: LoadedSources
    themes: dict[str, tuple[ThemeExtraction, ...]]

    def themes_for(self, source_name: str, theme: str | None = None) -> tuple[ThemeExtraction, ...]:
        extractions = self.themes.get(source_name, ())
        if theme is None:
            return extractions
        return tuple(item for item in extractions if item.theme == theme)

    def product(self, product_id: str) -> Product | None:
        for candidate in self.sources.products:
            if candidate.product_id == product_id:
                return candidate
        return None

    def price_of(self, product_id: str) -> float | None:
        """Unit price, or ``None`` when the catalog could not supply one.

        ``None`` rather than ``0.0``: a missing price has to make the dollar
        figure disappear, because a $0 exposure reads as no exposure at all.
        """
        product = self.product(product_id)
        return product.price_usd if product and product.price_usd is not None else None

    def milestones(self) -> tuple[tuple[str, date], ...]:
        """Named campaign dates that a risk can threaten, earliest first."""
        raw = (
            ("influencer_seeding_date", self.launch.influencer_seeding_date),
            ("paid_media_start_date", self.launch.paid_media_start_date),
            ("email_send_date", self.launch.email_send_date),
            ("launch_date", self.launch.launch_date),
        )
        parsed = [(name, parse_date(value)) for name, value in raw]
        return tuple(
            sorted(
                ((name, value) for name, value in parsed if value is not None),
                key=lambda item: (item[1], item[0]),
            )
        )

    def days_until(self, target: str | date | None) -> int | None:
        parsed = parse_date(target) if isinstance(target, str) or target is None else target
        if parsed is None:
            return None
        return (parsed - self.as_of).days

    def next_milestone_after(self, when: date | None) -> tuple[str, date] | None:
        """The first named campaign date on or after ``when``.

        Used so campaign timing risk emerges from the date graph rather than from
        a hardcoded statement that a hero video gates paid media.
        """
        if when is None:
            return None
        for name, value in self.milestones():
            if value >= when:
                return name, value
        return None


def parse_date(raw: str | None) -> date | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(raw.strip())
    except ValueError:
        return None


def money(amount: float) -> str:
    return f"${amount:,.0f}"


def pct(ratio: float) -> str:
    return f"{ratio:.0%}"
