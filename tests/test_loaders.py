"""Load mechanics: real CSV parsing, markdown segmentation, and the format registry."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.loaders import load_file, supported_extensions
from app.loaders.base import LoaderError, read_text
from app.loaders.csv_loader import load_csv
from app.loaders.json_loader import load_json
from app.loaders.markdown_loader import load_markdown
from app.loaders.sources import load_sources
from app.loaders.xlsx_loader import load_xlsx
from app.models import LoadStatus


def test_quoted_commas_survive_csv_parsing(sources):
    """The deliberate CSV-parsing test the sample data plants.

    ``str.split(',')`` would break both of these fields in half.
    """
    by_id = {record.return_id: record for record in sources.returns}

    assert by_id["RTN-8806"].return_reason_detail == "Ran small, sized up recommended"
    assert by_id["RTN-8806"].return_reason_category == "Fit - Runs Small"
    assert by_id["RTN-8806"].days_to_return == 7

    assert by_id["RTN-8815"].return_reason_detail == "Rolling waistband, wider elastic requested"
    assert by_id["RTN-8815"].return_reason_category == "Fit - Waistband"
    assert by_id["RTN-8815"].days_to_return == 13


def test_all_eighteen_returns_load(sources):
    assert len(sources.returns) == 18


def test_csv_row_numbers_match_the_locator_grammar(sources):
    """``row 16`` must mean the sixteenth data row, as the assignment's example does."""
    row = next(item for item in sources.inventory if item.sku == "SL-101-SAB-2X")
    assert row.row_number == 16
    assert row.locator == "row 16, SKU SL-101-SAB-2X"


def test_inventory_coverage_is_computed_not_read(sources):
    row = next(item for item in sources.inventory if item.sku == "SL-101-SAB-2X")
    assert row.units_available == 17
    assert row.units_incoming == 6
    assert row.expected_launch_week_demand == 87
    assert row.coverage_with_incoming == pytest.approx(23 / 87)
    assert row.coverage_on_hand == pytest.approx(17 / 87)
    assert row.unmet_units_with_incoming == 64
    assert row.unmet_units_on_hand == 70


def test_markdown_segments_reviews_into_addressable_records(sources):
    assert len(sources.reviews) == 20
    by_locator = {review.locator: review for review in sources.reviews}

    review = by_locator["Review #4502"]
    assert review.product_name == "Soft Lounge Brief"
    assert review.size == "S"
    assert review.rating == 2
    assert review.review_date == "2025-11-09"
    assert review.verified is True
    assert review.text.startswith("The elastic at the top rolls and digs in.")

    # Wrapped lines must be joined, or a span check against the source text fails.
    assert "\n" not in by_locator["Review #4471"].text
    assert "waistband rolls down after about an hour of wear" in by_locator["Review #4471"].text

    assert by_locator["Review #4590"].verified is False


def test_markdown_segments_dated_note_bullets(sources):
    assert len(sources.note_bullets) == 16
    by_locator = {bullet.locator: bullet for bullet in sources.note_bullets}

    bullet = by_locator["2026-02-26 bullet 2"]
    assert bullet.section_date == "2026-02-26"
    assert bullet.section_title == "Cross-functional Check-in"
    assert bullet.bullet_index == 2
    # The quote wraps mid-phrase in the file; normalisation must repair it.
    assert 'is "tight, not fine"' in bullet.text
    assert "No revised commit date from the supplier yet." in bullet.text

    assert by_locator["2026-02-10 bullet 1"].section_title == "Merch/Planning Sync"


def test_json_paths_resolve(data_dir: Path):
    document = load_json(data_dir / "product_catalog.json")
    assert document.path("products[2].pdp_status") == "draft"
    assert document.path("products[2].description") == ""
    assert document.path("products[1].care_instructions") is None
    with pytest.raises(KeyError):
        document.path("products[9].pdp_status")


def test_absence_kind_distinguishes_null_from_empty_string(sources):
    by_id = {product.product_id: product for product in sources.products}
    assert by_id["SL-103"].absence_of("description") == "an empty string"
    assert by_id["SL-103"].absence_of("care_instructions") == "null"
    assert by_id["SL-103"].absence_of("image_urls") == "an empty list"


def test_registry_covers_the_required_formats():
    extensions = supported_extensions()
    for required in (".csv", ".json", ".md", ".xlsx"):
        assert required in extensions


def test_unsupported_extension_degrades_rather_than_raising(tmp_path: Path):
    path = tmp_path / "notes.rtf"
    path.write_text("irrelevant", encoding="utf-8")
    loaded = load_file(path)
    assert loaded.result.status is LoadStatus.FAILED
    assert loaded.payload is None
    assert "unsupported extension" in loaded.result.warnings[0]


def test_missing_file_reports_missing_not_failed(tmp_path: Path):
    loaded = load_file(tmp_path / "inventory.csv")
    assert loaded.result.status is LoadStatus.MISSING
    assert loaded.payload is None


def test_empty_and_headerless_csv_are_rejected_with_a_clear_message(tmp_path: Path):
    empty = tmp_path / "empty.csv"
    empty.write_text("", encoding="utf-8")
    with pytest.raises(LoaderError, match="is empty"):
        read_text(empty)

    header_only = tmp_path / "header_only.csv"
    header_only.write_text("a,b,c\n", encoding="utf-8")
    with pytest.raises(LoaderError, match="no data rows"):
        load_csv(header_only)


