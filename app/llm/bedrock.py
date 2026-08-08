"""AWS Bedrock extraction client, opt-in behind ``--llm bedrock``.

``boto3`` is an optional import. Every expected failure - a missing library, an
expired token, a ``ClientError``, a throttle that survives bounded retries, a
timeout, or a response that is not JSON - returns ``ClientResult(error=...)`` so
the runner falls back to the lexicon for that source and records the reason.
Nothing here raises into the pipeline, and nothing here logs a credential.
"""

from __future__ import annotations

import json
import logging
import os
import time
from typing import Any

from app.extraction.schema import ClientResult, ExtractionRequest
from app.llm.cache import ResponseCache
from app.llm.prompts import PROMPT_VERSION, build_prompt
from app.policy import (
    DEFAULT_BEDROCK_MODEL_ID,
    DEFAULT_BEDROCK_REGION,
    LLM_MAX_ATTEMPTS,
    LLM_MAX_OUTPUT_TOKENS,
    LLM_RETRY_BASE_SECONDS,
    LLM_TEMPERATURE,
)

logger = logging.getLogger(__name__)

# Errors worth retrying: transient service-side conditions. Everything else fails
# straight to the lexicon rather than burning latency on a call that will not succeed.
_RETRYABLE_ERROR_CODES = frozenset(
    {
        "ThrottlingException",
        "TooManyRequestsException",
        "ServiceUnavailableException",
        "InternalServerException",
        "ModelTimeoutException",
        "ModelNotReadyException",
    }
)


def resolve_model_id(override: str | None = None) -> str:
    return override or os.environ.get("BEDROCK_MODEL_ID") or DEFAULT_BEDROCK_MODEL_ID


def resolve_region(override: str | None = None) -> str:
    return (
        override
        or os.environ.get("BEDROCK_REGION")
        or os.environ.get("AWS_REGION")
        or DEFAULT_BEDROCK_REGION
    )


