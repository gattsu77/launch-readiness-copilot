"""JSON loading. Addressability is by JSON path, so ``products[2].pdp_status``
resolves to exactly one value in ``data/product_catalog.json``."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from app.loaders.base import LoaderError, read_text


@dataclass(frozen=True)
class JsonDocument:
    source_file: str
    data: object

    def path(self, json_path: str) -> object:
        """Resolve a dotted/indexed path like ``products[2].pdp_status``.

        Used by the evidence-grounding test to prove every JSON locator emitted
        by a run points at a value that actually exists.
        """
        node: object = self.data
        for token in _tokenize(json_path):
            if isinstance(token, int):
                if not isinstance(node, list) or token >= len(node):
                    raise KeyError(json_path)
                node = node[token]
            else:
                if not isinstance(node, dict) or token not in node:
                    raise KeyError(json_path)
                node = node[token]
        return node


def _tokenize(json_path: str) -> list[str | int]:
    tokens: list[str | int] = []
    for segment in json_path.split("."):
        name, _, rest = segment.partition("[")
        if name:
            tokens.append(name)
        while rest:
            index, _, rest = rest.partition("]")
            if index:
                try:
                    tokens.append(int(index))
                except ValueError as exc:
                    raise KeyError(json_path) from exc
            _, _, rest = rest.partition("[")
    return tokens


def load_json(path: Path) -> JsonDocument:
    text = read_text(path)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise LoaderError(f"{path.name} is not valid JSON at line {exc.lineno}") from exc
    return JsonDocument(source_file=path.name, data=data)
