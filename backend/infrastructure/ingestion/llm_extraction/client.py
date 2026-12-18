"""LLM client for structured extraction over an OpenAI-compatible endpoint (plan v2, R2).

Works with Alibaba Bailian (DashScope compatible mode) now and a local vLLM server in R7:
both speak the OpenAI chat-completions protocol, so only ``base_url`` / ``model`` change.

Robustness:
* transport errors / rate limits -> exponential backoff with jitter;
* unparseable JSON -> re-ask with the parser error (up to ``max_retries``);
* item-level validation: one malformed measurement is dropped and counted, it does not
  invalidate the other items in the batch.
"""

from __future__ import annotations

import asyncio
import json
import random
import re
from dataclasses import dataclass, field
from typing import Any, Protocol

from pydantic import ValidationError

from backend.infrastructure.ai.model_usage import (
    UsagePersistenceError,
    model_call,
    raw_openai_usage,
)
from backend.infrastructure.ingestion.llm_extraction.config import ExtractionSettings
from backend.infrastructure.ingestion.llm_extraction.schemas import (
    ChunkExtraction,
    ControlObservationItem,
    MaterialItem,
    MeasurementItem,
)

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


class CompletionBackend(Protocol):
    async def complete(self, messages: list[dict[str, str]]) -> tuple[str, dict[str, Any]]: ...


@dataclass
class ParsedResponse:
    extraction: ChunkExtraction
    invalid_items: int = 0
    errors: list[str] = field(default_factory=list)


class OpenAICompatibleBackend:
    def __init__(
        self, settings: ExtractionSettings, *, usage_component: str = "structured_extraction",
        request_scoped_client: bool = False,
    ) -> None:
        if not settings.api_key:
            raise RuntimeError("EXTRACTION_API_KEY / OPENAI_API_KEY is not set")
        self._settings = settings
        self._usage_component = usage_component
        self._request_scoped_client = request_scoped_client
        self._client = None if request_scoped_client else self._new_client()

    def _new_client(self):
        from openai import AsyncOpenAI

        return AsyncOpenAI(
            api_key=self._settings.api_key,
            base_url=self._settings.base_url or None,
            timeout=self._settings.request_timeout_s,
            max_retries=0,  # retries are handled in ExtractionClient
        )

    async def complete(self, messages: list[dict[str, str]]) -> tuple[str, dict[str, Any]]:
        extra_body: dict[str, Any] = {}
        if self._settings.disable_thinking:
            extra_body["enable_thinking"] = False
        with model_call(
            self._usage_component,
            messages,
            model=self._settings.model,
            transport="openai_async_create_sdk_retries_disabled",
        ) as call:
            request = dict(
                model=self._settings.model,
                messages=messages,  # type: ignore[arg-type]
                temperature=self._settings.temperature,
                max_tokens=self._settings.max_output_tokens,
                response_format={"type": "json_object"},
                extra_body=extra_body or None,
            )
            if getattr(self, "_request_scoped_client", False):
                # GraphQueryTool.run_sync creates and closes a loop per query.
                # Close its connection pool in that same loop; never reuse an
                # AsyncOpenAI transport attached to an already-closed loop.
                async with self._new_client() as client:
                    response = await client.chat.completions.create(**request)
            else:
                response = await self._client.chat.completions.create(**request)
            call.observe(raw_openai_usage(response))
        choice = response.choices[0]
        content = choice.message.content or ""
        usage = response.usage
        return content, {
            "prompt_tokens": getattr(usage, "prompt_tokens", 0) or 0,
            "completion_tokens": getattr(usage, "completion_tokens", 0) or 0,
            # "length" means the reply was cut off at max_tokens: the JSON is incomplete
            # and re-sending the identical prompt will be cut off in exactly the same place.
            "finish_reason": getattr(choice, "finish_reason", "") or "",
        }


def parse_extraction(content: str) -> ParsedResponse:
    """Parse model output with item-level validation. Raises ValueError if not JSON."""
    text = _FENCE.sub("", content.strip())
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError(f"output is not valid JSON: {error}") from error
    if not isinstance(payload, dict):
        raise ValueError("output must be a JSON object with 'materials' and 'measurements'")
    if not all(isinstance(payload.get(name), list) for name in ("materials", "measurements")):
        raise ValueError("output must contain explicit 'materials' and 'measurements' arrays")
    if "controls" in payload and not isinstance(payload["controls"], list):
        raise ValueError("controls must be an array when present")

    result = ParsedResponse(extraction=ChunkExtraction())
    for raw in payload.get("materials") or []:
        try:
            result.extraction.materials.append(MaterialItem.model_validate(_coerce_material(raw)))
        except (ValidationError, TypeError, ValueError, OverflowError) as error:
            result.invalid_items += 1
            result.errors.append(f"material: {error}".splitlines()[0])
    for raw in payload.get("measurements") or []:
        try:
            result.extraction.measurements.append(
                MeasurementItem.model_validate(_coerce_measurement(raw))
            )
        except (ValidationError, TypeError, ValueError, OverflowError) as error:
            result.invalid_items += 1
            result.errors.append(f"measurement: {error}".splitlines()[0])
    for raw in payload.get("controls") or []:
        try:
            result.extraction.controls.append(
                ControlObservationItem.model_validate(_coerce_control(raw))
            )
        except (ValidationError, TypeError, ValueError, OverflowError) as error:
            result.invalid_items += 1
            result.errors.append(f"control: {error}".splitlines()[0])
    return result


