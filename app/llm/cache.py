"""Content-addressed response cache, so a rerun on unchanged inputs costs nothing.

The key covers the prompt version, the model ID, and the exact prompt text, which
means a prompt edit, a model change, or a data change all miss the cache while a
plain rerun hits it. Cached files hold only the model's JSON response.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

DEFAULT_CACHE_DIR = Path(".cache") / "llm"


@dataclass(frozen=True)
class ResponseCache:
    directory: Path = DEFAULT_CACHE_DIR
    enabled: bool = True

    def key(self, *, prompt_version: str, model_id: str, system: str, user: str) -> str:
        digest = hashlib.sha256()
        for part in (prompt_version, model_id, system, user):
            digest.update(part.encode("utf-8"))
            digest.update(b"\x00")
        return digest.hexdigest()

    def get(self, key: str) -> dict[str, object] | None:
        if not self.enabled:
            return None
        path = self._path(key)
        if not path.exists():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            # A corrupt cache entry is a performance problem, not a correctness
            # one: treat it as a miss and let the call repopulate it.
            logger.warning("discarding unreadable cache entry %s", path.name)
            return None
        return payload if isinstance(payload, dict) else None

    def put(self, key: str, payload: dict[str, object]) -> None:
        if not self.enabled:
            return
        path = self._path(key)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(payload, sort_keys=True), encoding="utf-8")
        except OSError as exc:
            logger.warning("could not write cache entry: %s", exc.strerror)

    def _path(self, key: str) -> Path:
        # SECURITY-REVIEW: filename is a hex digest this module computed, so the
        # path cannot be influenced by file contents or by a model response.
        return self.directory / f"{key}.json"
