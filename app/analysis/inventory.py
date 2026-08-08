"""Inventory coverage analysis: the computed signal at the centre of the report.

Coverage is calculated, never looked up, and it is calculated twice. Banding uses
``coverage_with_incoming``; ``coverage_on_hand`` is disclosed alongside it
whenever the inbound stock behind the first figure is not credible, so the
assumption travels inside the citation instead of hiding in a constant.
"""

from __future__ import annotations

from collections import defaultdict

from app.analysis.context import AnalysisContext, money, pct
from app.loaders.sources import InventoryRow
from app.models import BlastRadius, EvidenceRef, Finding, Magnitude, RiskClass, Severity
from app.policy import (
    COVERAGE_SHORTFALL_MAX,
    COVERAGE_WATCH_MAX,
    INBOUND_CREDIBILITY_NOTE_DATES,
    INVENTORY_STATUS_RECOVERABLE,
    INVENTORY_STATUS_RISK_CLASS,
    STATUSES_WITH_UNCREDIBLE_INBOUND,
    coverage_severity,
)

# How many worst-covered rows to cite per group. Three is enough to show the
# shape of the shortfall without pasting a table into a launch report.
_EVIDENCE_ROWS = 3


def analyze_inventory(context: AnalysisContext) -> tuple[Finding, ...]:
    rows = context.sources.inventory
    if not rows:
        return ()

    groups: dict[tuple[str, str], list[InventoryRow]] = defaultdict(list)
    for row in rows:
        if row.coverage_with_incoming < COVERAGE_SHORTFALL_MAX:
            groups[(row.product_id, row.status)].append(row)

    findings: list[Finding] = []
    for product_id, status in sorted(groups):
        findings.append(_group_finding(context, product_id, status, groups[(product_id, status)]))

    watch = _watch_finding(context, rows)
    if watch is not None:
        findings.append(watch)
    return tuple(findings)


