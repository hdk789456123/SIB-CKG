"""Two-stage screening of registry entries (plan v2, R1).

1. Rules decide the obvious cases at zero cost: explicit review statements and papers
   with no sodium signal at all.
2. The LLM classifies the rest from title + first-page text (cached, bounded concurrency).

Labels: cathode_research | cathode_computational | review | off_topic | uncertain.
Only ``cathode_research`` (and optionally ``cathode_computational``) feed the performance
database; reviews still enter the RAG corpus.
"""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from backend.infrastructure.ingestion.corpus.registry import RegistryEntry
from backend.infrastructure.ingestion.llm_extraction.cache import ResponseCache, cache_key
from backend.infrastructure.ingestion.llm_extraction.client import CompletionBackend, call_json

PROMPT_PATH = Path(__file__).resolve().parents[1] / "llm_extraction" / "prompts" / "screen_v1.md"
PROMPT_VERSION = "screen_v1"
LABELS = {"cathode_research", "cathode_computational", "review", "off_topic", "uncertain"}
FAMILIES = {"layered_oxide", "polyanion", "pba", "other", "unknown"}

_REVIEW_TITLE = re.compile(
    r"\b(review|perspective|progress (?:in|on|of)|recent (?:advances|developments)|roadmap|"
    r"challenges and (?:opportunities|prospects)|overview)\b",
    re.IGNORECASE,
)
_REVIEW_TEXT = re.compile(
    r"\b(?:in this|this) (?:mini-?|critical |comprehensive )?review\b|\bmeant to review\b|"
    r"\bherein,?\s+we\s+(?:summarize|review)\b",
    re.IGNORECASE,
)
_SODIUM = re.compile(r"\bsodium\b|\bNa[-\s]?ion\b|\bNa\+|\bSIBs?\b|\bNIBs?\b|\bNa\d", re.IGNORECASE)


@dataclass
class ScreenStats:
    rule_review: int = 0
    rule_off_topic: int = 0
    llm_calls: int = 0
    cache_hits: int = 0
    failed: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    errors: list[str] = field(default_factory=list)


def rule_screen(entry: RegistryEntry) -> tuple[str, str] | None:
    """Only the highest-precision rule decides without the LLM: an explicit review title.

    Body-text and "no sodium keyword" rules were tried and dropped: first-page text often
    contains journal side-bars or garbled symbols, which produced false reviews and false
    off-topic labels. A wrongly excluded paper never comes back, so precision wins here.
    """
    if _REVIEW_TITLE.search(entry.title or ""):
        return "review", "rule: review wording in title"
    return None


def build_screen_prompt(entry: RegistryEntry) -> str:
    return f"TITLE: {entry.title}\n\nFIRST PAGE:\n{(entry.first_text or '')[:2500]}"


def apply_llm_payload(entry: RegistryEntry, payload: dict[str, object], source: str) -> bool:
    label = str(payload.get("label", "")).strip()
    if label not in LABELS:
        return False
    family = str(payload.get("family", "unknown")).strip()
    try:
        confidence = float(payload.get("confidence", 0.0))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        confidence = 0.0
    entry.screen_label = label
    entry.screen_family = family if family in FAMILIES else "unknown"
    entry.screen_confidence = round(max(0.0, min(1.0, confidence)), 3)
    entry.screen_reason = str(payload.get("reason", ""))[:300]
    entry.screen_source = source
    return True


async def screen_entries(
    entries: list[RegistryEntry],
    backend: CompletionBackend | None,
    *,
    model: str,
    cache: ResponseCache | None = None,
    concurrency: int = 8,
    use_llm: bool = True,
) -> ScreenStats:
    stats = ScreenStats()
    system_prompt = PROMPT_PATH.read_text(encoding="utf-8")
    semaphore = asyncio.Semaphore(max(1, concurrency))
    source = f"llm:{model}:{PROMPT_VERSION}"

    async def _screen(entry: RegistryEntry) -> None:
        ruled = rule_screen(entry)
        if ruled is not None:
            entry.screen_label, entry.screen_reason = ruled
            entry.screen_family, entry.screen_confidence, entry.screen_source = "unknown", 1.0, "rule"
            if ruled[0] == "review":
                stats.rule_review += 1
            else:
                stats.rule_off_topic += 1
            return
        if not use_llm or backend is None:
            return
        user_prompt = build_screen_prompt(entry)
        key = cache_key(model, PROMPT_VERSION, system_prompt, user_prompt)
        cached = cache.get(key) if cache else None
        if cached is not None:
            stats.cache_hits += 1
            if apply_llm_payload(entry, json.loads(cached[0]), source):
                return
        async with semaphore:
            try:
                payload, content, usage = await call_json(backend, system_prompt, user_prompt)
            except Exception as error:  # noqa: BLE001 - one failure must not stop the batch
                stats.failed += 1
                stats.errors.append(f"{entry.paper_id}: {type(error).__name__}")
                return
        stats.llm_calls += 1
        stats.prompt_tokens += usage.get("prompt_tokens", 0)
        stats.completion_tokens += usage.get("completion_tokens", 0)
        if apply_llm_payload(entry, payload, source):
            if cache is not None:
                cache.put(key, content, usage, model=model, prompt_version=PROMPT_VERSION)
        else:
            stats.failed += 1
            stats.errors.append(f"{entry.paper_id}: invalid label {payload.get('label')!r}")

    await asyncio.gather(*(_screen(entry) for entry in entries))
    return stats