class BedrockExtractor:
    """Calls Bedrock ``converse`` at temperature 0 with a JSON-only contract."""

    name = "bedrock"

    def __init__(
        self,
        *,
        model_id: str | None = None,
        region: str | None = None,
        cache: ResponseCache | None = None,
        runtime_client: Any | None = None,
    ) -> None:
        self.model_id = resolve_model_id(model_id)
        self.region = resolve_region(region)
        self.cache = cache if cache is not None else ResponseCache()
        # Injectable so tests exercise every branch against a stub with no network.
        self._client = runtime_client
        self._client_error: str | None = None

    def _runtime(self) -> Any | None:
        if self._client is not None or self._client_error is not None:
            return self._client
        try:
            import boto3
        except ImportError:
            self._client_error = (
                "boto3 is not installed; install it with pip install boto3==1.35.49"
            )
            logger.warning("bedrock unavailable: %s", self._client_error)
            return None
        try:
            # SECURITY-REVIEW: outbound network client. Credentials come from the
            # standard boto3 chain (env vars, AWS_PROFILE, ~/.aws/credentials) and
            # are never read, logged, or written into the report by this code.
            self._client = boto3.client("bedrock-runtime", region_name=self.region)
        except Exception as exc:
            self._client_error = f"could not create a bedrock-runtime client: {type(exc).__name__}"
            logger.warning("bedrock unavailable: %s", self._client_error)
            return None
        return self._client

    def extract(self, request: ExtractionRequest) -> ClientResult:
        prompt = build_prompt(request)
        if prompt.truncated:
            logger.warning(
                "%s: input cap reached, sent %d of %d records",
                request.source_file,
                prompt.records_sent,
                len(request.records),
            )

        cache_key = self.cache.key(
            prompt_version=PROMPT_VERSION,
            model_id=self.model_id,
            system=prompt.system,
            user=prompt.user,
        )
        cached = self.cache.get(cache_key)
        if cached is not None:
            candidates = _parse_candidates(cached.get("text", ""))
            if candidates is not None:
                return ClientResult(candidates=candidates, cache_hits=1)

        runtime = self._runtime()
        if runtime is None:
            return ClientResult(error=self._client_error or "bedrock client unavailable")

        response, error = self._converse(runtime, prompt.system, prompt.user, request.source_file)
        if error is not None:
            return ClientResult(calls=1, error=error)

        text = _response_text(response)
        usage = response.get("usage", {}) if isinstance(response, dict) else {}
        input_tokens = int(usage.get("inputTokens", 0) or 0)
        output_tokens = int(usage.get("outputTokens", 0) or 0)

        candidates = _parse_candidates(text)
        if candidates is None:
            # A max_tokens stop truncates the JSON mid-object, which is
            # indistinguishable from a malformed reply once parsing fails. Naming the
            # cause separately keeps an output-budget problem from being mistaken for
            # a misbehaving model, since the fix is a policy change and not a retry.
            stop_reason = response.get("stopReason") if isinstance(response, dict) else None
            if stop_reason == "max_tokens":
                cause = (
                    f"model response hit the {LLM_MAX_OUTPUT_TOKENS}-token output cap "
                    "and was truncated mid-JSON; raise LLM_MAX_OUTPUT_TOKENS"
                )
            else:
                cause = "model response was not the expected JSON object"
            return ClientResult(
                calls=1,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                error=cause,
            )

        self.cache.put(cache_key, {"text": text})
        return ClientResult(
            candidates=candidates,
            calls=1,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )

    def _converse(
        self, runtime: Any, system: str, user: str, source_file: str
    ) -> tuple[dict[str, Any] | None, str | None]:
        last_error = "bedrock call failed"
        for attempt in range(1, LLM_MAX_ATTEMPTS + 1):
            try:
                return (
                    runtime.converse(
                        modelId=self.model_id,
                        system=[{"text": system}],
                        messages=[{"role": "user", "content": [{"text": user}]}],
                        inferenceConfig={
                            "temperature": LLM_TEMPERATURE,
                            "maxTokens": LLM_MAX_OUTPUT_TOKENS,
                        },
                    ),
                    None,
                )
            except Exception as exc:
                code = _error_code(exc)
                last_error = f"{code} on {source_file}"
                if code not in _RETRYABLE_ERROR_CODES or attempt == LLM_MAX_ATTEMPTS:
                    logger.warning("bedrock call failed (%s); falling back", code)
                    return None, last_error
                delay = LLM_RETRY_BASE_SECONDS * (2 ** (attempt - 1))
                logger.warning("bedrock %s, retrying in %.1fs", code, delay)
                time.sleep(delay)
        return None, last_error


def _error_code(exc: BaseException) -> str:
    """Extract a boto3 error code without importing botocore.

    Keeps ``boto3`` genuinely optional: this module must be importable, and the
    error path testable, on a machine that has never installed it.
    """
    response = getattr(exc, "response", None)
    if isinstance(response, dict):
        error = response.get("Error")
        if isinstance(error, dict) and error.get("Code"):
            return str(error["Code"])
    return type(exc).__name__


def _response_text(response: object) -> str:
    if not isinstance(response, dict):
        return ""
    message = response.get("output", {})
    if not isinstance(message, dict):
        return ""
    content = message.get("message", {})
    if not isinstance(content, dict):
        return ""
    blocks = content.get("content", [])
    if not isinstance(blocks, list):
        return ""
    return "".join(
        str(block["text"]) for block in blocks if isinstance(block, dict) and "text" in block
    )


def _parse_candidates(text: str) -> tuple[dict[str, object], ...] | None:
    """Parse the JSON-only response contract, tolerating stray markdown fences.

    Returns ``None`` for anything unparseable so the caller falls back rather than
    proceeding with a partial read. Field-level validation happens later, in
    ``app/extraction/validator.py``, for both clients alike.
    """
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.strip("`")
        _, _, stripped = stripped.partition("\n")
    start, end = stripped.find("{"), stripped.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        payload = json.loads(stripped[start : end + 1])
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    items = payload.get("extractions")
    if not isinstance(items, list):
        return None
    return tuple(item for item in items if isinstance(item, dict))