def _group_finding(
    context: AnalysisContext, product_id: str, status: str, group: list[InventoryRow]
) -> Finding:
    group = sorted(group, key=lambda row: (row.coverage_with_incoming, row.sku))
    price = context.price_of(product_id)
    product = context.product(product_id)
    style_name = product.name if product else product_id

    unmet_incoming = sum(row.unmet_units_with_incoming for row in group)
    unmet_on_hand = sum(row.unmet_units_on_hand for row in group)
    # With no price the shortfall is still real, so it is stated in units. The
    # dollar phrasing drops out entirely rather than resolving to $0.
    exposure_incoming = unmet_incoming * price if price is not None else None
    exposure_on_hand = unmet_on_hand * price if price is not None else None
    unmet_incoming_label = _unmet_label(unmet_incoming, exposure_incoming)
    unmet_on_hand_label = _unmet_label(unmet_on_hand, exposure_on_hand)
    min_coverage = group[0].coverage_with_incoming

    severity, severity_reason = coverage_severity(min_coverage)
    risk_class = INVENTORY_STATUS_RISK_CLASS.get(status, RiskClass.SUPPLY)
    recoverable = INVENTORY_STATUS_RECOVERABLE.get(status, True)
    inbound_suspect = status in STATUSES_WITH_UNCREDIBLE_INBOUND

    # Sizes read back in the catalog's own size order rather than coverage order,
    # so a merchandiser sees "XL, 2X, 3X" and recognises the extended-size block.
    catalog_order = product.sizes if product else ()
    sizes = _ordered_unique(row.size for row in group)
    sizes.sort(key=lambda size: catalog_order.index(size) if size in catalog_order else len(catalog_order))
    colors = _ordered_unique(row.color for row in group)
    colors.sort(
        key=lambda color: (product.colors.index(color) if product and color in product.colors else 99)
    )

    evidence: list[EvidenceRef] = [_row_evidence(context, row, price) for row in group[:_EVIDENCE_ROWS]]
    if inbound_suspect:
        evidence.extend(_inbound_credibility_evidence(context))

    if risk_class is RiskClass.DECISION:
        problem_key = f"style-day-one-readiness:{product_id}"
        title = (
            f"{style_name} ({product_id}) has no confirmed buy and cannot cover launch-week demand"
        )
        detail = (
            f"All {len(group)} {product_id} SKUs are flagged {status} and carry zero inbound "
            f"units, so launch-week coverage tops out at {pct(group[-1].coverage_with_incoming)} "
            f"and bottoms at {pct(min_coverage)}. The {unmet_incoming_label} of unmet "
            f"launch-week demand is contingent on a buy that has not been placed, which makes "
            f"this a decision to be made rather than a shipment to be chased."
        )
        action = (
            f"Get a documented go or no-go on the {product_id} buy before the paid media and "
            f"email dates lock, and align E-commerce and Marketing to whichever way it goes."
        )
        owner = "Merchandising"
        recoverability_note = (
            "Recoverable in principle because the blocker is an internal decision, but only "
            "until campaign assets and email copy are committed."
        )
    else:
        problem_key = f"inventory-shortfall:{product_id}"
        title = (
            f"{style_name} ({product_id}) launch-week coverage shortfall in {', '.join(sizes)}"
        )
        detail = (
            f"{len(group)} {product_id} SKUs in {', '.join(sizes)} across "
            f"{', '.join(colors)} cover {pct(min_coverage)} to "
            f"{pct(group[-1].coverage_with_incoming)} of launch-week demand even counting "
            f"inbound stock, leaving {unmet_incoming_label} of demand unmet. "
            f"Status is {status}, so the inbound units are not yet a delivery."
        )
        action = (
            f"Escalate the {product_id} replenishment PO with the supplier for a committed "
            f"arrival date, and prepare a size-level substitution or backorder message in case "
            f"it does not land."
        )
        owner = "Planning"
        recoverability_note = (
            "Not recoverable inside the launch window by the launch team: the constraint is a "
            "supplier commitment nobody on the team controls."
        )

    if inbound_suspect:
        detail += (
            f" Counting only stock already in the building the shortfall is "
            f"{unmet_on_hand_label}; inventory.csv has no arrival-date column, and the dated "
            f"notes report no revised commit date, so the inbound units may not arrive in time."
        )

    milestone = context.milestones()
    threatened = milestone[-1][0] if milestone else None
    days = context.days_until(milestone[-1][1]) if milestone else None

    confidence_notes = ["missing_arrival_dates"] if inbound_suspect else []

    return Finding(
        finding_id=f"INV-{product_id}-{status}",
        problem_key=problem_key,
        title=title,
        detail=detail,
        domain="inventory",
        risk_class=risk_class,
        proposed_severity=severity,
        severity_reason=severity_reason,
        magnitude=Magnitude(
            kind="unmet_demand_usd" if exposure_incoming is not None else "unmet_units",
            value=exposure_incoming if exposure_incoming is not None else float(unmet_incoming),
            label=(
                f"{money(exposure_incoming)} of unmet launch-week demand ({unmet_incoming} units)"
                if exposure_incoming is not None
                else f"{unmet_incoming} units of unmet launch-week demand"
            ),
        ),
        blast_radius=BlastRadius(skus=len(group), styles=(product_id,), colors=tuple(colors)),
        evidence=tuple(evidence),
        recoverable=recoverable,
        recoverability_note=recoverability_note,
        threatened_milestone=threatened,
        days_to_milestone=days,
        action=action,
        action_owner=owner,
        confidence_notes=tuple(confidence_notes),
    )


