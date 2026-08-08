"""Feedback and returns: theme frequency plus cross-validation between an
extracted signal and an independent structured one.

The reviews in ``customer_feedback.md`` have no theme column, so the themes here
come from the extraction layer. The returns in ``returns_data.csv`` carry a
human-written ``return_reason_category`` as well as free text, which makes this
module do two jobs: measure how often a problem shows up, and measure how well
the extractor agrees with a human on the same records. The second number is the
accuracy check on the extraction layer itself.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.analysis.context import AnalysisContext, pct
from app.extraction.schema import (
    NEGATIVE_CUSTOMER_THEMES,
    THEME_LABELS,
    THEME_TO_RETURN_CATEGORY,
)
from app.models import BlastRadius, EvidenceRef, Finding, Magnitude, RiskClass
from app.policy import (
    COMPARABLE_PRODUCT_PROXY,
    COMPARABLE_PRODUCT_PROXY_BASIS,
    THEME_MATERIAL_SHARE,
    THEME_SEVERITY_CORROBORATED,
    THEME_SEVERITY_SINGLE_SOURCE,
)

_EVIDENCE_PER_SOURCE = 3


@dataclass(frozen=True)
class ThemeAgreement:
    """How often an extracted theme matched the human-written return category."""

    compared: int
    agreed: int

    @property
    def rate(self) -> float:
        return self.agreed / self.compared if self.compared else 0.0


def analyze_feedback(context: AnalysisContext) -> tuple[Finding, ...]:
    reviews = context.sources.reviews
    returns = context.sources.returns
    if not reviews and not returns:
        return ()

    review_total = len(reviews)
    return_total = len(returns)

    findings: list[Finding] = []
    for theme in NEGATIVE_CUSTOMER_THEMES:
        review_hits = sorted(
            {item.locator for item in context.themes_for("feedback", theme)}
        )
        return_hits = sorted({item.locator for item in context.themes_for("returns", theme)})
        review_share = len(review_hits) / review_total if review_total else 0.0
        return_share = len(return_hits) / return_total if return_total else 0.0

        material_in = [
            name
            for name, share in (
                (context.sources.source_filenames["feedback"], review_share),
                (context.sources.source_filenames["returns"], return_share),
            )
            if share >= THEME_MATERIAL_SHARE
        ]
        if not material_in:
            continue

        findings.append(
            _theme_finding(
                context=context,
                theme=theme,
                review_hits=review_hits,
                return_hits=return_hits,
                review_share=review_share,
                return_share=return_share,
                review_total=review_total,
                return_total=return_total,
                material_in=material_in,
            )
        )
    return tuple(findings)


def theme_agreement(context: AnalysisContext) -> ThemeAgreement:
    """Agreement between extracted return themes and ``return_reason_category``.

    Counted once per return, not once per extracted theme. Multi-label extraction
    makes a return with two mapped themes contribute twice under a per-theme
    count, which reported agreement on "18 of 19 returns" over a file holding 18 -
    a denominator no reader can reconcile, printed in every action rationale.

    A return agrees if any of its mapped themes matches the human-written
    category, because the extractor naming the stated reason among two themes is
    agreement, not a coin flip. Returns whose themes carry no category mapping are
    not compared at all, so an unlabelled record neither helps nor hurts the rate.
    """
    by_id = {record.return_id: record for record in context.sources.returns}
    expected_by_return: dict[str, set[str]] = {}
    for extraction in context.themes_for("returns"):
        expected = THEME_TO_RETURN_CATEGORY.get(extraction.theme)
        if expected is None or extraction.locator not in by_id:
            continue
        expected_by_return.setdefault(extraction.locator, set()).add(expected.lower())

    agreed = 0
    for return_id, expected in expected_by_return.items():
        if by_id[return_id].return_reason_category.strip().lower() in expected:
            agreed += 1
    return ThemeAgreement(compared=len(expected_by_return), agreed=agreed)


def _theme_finding(
    *,
    context: AnalysisContext,
    theme: str,
    review_hits: list[str],
    return_hits: list[str],
    review_share: float,
    return_share: float,
    review_total: int,
    return_total: int,
    material_in: list[str],
) -> Finding:
    label = THEME_LABELS.get(theme, theme)
    corroborated = len(material_in) > 1
    severity = THEME_SEVERITY_CORROBORATED if corroborated else THEME_SEVERITY_SINGLE_SOURCE

    proxy_styles = _proxy_styles(context, return_hits)
    agreement = theme_agreement(context)

    detail = (
        f"The {label} theme appears in {len(review_hits)} of {review_total} reviews "
        f"({pct(review_share)}) and {len(return_hits)} of {return_total} returns "
        f"({pct(return_share)}), against a materiality line of {pct(THEME_MATERIAL_SHARE)}. "
    )
    if corroborated:
        detail += (
            "It clears that line in both files independently, and the reviews carry no theme "
            "column at all, so the two counts are not measuring the same annotation twice. "
        )
    else:
        detail += f"It clears that line in {material_in[0]} only. "

    detail += (
        f"Both files describe the already-live Soft Lounge line, not the four Spring Drop "
        f"styles, so this is a comparable-product read: {COMPARABLE_PRODUCT_PROXY_BASIS}."
    )
    if proxy_styles:
        detail += f" The closest Spring Drop styles by that mapping are {', '.join(proxy_styles)}."

    evidence: list[EvidenceRef] = []
    review_by_locator = {review.locator: review for review in context.sources.reviews}
    for extraction in sorted(
        context.themes_for("feedback", theme), key=lambda item: item.locator
    )[:_EVIDENCE_PER_SOURCE]:
        review = review_by_locator.get(extraction.locator)
        evidence.append(
            EvidenceRef(
                source_file=context.sources.source_filenames["feedback"],
                locator=extraction.locator,
                excerpt=extraction.span,
                values={
                    "theme": theme,
                    "polarity": extraction.polarity,
                    "product_name": review.product_name if review else None,
                    "size": review.size if review else None,
                    "rating": review.rating if review else None,
                },
            )
        )

    returns_by_id = {record.return_id: record for record in context.sources.returns}
    for extraction in sorted(context.themes_for("returns", theme), key=lambda item: item.locator)[
        :_EVIDENCE_PER_SOURCE
    ]:
        record = returns_by_id.get(extraction.locator)
        if record is None:
            continue
        evidence.append(
            EvidenceRef(
                source_file=context.sources.source_filenames["returns"],
                locator=record.locator,
                excerpt=(
                    f"{record.return_reason_detail!r} categorised {record.return_reason_category!r} "
                    f"on {record.sku}"
                ),
                values={
                    "return_id": record.return_id,
                    "theme": theme,
                    "return_reason_category": record.return_reason_category,
                    "extracted_span": extraction.span,
                },
            )
        )

    severity_reason = (
        f"{pct(max(review_share, return_share))} of records in "
        f"{'both independent sources' if corroborated else material_in[0]} carry this theme, "
        f"above the {pct(THEME_MATERIAL_SHARE)} materiality line"
    )
    if corroborated and agreement.compared:
        severity_reason += (
            f"; extracted themes agree with the human-written return category on "
            f"{agreement.agreed} of {agreement.compared} returns"
        )

    return Finding(
        finding_id=f"THEME-{theme}",
        problem_key=f"theme:{theme}",
        title=f"{label.capitalize()} is the dominant complaint on the comparable Soft Lounge line",
        detail=detail,
        domain="feedback",
        risk_class=RiskClass.QUALITY,
        proposed_severity=severity,
        severity_reason=severity_reason,
        magnitude=Magnitude(
            kind="share_of_reviews",
            value=max(review_share, return_share),
            label=(
                f"{pct(review_share)} of reviews and {pct(return_share)} of returns "
                f"({len(review_hits)}/{review_total} and {len(return_hits)}/{return_total})"
            ),
        ),
        blast_radius=BlastRadius(styles=tuple(proxy_styles), teams=("CX", "Merchandising")),
        evidence=tuple(evidence),
        recoverable=False,
        recoverability_note=(
            "Not recoverable before launch: the garment construction is already made. The "
            "controllable part is sizing guidance, PDP copy, and CX readiness."
        ),
        threatened_milestone="launch_date",
        days_to_milestone=context.days_until(context.launch.launch_date),
        action=(
            f"Confirm with Merchandising whether the Spring Drop styles use the same "
            f"construction as the live line, then publish sizing guidance and brief CX on "
            f"{label} before launch so the return rate is managed rather than discovered."
        ),
        action_owner="Merchandising",
        confidence_notes=("comparable_product_proxy",),
    )


def _proxy_styles(context: AnalysisContext, return_locators: list[str]) -> list[str]:
    """Map the live styles that generated the signal onto Spring Drop styles.

    The mapping itself is declared in ``app/policy.py`` and is an assumption, not
    a measurement, which is why it is stated in every finding that uses it.
    """
    returns_by_id = {record.return_id: record for record in context.sources.returns}
    catalog_ids = {product.product_id for product in context.sources.products}
    styles: list[str] = []
    for locator in return_locators:
        record = returns_by_id.get(locator)
        if record is None:
            continue
        for candidate in COMPARABLE_PRODUCT_PROXY.get(record.product_id, ()):
            if candidate in catalog_ids and candidate not in styles:
                styles.append(candidate)
    return sorted(styles)