def test_malformed_rows_produce_warnings_not_exceptions(tmp_path: Path):
    path = tmp_path / "inventory.csv"
    path.write_text(
        "sku,product_id,color,size,warehouse,units_available,units_incoming,"
        "expected_launch_week_demand,status\n"
        "SL-999-ONY-M,SL-999,Onyx,M,DC-X,not-a-number,0,100,in_stock\n"
        "SL-999-ONY-L,SL-999,Onyx,L,DC-X,50,0,100,in_stock\n",
        encoding="utf-8",
    )
    table = load_csv(path)
    assert len(table.rows) == 2

    sources = load_sources(tmp_path)
    result = sources.result_for("inventory")
    assert result is not None
    assert result.status is LoadStatus.DEGRADED
    assert any("units_available is not an integer" in warning for warning in result.warnings)
    # The good row survives; only the unparseable one is dropped, and it is reported.
    assert [row.sku for row in sources.inventory] == ["SL-999-ONY-L"]


_INVENTORY_HEADER = (
    "sku,product_id,color,size,warehouse,units_available,units_incoming,"
    "expected_launch_week_demand,status\n"
)


def test_impossible_unit_counts_are_dropped_with_a_warning(tmp_path: Path):
    """A parseable number can still be one the warehouse could not have produced.

    Negative counts previously flowed into a coverage ratio and helped decide a
    launch verdict.
    """
    path = tmp_path / "inventory.csv"
    path.write_text(
        _INVENTORY_HEADER
        + "SL-999-ONY-M,SL-999,Onyx,M,DC-X,-5,0,100,in_stock\n"
        + "SL-999-ONY-L,SL-999,Onyx,L,DC-X,50,-2,100,in_stock\n"
        + "SL-999-ONY-S,SL-999,Onyx,S,DC-X,50,0,-100,in_stock\n"
        + "SL-999-ONY-XL,SL-999,Onyx,XL,DC-X,50,0,100,in_stock\n",
        encoding="utf-8",
    )
    sources = load_sources(tmp_path)
    result = sources.result_for("inventory")
    assert result is not None
    assert result.status is LoadStatus.DEGRADED
    assert [row.sku for row in sources.inventory] == ["SL-999-ONY-XL"]
    for field in ("units_available", "units_incoming", "expected_launch_week_demand"):
        assert any(f"{field} is below 0" in warning for warning in result.warnings)


def test_a_sku_with_no_launch_week_demand_has_no_coverage_question(tmp_path: Path):
    """Zero demand is nothing to cover, not a total shortfall.

    Returning 0.0 here read as "no coverage" and put the row inside the shortfall
    band, where it was cited as evidence for a Critical launch risk.
    """
    path = tmp_path / "inventory.csv"
    path.write_text(
        _INVENTORY_HEADER + "SL-999-ONY-M,SL-999,Onyx,M,DC-X,0,0,0,in_stock\n",
        encoding="utf-8",
    )
    row = load_sources(tmp_path).inventory[0]
    assert row.has_launch_week_demand is False
    assert row.unmet_units_with_incoming == 0
    from app.policy import COVERAGE_SHORTFALL_MAX, COVERAGE_WATCH_MAX

    assert row.coverage_with_incoming > COVERAGE_SHORTFALL_MAX
    assert row.coverage_with_incoming > COVERAGE_WATCH_MAX
    assert row.coverage_on_hand > COVERAGE_WATCH_MAX


def test_non_finite_prices_are_rejected_rather_than_serialised(tmp_path: Path):
    """NaN and Infinity parse cleanly, then serialise as tokens no JSON reader accepts."""
    import json

    (tmp_path / "product_catalog.json").write_text(
        json.dumps(
            {
                "launch_id": "LNCH-TEST",
                "launch_name": "Test",
                "products": [
                    {"product_id": "SL-900", "name": "A", "price_usd": "NaN"},
                    {"product_id": "SL-901", "name": "B", "price_usd": "-12.5"},
                    {"product_id": "SL-902", "name": "C", "price_usd": "39.0"},
                ],
            }
        ),
        encoding="utf-8",
    )
    result = load_sources(tmp_path).result_for("catalog")
    assert result is not None
    assert any("price_usd is not finite" in warning for warning in result.warnings)
    assert any("price_usd is below 0" in warning for warning in result.warnings)


def test_markdown_with_no_records_is_a_load_failure(tmp_path: Path):
    path = tmp_path / "launch_notes.md"
    path.write_text("# Heading only\n\nSome prose with no bullets.\n", encoding="utf-8")
    with pytest.raises(LoaderError, match="no reviews or dated note bullets"):
        load_markdown(path)


def test_xlsx_without_openpyxl_gives_an_actionable_error(tmp_path: Path, monkeypatch):
    """XLSX is an extension point, and its optional dependency must fail cleanly."""
    import builtins

    real_import = builtins.__import__

    def fail_openpyxl(name, *args, **kwargs):
        if name == "openpyxl":
            raise ImportError("no openpyxl")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fail_openpyxl)

    path = tmp_path / "inventory.xlsx"
    path.write_bytes(b"not really a workbook")
    with pytest.raises(LoaderError, match="pip install openpyxl"):
        load_xlsx(path)


def test_every_source_loads_cleanly_from_the_committed_data(sources):
    assert sources.usable_source_count == 6
    for result in sources.load_results:
        assert result.status is LoadStatus.OK, (result.source_file, result.warnings)
        assert result.record_count > 0