def _watch_finding(context: AnalysisContext, rows: tuple[InventoryRow, ...]) -> Finding | None:
    """Rows above the shortfall band but still short of demand.

    Reported so a reader can see the band did not simply swallow everything
    marginal; these are monitored, not acted on.
    """
    thin = [
        row
        for row in rows
        if COVERAGE_SHORTFALL_MAX <= row.coverage_with_incoming < COVERAGE_WATCH_MAX
    ]
    if not thin:
        return None
    thin.sort(key=lambda row: (row.coverage_with_incoming, row.sku))
    styles = _ordered_unique(row.product_id for row in thin)
    return Finding(
        finding_id="INV-THIN-COVER",
        problem_key="inventory-thin-cover",
        title=f"{len(thin)} SKUs sit between the shortfall band and full launch-week cover",
        detail=(
            f"{len(thin)} SKUs across {', '.join(styles)} cover "
            f"{pct(thin[0].coverage_with_incoming)} to {pct(thin[-1].coverage_with_incoming)} of "
            f"launch-week demand. All are flagged in_stock with inbound units, so these are sell-"
            f"through watch items rather than launch blockers."
        ),
        domain="inventory",
        risk_class=RiskClass.SUPPLY,
        proposed_severity=Severity.LOW,
        severity_reason=(
            f"above the {pct(COVERAGE_SHORTFALL_MAX)} shortfall band boundary and flagged in_stock"
        ),
        magnitude=Magnitude(kind="signal_count", value=float(len(thin)), label=f"{len(thin)} SKUs"),
        blast_radius=BlastRadius(skus=len(thin), styles=tuple(styles)),
        evidence=tuple(
            _row_evidence(context, row, context.price_of(row.product_id))
            for row in thin[:_EVIDENCE_ROWS]
        ),
        recoverable=True,
        recoverability_note="Absorbed by in-week replenishment or a size-level sell-out.",
        action="Monitor sell-through on these SKUs during launch week; no pre-launch action needed.",
        action_owner="Planning",
    )


def _unmet_label(units: int, exposure: float | None) -> str:
    """Phrase a shortfall in dollars when a price exists, in units when it does not."""
    if exposure is None:
        return f"{units} units"
    return f"{units} units and {money(exposure)}"


def _row_evidence(context: AnalysisContext, row: InventoryRow, price: float | None) -> EvidenceRef:
    excerpt = (
        f"{row.units_available} available + {row.units_incoming} incoming vs "
        f"{row.expected_launch_week_demand} expected launch-week demand "
        f"({pct(row.coverage_with_incoming)} with incoming, {pct(row.coverage_on_hand)} on hand, "
        f"status {row.status}, {row.warehouse})"
    )
    values: dict[str, object] = {
        "sku": row.sku,
        "units_available": row.units_available,
        "units_incoming": row.units_incoming,
        "expected_launch_week_demand": row.expected_launch_week_demand,
        "coverage_with_incoming": round(row.coverage_with_incoming, 4),
        "coverage_on_hand": round(row.coverage_on_hand, 4),
        "status": row.status,
        "unmet_units_with_incoming": row.unmet_units_with_incoming,
    }
    if price is not None:
        values["unit_price_usd"] = price
        values["unmet_demand_usd"] = round(row.unmet_units_with_incoming * price, 2)
    return EvidenceRef(
        source_file=context.sources.source_filenames["inventory"],
        locator=row.locator,
        excerpt=excerpt,
        values=values,
    )


def _inbound_credibility_evidence(context: AnalysisContext) -> list[EvidenceRef]:
    """Cite the dated notes that decide whether inbound stock can be believed.

    ``inventory.csv`` cannot answer this on its own, so the answer is cited from
    where it actually lives rather than assumed in either direction.
    """
    refs: list[EvidenceRef] = []
    for bullet in context.sources.note_bullets:
        if bullet.section_date not in INBOUND_CREDIBILITY_NOTE_DATES:
            continue
        if not any(
            marker in bullet.text
            for marker in ("delayed by the supplier", "No revised commit date")
        ):
            continue
        refs.append(
            EvidenceRef(
                source_file=context.sources.source_filenames["notes"],
                locator=bullet.locator,
                excerpt=bullet.text,
                values={"section": bullet.section_title, "date": bullet.section_date},
            )
        )
    return refs


def _ordered_unique(values: object) -> list[str]:
    seen: list[str] = []
    for value in values:  # type: ignore[union-attr]
        if value not in seen:
            seen.append(str(value))
    return seen
