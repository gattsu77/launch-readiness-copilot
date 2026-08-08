"""Catalog and PDP completeness.

Two shapes of gap, deliberately separated. A style whose own page cannot be
published is one problem per style. A field missing across several styles is one
problem spanning them, because it has one owner and one fix - which is why
``care_instructions`` being null on SL-102, SL-103, and SL-104 is a single risk
rather than three.
"""

from __future__ import annotations

from app.analysis.context import AnalysisContext
from app.loaders.sources import Product
from app.models import BlastRadius, EvidenceRef, Finding, Magnitude, RiskClass, Severity
from app.policy import PDP_BLOCKING_STATUSES, PDP_DRAFT_SEVERITY, PDP_FIELD_SEVERITY
from app.text import counted, joined

# Fields whose absence blocks the style's own page, checked per style. Split out
# from the cross-style fields below so each ends up in the risk it belongs to.
_PER_STYLE_FIELDS = ("description", "image_urls")

# Fields checked across the whole catalog, because one team clears them all at once.
_CROSS_STYLE_FIELDS = ("care_instructions",)


def analyze_catalog(context: AnalysisContext) -> tuple[Finding, ...]:
    products = context.sources.products
    if not products:
        return ()

    findings: list[Finding] = []
    for product in sorted(products, key=lambda item: item.product_id):
        finding = _per_style_finding(context, product)
        if finding is not None:
            findings.append(finding)

    findings.extend(_cross_style_findings(context))
    return tuple(findings)


def _per_style_finding(context: AnalysisContext, product: Product) -> Finding | None:
    catalog_file = context.sources.source_filenames["catalog"]
    gaps: list[str] = []
    evidence: list[EvidenceRef] = []
    severity = Severity.LOW

    status = (product.pdp_status or "").lower()
    if status in PDP_BLOCKING_STATUSES:
        gaps.append(f"pdp_status is {product.pdp_status}")
        severity = _harder(severity, PDP_DRAFT_SEVERITY)
        evidence.append(
            EvidenceRef(
                source_file=catalog_file,
                locator=product.field_locator("pdp_status"),
                excerpt=f"pdp_status is {product.pdp_status!r} for {product.product_id}",
                values={"product_id": product.product_id, "pdp_status": product.pdp_status},
            )
        )

    for field_name in _PER_STYLE_FIELDS:
        if getattr(product, field_name):
            continue
        rendered = product.absence_of(field_name)
        gaps.append(f"{field_name} is {rendered}")
        severity = _harder(severity, PDP_FIELD_SEVERITY.get(field_name, Severity.MEDIUM))
        evidence.append(
            EvidenceRef(
                source_file=catalog_file,
                locator=product.field_locator(field_name),
                excerpt=f"{field_name} is {rendered} for {product.product_id}",
                values={"product_id": product.product_id, "field": field_name},
            )
        )

    if not gaps:
        return None

    milestone = context.milestones()
    threatened = milestone[-1][0] if milestone else None

    return Finding(
        finding_id=f"PDP-{product.product_id}",
        problem_key=f"style-day-one-readiness:{product.product_id}",
        title=f"{product.name} ({product.product_id}) has no publishable product page",
        detail=(
            f"{product.product_id} cannot go live as it stands: {joined(gaps)}. A shopper "
            f"reaching this style on launch day would find no page, and the campaign already "
            f"references the collection it belongs to."
        ),
        domain="catalog",
        risk_class=RiskClass.CONTENT,
        proposed_severity=severity,
        severity_reason=(
            f"{counted(len(gaps), 'publish-blocking field gap')} on a single style, including "
            f"{gaps[0]}"
        ),
        magnitude=Magnitude(
            kind="styles_blocked",
            value=1.0,
            label=f"1 style unpublishable ({counted(len(gaps), 'field gap')})",
        ),
        blast_radius=BlastRadius(
            styles=(product.product_id,),
            colors=product.colors,
            teams=("Merchandising", "Creative"),
        ),
        evidence=tuple(evidence),
        recoverable=True,
        recoverability_note=(
            "Recoverable if copy and photography are commissioned now; the dependency is "
            "internal capacity, not an external commitment."
        ),
        threatened_milestone=threatened,
        days_to_milestone=context.days_until(milestone[-1][1]) if milestone else None,
        action=(
            f"Decide whether {product.product_id} ships day-one. If it does, commission "
            f"description copy and photography this week and publish the PDP."
        ),
        action_owner="Merchandising",
    )


def _cross_style_findings(context: AnalysisContext) -> list[Finding]:
    catalog_file = context.sources.source_filenames["catalog"]
    findings: list[Finding] = []

    for field_name in _CROSS_STYLE_FIELDS:
        affected = [
            product
            for product in sorted(context.sources.products, key=lambda item: item.product_id)
            if not getattr(product, field_name)
        ]
        if not affected:
            continue
        ids = tuple(product.product_id for product in affected)
        evidence = tuple(
            EvidenceRef(
                source_file=catalog_file,
                locator=product.field_locator(field_name),
                excerpt=(
                    f"{field_name} is {product.absence_of(field_name)} for "
                    f"{product.product_id} ({product.name})"
                ),
                values={
                    "product_id": product.product_id,
                    "field": field_name,
                    "absence": product.absence_of(field_name),
                },
            )
            for product in affected
        )
        findings.append(
            Finding(
                finding_id=f"PDP-FIELD-{field_name}",
                problem_key=f"pdp-field:{field_name}",
                title=(
                    f"{field_name} is missing on {len(ids)} of "
                    f"{len(context.sources.products)} styles"
                ),
                detail=(
                    f"{field_name} is null for {joined(ids)}. The page can render without it, "
                    f"but the field carries garment-care and compliance language, so publishing "
                    f"without it is a legal exposure rather than a cosmetic gap."
                ),
                domain="catalog",
                risk_class=RiskClass.CONTENT,
                proposed_severity=PDP_FIELD_SEVERITY.get(field_name, Severity.MEDIUM),
                severity_reason=(
                    f"{field_name} absent on {len(ids)} styles; the page renders but the "
                    f"compliance copy is missing"
                ),
                magnitude=Magnitude(
                    kind="styles_blocked",
                    value=float(len(ids)),
                    label=f"{counted(len(ids), 'style')} missing {field_name}",
                ),
                blast_radius=BlastRadius(styles=ids, teams=("Merchandising", "Legal")),
                evidence=evidence,
                recoverable=True,
                recoverability_note=(
                    "Recoverable in a day once legal sign-off lands; the copy itself is written."
                ),
                threatened_milestone="launch_date",
                days_to_milestone=context.days_until(context.launch.launch_date),
                action=(
                    f"Get legal sign-off on the care label language and publish {field_name} for "
                    f"{', '.join(ids)} before the PDP QA task closes."
                ),
                action_owner="Merchandising",
            )
        )
    return findings


def _harder(current: Severity, candidate: Severity) -> Severity:
    return candidate if candidate.rank < current.rank else current
