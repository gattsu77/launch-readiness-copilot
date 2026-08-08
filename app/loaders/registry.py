"""Extension-keyed loader registry.

Adding a format means registering one function here. Nothing upstream of this
module knows which formats exist, and nothing downstream knows which loader ran.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app.loaders.base import LoaderError
from app.loaders.csv_loader import load_csv
from app.loaders.json_loader import load_json
from app.loaders.markdown_loader import load_markdown
from app.loaders.xlsx_loader import load_xlsx
from app.models import LoadResult, LoadStatus

_REGISTRY: dict[str, Callable[[Path], object]] = {
    ".csv": load_csv,
    ".json": load_json,
    ".md": load_markdown,
    ".markdown": load_markdown,
    ".xlsx": load_xlsx,
}


@dataclass(frozen=True)
class LoadedFile:
    """A parsed payload plus the outcome of parsing it.

    ``payload`` is ``None`` exactly when ``result.status`` is FAILED or MISSING,
    which is what lets the orchestrator degrade one source without losing the rest.
    """

    result: LoadResult
    payload: object | None


def supported_extensions() -> tuple[str, ...]:
    return tuple(sorted(_REGISTRY))


def _record_count(payload: object) -> int:
    for attribute in ("rows", "reviews"):
        value = getattr(payload, attribute, None)
        if value is not None:
            count = len(value)
            if attribute == "reviews":
                count += len(getattr(payload, "note_bullets", ()))
            return count
    if getattr(payload, "note_bullets", None) is not None:
        return len(payload.note_bullets)  # type: ignore[union-attr]
    data = getattr(payload, "data", None)
    if isinstance(data, dict):
        return len(data)
    if isinstance(data, list):
        return len(data)
    return 0


def load_file(path: Path) -> LoadedFile:
    """Load one file, converting every failure into a reportable ``LoadResult``.

    A source that cannot be parsed is never silently dropped: it comes back with
    FAILED or MISSING status and a warning that becomes a data-gap disclosure.
    """
    extension = path.suffix.lower()
    loader = _REGISTRY.get(extension)
    if loader is None:
        return LoadedFile(
            result=LoadResult(
                source_file=path.name,
                status=LoadStatus.FAILED,
                warnings=(
                    f"unsupported extension {extension!r}; "
                    f"registered formats are {', '.join(supported_extensions())}",
                ),
            ),
            payload=None,
        )

    try:
        payload = loader(path)
    except LoaderError as exc:
        status = LoadStatus.MISSING if "not found" in str(exc) else LoadStatus.FAILED
        return LoadedFile(
            result=LoadResult(source_file=path.name, status=status, warnings=(str(exc),)),
            payload=None,
        )

    warnings = tuple(getattr(payload, "warnings", ()))
    return LoadedFile(
        result=LoadResult(
            source_file=path.name,
            status=LoadStatus.DEGRADED if warnings else LoadStatus.OK,
            record_count=_record_count(payload),
            warnings=warnings,
        ),
        payload=payload,
    )
