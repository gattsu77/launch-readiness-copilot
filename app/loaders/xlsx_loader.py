"""XLSX loading: an extension point, deliberately thin.

The assignment lists spreadsheet inputs, so the registry must accept ``.xlsx``.
No workbook ships with the sample data, so this is not exercised by a real run -
it exists so that adding one is a config change rather than an architecture
change. ``openpyxl`` is an optional dependency and its absence produces an
actionable message rather than an ImportError traceback.
"""

from __future__ import annotations

from pathlib import Path

from app.loaders.base import LoaderError
from app.loaders.csv_loader import CsvRow, CsvTable


def load_xlsx(path: Path, sheet: str | None = None) -> CsvTable:
    """Read the first (or named) worksheet into the same shape as a CSV table.

    Returning ``CsvTable`` means everything downstream - the locator grammar, the
    typed record mapping in ``sources.py``, the analysis modules - works on a
    spreadsheet without a single change.
    """
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise LoaderError(
            f"{path.name} needs the optional openpyxl dependency. "
            "Install it with: pip install openpyxl==3.1.5"
        ) from exc

    # SECURITY-REVIEW: parses an operator-supplied workbook. read_only avoids
    # loading the whole file into memory; data_only ignores embedded formulas so
    # no expression from the file is ever evaluated.
    try:
        workbook = load_workbook(filename=path, read_only=True, data_only=True)
    except OSError as exc:
        raise LoaderError(f"{path.name} could not be opened as a workbook: {exc.strerror}") from exc
    except Exception as exc:  # openpyxl raises library-specific errors for bad zips
        raise LoaderError(f"{path.name} is not a readable .xlsx workbook") from exc

    try:
        worksheet = workbook[sheet] if sheet else workbook.worksheets[0]
    except KeyError as exc:
        raise LoaderError(f"{path.name} has no worksheet named {sheet!r}") from exc
    except IndexError as exc:
        raise LoaderError(f"{path.name} contains no worksheets") from exc

    rows_iter = worksheet.iter_rows(values_only=True)
    try:
        header = next(rows_iter)
    except StopIteration as exc:
        raise LoaderError(f"{path.name} first worksheet is empty") from exc

    fieldnames = tuple(str(cell).strip() for cell in header if cell is not None)
    if not fieldnames:
        raise LoaderError(f"{path.name} first worksheet has no header row")

    rows: list[CsvRow] = []
    warnings: list[str] = []
    for ordinal, raw in enumerate(rows_iter, start=1):
        if all(cell is None for cell in raw):
            warnings.append(f"row {ordinal}: blank row skipped")
            continue
        values = {
            name: ("" if index >= len(raw) or raw[index] is None else str(raw[index]).strip())
            for index, name in enumerate(fieldnames)
        }
        rows.append(CsvRow(row_number=ordinal, values=values))

    workbook.close()

    if not rows:
        raise LoaderError(f"{path.name} first worksheet has a header but no data rows")

    return CsvTable(
        source_file=path.name,
        fieldnames=fieldnames,
        rows=tuple(rows),
        warnings=tuple(warnings),
    )