def _coerce_material(raw: Any) -> dict[str, Any]:
    item = dict(raw)
    if item.get("dopants") is None:
        item["dopants"] = []
    if item.get("family_hint") is None:
        item["family_hint"] = "unknown"
    return {key: value for key, value in item.items() if key in MaterialItem.model_fields}


def _coerce_control(raw: Any) -> dict[str, Any]:
    item = dict(raw)
    if item.get("formula") is None:
        item["formula"] = None
    if item.get("evidence_quote") is None:
        item["evidence_quote"] = ""
    return {key: value for key, value in item.items() if key in ControlObservationItem.model_fields}


def _coerce_measurement(raw: Any) -> dict[str, Any]:
    item = dict(raw)
    conditions = dict(item.get("conditions") or {})
    item["conditions"] = {key: value for key, value in conditions.items() if key in _CONDITION_KEYS}
    for key in ("material_mention", "value_raw", "evidence_quote"):
        if item.get(key) is None:
            item[key] = ""
    if item.get("modality") not in {"text", "table", "caption", "figure"}:
        item["modality"] = "text"
    return {key: value for key, value in item.items() if key in MeasurementItem.model_fields}


_CONDITION_KEYS = {
    "current_density_mA_g",
    "c_rate",
    "voltage_low_V",
    "voltage_high_V",
    "cycle_number",
    "temperature_C",
    "raw",
}


async def call_json(
    backend: CompletionBackend,
    system_prompt: str,
    user_prompt: str,
    *,
    max_retries: int = 2,
    base_delay_s: float = 2.0,
    retry_feedback: str = "Return one valid JSON object only.",
) -> tuple[dict[str, Any], str, dict[str, int]]:
    """Generic JSON-object call; defaults preserve screening/figure retry behavior.

    ``max_retries=0`` makes exactly one backend call, including on transport errors,
    so a caller with its own repair loop owns every attempt and its feedback.
    """
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    usage_total = {"prompt_tokens": 0, "completion_tokens": 0}
    failures = 0
    while True:
        try:
            content, usage = await backend.complete(messages)
        except UsagePersistenceError:
            raise
        except Exception:
            failures += 1
            if max_retries == 0 or failures > max_retries + 2:
                raise
            await asyncio.sleep(base_delay_s * (2 ** (failures - 1)))
            continue
        for key in usage_total:
            usage_total[key] += int(usage.get(key, 0))
        try:
            payload = json.loads(_FENCE.sub("", content.strip()))
            if isinstance(payload, dict):
                return payload, content, usage_total
        except json.JSONDecodeError:
            pass
        failures += 1
        if failures > max_retries:
            return {}, content, usage_total
        messages = [
            *messages,
            {"role": "assistant", "content": content},
            {"role": "user", "content": retry_feedback},
        ]


@dataclass
class CallResult:
    parsed: ParsedResponse
    content: str
    usage: dict[str, int]
    attempts: int


class CacheMissError(RuntimeError):
    """An offline replay needs a response that is absent or corrupt in the cache."""


class CacheOnlyClient:
    """Fail immediately when the runner cannot serve a batch from its response cache.

    The runner performs cache lookup before calling ``extract``. Keeping this separate
    from the retrying client guarantees that an offline replay cannot construct a network
    backend, retry, sleep, or require an API key.
    """

    async def extract(self, system_prompt: str, user_prompt: str) -> CallResult:
        raise CacheMissError(
            "response missing or invalid in cache; offline replay makes no API call"
        )


class ExtractionClient:
    def __init__(
        self, backend: CompletionBackend, *, max_retries: int = 2, base_delay_s: float = 2.0
    ) -> None:
        self._backend = backend
        self._max_retries = max_retries
        self._base_delay_s = base_delay_s

    async def extract(self, system_prompt: str, user_prompt: str) -> CallResult:
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        usage_total = {"prompt_tokens": 0, "completion_tokens": 0}
        transport_failures = 0
        format_failures = 0
        attempts = 0
        while True:
            attempts += 1
            try:
                content, usage = await self._backend.complete(messages)
            except UsagePersistenceError:
                raise
            except Exception:
                transport_failures += 1
                if transport_failures > self._max_retries + 2:
                    raise
                delay = (
                    self._base_delay_s
                    * (2 ** (transport_failures - 1))
                    * (1 + random.random() * 0.25)
                )
                await asyncio.sleep(delay)
                continue
            for key in usage_total:
                usage_total[key] += int(usage.get(key, 0))
            if usage.get("finish_reason") == "length":
                # A token-limited reply can close its JSON object while still omitting
                # later records. Provider completion status takes precedence over syntax.
                return CallResult(
                    ParsedResponse(
                        ChunkExtraction(),
                        errors=[
                            "output truncated at max_tokens (finish_reason=length): raise "
                            "EXTRACTION_MAX_OUTPUT_TOKENS or lower EXTRACTION_BATCH_CHARS"
                        ],
                    ),
                    content,
                    usage_total,
                    attempts,
                )
            try:
                parsed = parse_extraction(content)
            except ValueError as error:
                format_failures += 1
                if format_failures > self._max_retries:
                    return CallResult(
                        ParsedResponse(ChunkExtraction(), errors=[str(error)]),
                        content,
                        usage_total,
                        attempts,
                    )
                messages = [
                    *messages,
                    {"role": "assistant", "content": content},
                    {
                        "role": "user",
                        "content": f"Your output could not be parsed ({error}). "
                        "Return the corrected JSON object only.",
                    },
                ]
                continue
            return CallResult(parsed, content, usage_total, attempts)
