"""Maps the six known launch files onto typed domain records.

This is the only module that knows both a filename and what it means. Loaders
below it are format-generic; analysis modules above it see typed records and
never touch a path or an extension.

Each logical source resolves through a list of candidate extensions, so dropping
``inventory.xlsx`` in place of ``inventory.csv`` needs no code change.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from app.loaders.base import coerce_float, coerce_int, coerce_str
from app.loaders.csv_loader import CsvTable
from app.loaders.json_loader import JsonDocument
from app.loaders.markdown_loader import MarkdownDocument, MarkdownNoteBullet, MarkdownReview
from app.loaders.registry import LoadedFile, load_file
from app.models import LaunchContext, LoadResult, LoadStatus

# Logical source name -> (filename stem, candidate extensions in priority order).
SOURCE_SPECS: dict[str, tuple[str, tuple[str, ...]]] = {
    "catalog": ("product_catalog", (".json",)),
    "inventory": ("inventory", (".csv", ".xlsx")),
    "feedback": ("customer_feedback", (".md",)),
    "returns": ("returns_data", (".csv", ".xlsx")),
    "campaign": ("campaign_checklist", (".json",)),
    "notes": ("launch_notes", (".md",)),
}

# Coverage for a SKU with no launch-week demand. Infinity rather than zero: any
# stock covers demand of nothing, so the row sorts to the top of every band and
# falls outside every shortfall comparison. Returning 0.0 read as "no coverage"
# instead of "nothing to cover" and put zero-demand SKUs in the shortfall band,
# where they were cited as evidence for a Critical launch risk.
_NO_DEMAND_COVERAGE = float("inf")


@dataclass(frozen=True)
class InventoryRow:
    row_number: int
    sku: str
    product_id: str
    color: str
    size: str
    warehouse: str
    units_available: int
    units_incoming: int
    expected_launch_week_demand: int
    status: str

    @property
    def locator(self) -> str:
        return f"row {self.row_number}, SKU {self.sku}"

    @property
    def has_launch_week_demand(self) -> bool:
        """Whether a coverage ratio is meaningful for this SKU at all.

        Coverage is stock over demand, so a SKU nobody is forecast to buy has no
        coverage question. Such a row is still real inventory and stays in the
        source; it is simply not assessable, and callers must not read its ratio as
        a measurement.
        """
        return self.expected_launch_week_demand > 0

    @property
    def coverage_on_hand(self) -> float:
        """Units physically in the building against launch-week demand."""
        if not self.has_launch_week_demand:
            return _NO_DEMAND_COVERAGE
        return self.units_available / self.expected_launch_week_demand

    @property
    def coverage_with_incoming(self) -> float:
        """Coverage counting inbound stock, which assumes the inbound lands in time.

        ``inventory.csv`` carries no arrival date, so that assumption is checked
        against the dated notes rather than against this file.
        """
        if not self.has_launch_week_demand:
            return _NO_DEMAND_COVERAGE
        return (self.units_available + self.units_incoming) / self.expected_launch_week_demand

    @property
    def unmet_units_with_incoming(self) -> int:
        return max(0, self.expected_launch_week_demand - self.units_available - self.units_incoming)

    @property
    def unmet_units_on_hand(self) -> int:
        return max(0, self.expected_launch_week_demand - self.units_available)


@dataclass(frozen=True)
class Product:
    index: int
    product_id: str
    name: str
    category: str | None
    colors: tuple[str, ...]
    sizes: tuple[str, ...]
    price_usd: float | None
    description: str | None
    care_instructions: str | None
    primary_fabric: str | None
    image_urls: tuple[str, ...]
    pdp_status: str | None
    last_updated: str | None
    # How each absent field was absent. JSON null and an empty string are both
    # gaps but they are different gaps - SL-102's care_instructions is null while
    # SL-103's description is "" - and a citation that says "null" about an empty
    # string is a citation a reviewer can catch out.
    absence_kinds: dict[str, str] = field(default_factory=dict)

    def field_locator(self, field_name: str) -> str:
        return f"products[{self.index}].{field_name}"

    def absence_of(self, field_name: str) -> str:
        return self.absence_kinds.get(field_name, "absent")


@dataclass(frozen=True)
class ReturnRecord:
    row_number: int
    return_id: str
    product_id: str
    product_name: str
    sku: str
    color: str
    size: str
    return_reason_category: str
    return_reason_detail: str
    days_to_return: int | None
    return_date: str

    @property
    def locator(self) -> str:
        return f"row {self.row_number}, {self.return_id}"


@dataclass(frozen=True)
class CampaignTask:
    index: int
    task_id: str
    task_name: str
    owner_team: str
    status: str
    due_date: str | None
    notes: str | None

    @property
    def locator(self) -> str:
        return f"task {self.task_id}"


@dataclass(frozen=True)
class LoadedSources:
    """Everything the analysis layer is allowed to see, plus how loading went."""

    launch: LaunchContext | None
    products: tuple[Product, ...]
    inventory: tuple[InventoryRow, ...]
    returns: tuple[ReturnRecord, ...]
    campaign_tasks: tuple[CampaignTask, ...]
    reviews: tuple[MarkdownReview, ...]
    note_bullets: tuple[MarkdownNoteBullet, ...]
    load_results: tuple[LoadResult, ...]
    source_filenames: dict[str, str]

    def result_for(self, logical_name: str) -> LoadResult | None:
        filename = self.source_filenames.get(logical_name)
        if filename is None:
            return None
        for result in self.load_results:
            if result.source_file == filename:
                return result
        return None

    @property
    def usable_source_count(self) -> int:
        return sum(1 for result in self.load_results if result.usable)


def _resolve(data_dir: Path, logical_name: str) -> tuple[Path, str]:
    stem, extensions = SOURCE_SPECS[logical_name]
    for extension in extensions:
        candidate = data_dir / f"{stem}{extension}"
        if candidate.exists():
            return candidate, candidate.name
    return data_dir / f"{stem}{extensions[0]}", f"{stem}{extensions[0]}"


def load_sources(data_dir: Path) -> LoadedSources:
    """Load all six logical sources, degrading per source rather than failing hard."""
    loaded: dict[str, LoadedFile] = {}
    filenames: dict[str, str] = {}
    for logical_name in SOURCE_SPECS:
        path, filename = _resolve(data_dir, logical_name)
        filenames[logical_name] = filename
        loaded[logical_name] = load_file(path)

    warnings: dict[str, list[str]] = {name: [] for name in SOURCE_SPECS}

    launch, products = _map_catalog(loaded["catalog"], warnings["catalog"])
    launch_from_campaign, tasks = _map_campaign(loaded["campaign"], warnings["campaign"])
    inventory = _map_inventory(loaded["inventory"], warnings["inventory"])
    returns = _map_returns(loaded["returns"], warnings["returns"])
    reviews = _map_reviews(loaded["feedback"])
    notes = _map_notes(loaded["notes"])

    # Report the count of typed records actually usable downstream, not the raw
    # node count the format-generic loader saw.
    mapped_counts = {
        "catalog": len(products),
        "campaign": len(tasks),
        "inventory": len(inventory),
        "returns": len(returns),
        "feedback": len(reviews),
        "notes": len(notes),
    }

    results: list[LoadResult] = []
    for logical_name, loaded_file in loaded.items():
        extra = tuple(warnings[logical_name])
        combined = loaded_file.result.warnings + extra
        status = loaded_file.result.status
        count = mapped_counts[logical_name]
        if status is LoadStatus.OK and combined:
            status = LoadStatus.DEGRADED
        if status.value in ("ok", "degraded") and count == 0:
            status = LoadStatus.FAILED
            combined += (f"{loaded_file.result.source_file} yielded no usable records",)
        results.append(
            LoadResult(
                source_file=loaded_file.result.source_file,
                status=status,
                record_count=count,
                warnings=combined,
            )
        )

    return LoadedSources(
        launch=launch_from_campaign or launch,
        products=products,
        inventory=inventory,
        returns=returns,
        campaign_tasks=tasks,
        reviews=reviews,
        note_bullets=notes,
        load_results=tuple(sorted(results, key=lambda item: item.source_file)),
        source_filenames=filenames,
    )


def _map_catalog(
    loaded: LoadedFile, warnings: list[str]
) -> tuple[LaunchContext | None, tuple[Product, ...]]:
    if not isinstance(loaded.payload, JsonDocument):
        return None, ()
    data = loaded.payload.data
    if not isinstance(data, dict):
        warnings.append("top level is not a JSON object; no products read")
        return None, ()

    raw_products = data.get("products")
    if not isinstance(raw_products, list):
        warnings.append("products is missing or not a list")
        raw_products = []

    products: list[Product] = []
    for index, raw in enumerate(raw_products):
        if not isinstance(raw, dict):
            warnings.append(f"products[{index}] is not an object; skipped")
            continue
        locator = f"products[{index}]"
        product_id = coerce_str(raw.get("product_id"), "product_id", locator)
        if product_id.warning:
            warnings.append(product_id.warning)
            continue
        # A negative or non-finite price would silently invert or poison every
        # exposure figure computed from it.
        price = coerce_float(raw.get("price_usd"), "price_usd", locator, minimum=0.0)
        if price.warning:
            warnings.append(price.warning)
        products.append(
            Product(
                index=index,
                product_id=str(product_id.value),
                name=str(raw.get("name") or product_id.value),
                category=_opt_str(raw.get("category")),
                colors=_str_tuple(raw.get("colors")),
                sizes=_str_tuple(raw.get("sizes")),
                price_usd=price.value,  # type: ignore[arg-type]
                description=_opt_str(raw.get("description")),
                care_instructions=_opt_str(raw.get("care_instructions")),
                primary_fabric=_opt_str(raw.get("primary_fabric")),
                image_urls=_str_tuple(raw.get("image_urls")),
                pdp_status=_opt_str(raw.get("pdp_status")),
                last_updated=_opt_str(raw.get("last_updated")),
                absence_kinds=_absence_kinds(raw),
            )
        )

    launch = None
    if data.get("launch_id") and data.get("launch_name"):
        launch = LaunchContext(
            launch_id=str(data["launch_id"]),
            launch_name=str(data["launch_name"]),
            launch_date="",
            paid_media_start_date="",
            email_send_date="",
            influencer_seeding_date="",
        )
    return launch, tuple(products)


def _map_campaign(
    loaded: LoadedFile, warnings: list[str]
) -> tuple[LaunchContext | None, tuple[CampaignTask, ...]]:
    if not isinstance(loaded.payload, JsonDocument):
        return None, ()
    data = loaded.payload.data
    if not isinstance(data, dict):
        warnings.append("top level is not a JSON object; no tasks read")
        return None, ()

    raw_tasks = data.get("campaign_tasks")
    if not isinstance(raw_tasks, list):
        warnings.append("campaign_tasks is missing or not a list")
        raw_tasks = []

    tasks: list[CampaignTask] = []
    for index, raw in enumerate(raw_tasks):
        if not isinstance(raw, dict):
            warnings.append(f"campaign_tasks[{index}] is not an object; skipped")
            continue
        task_id = coerce_str(raw.get("task_id"), "task_id", f"campaign_tasks[{index}]")
        if task_id.warning:
            warnings.append(task_id.warning)
            continue
        tasks.append(
            CampaignTask(
                index=index,
                task_id=str(task_id.value),
                task_name=str(raw.get("task_name") or ""),
                owner_team=str(raw.get("owner_team") or "Unassigned"),
                status=str(raw.get("status") or "unknown"),
                due_date=_opt_str(raw.get("due_date")),
                notes=_opt_str(raw.get("notes")),
            )
        )

    required_dates = (
        "launch_date",
        "paid_media_start_date",
        "email_send_date",
        "influencer_seeding_date",
    )
    missing = [name for name in required_dates if not data.get(name)]
    for name in missing:
        warnings.append(f"{name} is missing; timing checks against it are skipped")

    launch = None
    if data.get("launch_id"):
        launch = LaunchContext(
            launch_id=str(data["launch_id"]),
            launch_name=str(data.get("launch_name") or data["launch_id"]),
            launch_date=str(data.get("launch_date") or ""),
            paid_media_start_date=str(data.get("paid_media_start_date") or ""),
            email_send_date=str(data.get("email_send_date") or ""),
            influencer_seeding_date=str(data.get("influencer_seeding_date") or ""),
        )
    return launch, tuple(tasks)


_INVENTORY_INT_FIELDS = ("units_available", "units_incoming", "expected_launch_week_demand")


def _map_inventory(loaded: LoadedFile, warnings: list[str]) -> tuple[InventoryRow, ...]:
    if not isinstance(loaded.payload, CsvTable):
        return ()
    rows: list[InventoryRow] = []
    for row in loaded.payload.rows:
        locator = f"row {row.row_number}"
        sku = coerce_str(row.get("sku"), "sku", locator)
        if sku.warning:
            warnings.append(sku.warning)
            continue
        numbers: dict[str, int] = {}
        failed = False
        for field_name in _INVENTORY_INT_FIELDS:
            # Units and demand are counts, so a negative value is not a small
            # number, it is a corrupt record. Dropped with a warning rather than
            # allowed to reach a coverage ratio.
            outcome = coerce_int(
                row.get(field_name), field_name, f"{locator}, SKU {sku.value}", minimum=0
            )
            if outcome.warning:
                warnings.append(outcome.warning)
                failed = True
                break
            numbers[field_name] = int(outcome.value)  # type: ignore[arg-type]
        if failed:
            continue
        rows.append(
            InventoryRow(
                row_number=row.row_number,
                sku=str(sku.value),
                product_id=row.get("product_id"),
                color=row.get("color"),
                size=row.get("size"),
                warehouse=row.get("warehouse"),
                status=row.get("status") or "unknown",
                **numbers,
            )
        )
    return tuple(rows)


def _map_returns(loaded: LoadedFile, warnings: list[str]) -> tuple[ReturnRecord, ...]:
    if not isinstance(loaded.payload, CsvTable):
        return ()
    records: list[ReturnRecord] = []
    for row in loaded.payload.rows:
        locator = f"row {row.row_number}"
        return_id = coerce_str(row.get("return_id"), "return_id", locator)
        if return_id.warning:
            warnings.append(return_id.warning)
            continue
        days = coerce_int(row.get("days_to_return"), "days_to_return", locator)
        if days.warning:
            warnings.append(days.warning)
        records.append(
            ReturnRecord(
                row_number=row.row_number,
                return_id=str(return_id.value),
                product_id=row.get("product_id"),
                product_name=row.get("product_name"),
                sku=row.get("sku"),
                color=row.get("color"),
                size=row.get("size"),
                return_reason_category=row.get("return_reason_category"),
                return_reason_detail=row.get("return_reason_detail"),
                days_to_return=days.value,  # type: ignore[arg-type]
                return_date=row.get("return_date"),
            )
        )
    return tuple(records)


def _map_reviews(loaded: LoadedFile) -> tuple[MarkdownReview, ...]:
    if not isinstance(loaded.payload, MarkdownDocument):
        return ()
    return loaded.payload.reviews


def _map_notes(loaded: LoadedFile) -> tuple[MarkdownNoteBullet, ...]:
    if not isinstance(loaded.payload, MarkdownDocument):
        return ()
    return loaded.payload.note_bullets


def _absence_kinds(raw: dict[str, object]) -> dict[str, str]:
    """Record how each absent field was absent, before normalisation loses it."""
    kinds: dict[str, str] = {}
    for key, value in sorted(raw.items()):
        if value is None:
            kinds[key] = "null"
        elif isinstance(value, str) and value.strip() == "":
            kinds[key] = "an empty string"
        elif isinstance(value, list) and not value:
            kinds[key] = "an empty list"
    return kinds


def _opt_str(raw: object) -> str | None:
    """Normalise a scalar to a populated string or ``None``.

    How the value was absent is captured separately by :func:`_absence_kinds`, so
    collapsing null and "" here does not lose that distinction.
    """
    if raw is None:
        return None
    text = str(raw).strip()
    return text or None


def _str_tuple(raw: object) -> tuple[str, ...]:
    if not isinstance(raw, list):
        return ()
    return tuple(str(item).strip() for item in raw if str(item).strip())
