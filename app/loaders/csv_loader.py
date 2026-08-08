"""CSV loading through the standard-library ``csv`` module.

``str.split(',')`` is wrong for this data and the sample set proves it:
``RTN-8806`` carries ``"Ran small, sized up recommended"`` and ``RTN-8815``
carries ``"Rolling waistband, wider elastic requested"``, both with a comma
inside a quoted field.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from pathlib import Path

from app.loaders.base import LoaderError, read_text


@dataclass(frozen=True)
class CsvRow:
    """One data row, addressable by its 1-based ordinal excluding the header.

    That ordinal is what the locator grammar means by ``row 16`` - the sixteenth
    data row of ``inventory.csv``, which is ``SL-101-SAB-2X``.
    """

    row_number: int
    values: dict[str, str]

    def get(self, key: str, default: str = "") -> str:
        return self.values.get(key, default)


@dataclass(frozen=True)
class CsvTable:
    source_file: str
    fieldnames: tuple[str, ...]
    rows: tuple[CsvRow, ...]
    warnings: tuple[str, ...] = field(default_factory=tuple)


def load_csv(path: Path) -> CsvTable:
    text = read_text(path)
    reader = csv.DictReader(io.StringIO(text, newline=""))
    if reader.fieldnames is None:
        raise LoaderError(f"{path.name} has no header row")

    fieldnames = tuple(name.strip() for name in reader.fieldnames)
    if any(name == "" for name in fieldnames):
        raise LoaderError(f"{path.name} has an unnamed header column")

    rows: list[CsvRow] = []
    warnings: list[str] = []
    for ordinal, raw in enumerate(reader, start=1):
        locator = f"row {ordinal}"
        if None in raw:  # csv puts surplus fields under the None key
            warnings.append(f"{locator}: more fields than header columns; surplus ignored")
            raw.pop(None, None)
        values = {
            name: ("" if raw.get(name) is None else str(raw[name]).strip()) for name in fieldnames
        }
        missing = [name for name in fieldnames if raw.get(name) is None]
        if missing:
            warnings.append(f"{locator}: missing values for {', '.join(missing)}")
        rows.append(CsvRow(row_number=ordinal, values=values))

    if not rows:
        raise LoaderError(f"{path.name} has a header but no data rows")

    return CsvTable(
        source_file=path.name,
        fieldnames=fieldnames,
        rows=tuple(rows),
        warnings=tuple(warnings),
    )
