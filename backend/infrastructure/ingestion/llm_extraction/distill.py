"""Training-data construction for distilling the extractor into a small model (plan v2, R7).

Teacher outputs are read from the response cache (no new API calls). Examples remain
candidate data: numeric grounding and conservative material source location do not assess
material, dopant or condition claims. Native empty outputs are sampled separately from
outputs whose measurements all failed grounding.

Leakage guard: gold papers (dev and test), including every registry alias of the same
PDF SHA256, are excluded. Paper ids remain a fallback when a hash is unavailable.
``assert_no_gold_leak`` re-checks the final examples; it is a hard error, not a warning.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

from backend.infrastructure.ingestion.llm_extraction.cache import cache_key
from backend.infrastructure.ingestion.llm_extraction.client import parse_extraction
from backend.infrastructure.ingestion.llm_extraction.config import ExtractionSettings
from backend.infrastructure.ingestion.llm_extraction.grounding import (
    exact_quote_chunk_ids,
    ground_value,
)
from backend.infrastructure.ingestion.llm_extraction.router import pack_batches, route_paper
from backend.infrastructure.ingestion.llm_extraction.runner import (
    PaperInput,
    build_user_prompt,
    load_prompt,
)
from backend.infrastructure.ingestion.llm_extraction.schemas import (
    CANONICAL_UNITS,
    ChunkExtraction,
    Conditions,
    ControlObservationItem,
    MaterialItem,
    MeasurementItem,
)
from backend.infrastructure.ingestion.text_normalization import normalize_scientific_text

POLICY_VERSION = "r7_source_candidate_v2"
_DEFAULT_MODALITIES = frozenset({"text", "table", "caption"})


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


class _TeacherJSONError(ValueError):
    pass


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise _TeacherJSONError(f"duplicate teacher JSON key: {key}")
        result[key] = value
    return result


def _finite_json_float(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise _TeacherJSONError("non-finite teacher JSON number")
    return value


def _reject_json_constant(text: str) -> Any:
    raise _TeacherJSONError(f"non-finite teacher JSON constant: {text}")


def _validate_teacher_json(content: str) -> None:
    # Match the existing parser's optional markdown fence, while refusing ambiguous
    # objects before its ordinary json.loads could silently discard duplicate keys.
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", content.strip(), flags=re.IGNORECASE)
    payload = json.loads(text, object_pairs_hook=_unique_json_object, parse_float=_finite_json_float,
                         parse_constant=_reject_json_constant)
    # Check raw scalar types before Pydantic can coerce bool/string into float/int.
    if not isinstance(payload, dict) or not isinstance(payload.get("measurements"), list):
        return  # Structural validation and its counters belong to parse_extraction.
    if set(payload) - {"materials", "measurements", "controls"}:
        raise _TeacherJSONError("unknown teacher output fields")
    for collection, schema in (("materials", MaterialItem), ("measurements", MeasurementItem),
                               ("controls", ControlObservationItem)):
        items = payload.get(collection, [])
        if not isinstance(items, list):
            raise _TeacherJSONError(f"teacher {collection} must be an array")
        for item in items:
            if not isinstance(item, dict) or set(item) - set(schema.model_fields):
                raise _TeacherJSONError(f"teacher {collection} item must be an object with known fields")
    for item in payload["measurements"]:
        if "value" in item and type(item["value"]) not in {int, float}:
            raise _TeacherJSONError("teacher measurement value must be a JSON number")
        if "conditions" not in item:
            continue
        conditions = item["conditions"]
        if not isinstance(conditions, dict):
            raise _TeacherJSONError("teacher conditions must be an object when present")
        if set(conditions) - set(Conditions.model_fields):
            raise _TeacherJSONError("unknown teacher condition fields")
        for field_name in ("current_density_mA_g", "c_rate", "voltage_low_V", "voltage_high_V", "temperature_C"):
            value = conditions.get(field_name)
            if value is not None and type(value) not in {int, float}:
                raise _TeacherJSONError(f"teacher {field_name} must be a JSON number or null")
        cycle_number = conditions.get("cycle_number")
        if cycle_number is not None and (
            not (type(cycle_number) is int
                 or (type(cycle_number) is float and math.isfinite(cycle_number) and cycle_number.is_integer()))
            or cycle_number < 0
        ):
            raise _TeacherJSONError("teacher cycle_number must be a nonnegative JSON integer value or null")


def _normalized_sha(value: Any) -> str:
    return str(value or "").strip().lower()


def _whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


class GoldLeakError(RuntimeError):
    pass


class ResponseReader(Protocol):
    def get(self, key: str) -> tuple[str, dict[str, Any]] | None: ...


@dataclass
class DistillStats:
    papers: int = 0
    batches_seen: int = 0
    batches_missing_in_cache: int = 0
    batches_invalid_cache: int = 0
    batches_invalid_teacher: int = 0
    teacher_invalid_items: int = 0
    teacher_errors: int = 0
    batches_rejected_controls: int = 0
    batches_rejected_material_source: int = 0
    materials_rejected_source: int = 0
    batches_filtered_empty: int = 0
    batches_native_empty: int = 0
    native_empty_kept: int = 0
    batches_kept: int = 0
    items_kept: int = 0
    items_dropped_ungrounded: int = 0
    items_dropped_unit_mismatch: int = 0
    excluded_gold_papers: int = 0
    excluded_gold_aliases: int = 0
    skipped_empty: int = 0
    paper_ids: set[str] = field(default_factory=set)


def _gold_hashes(gold_paper_ids: set[str], paper_sha256: Mapping[str, str]) -> set[str]:
    return {sha for paper_id in gold_paper_ids if (sha := _normalized_sha(paper_sha256.get(paper_id)))}


def assert_no_gold_leak(
    examples: Iterable[dict], gold_paper_ids: set[str], *, paper_sha256: Mapping[str, str] | None = None
) -> None:
    hashes = paper_sha256 or {}
    gold_hashes = _gold_hashes(gold_paper_ids, hashes)
    leaked = sorted({
        example["paper_id"] for example in examples
        if example["paper_id"] in gold_paper_ids
        or _normalized_sha(hashes.get(example["paper_id"])) in gold_hashes
        or _normalized_sha(example.get("source_sha256")) in gold_hashes
        or _normalized_sha((example.get("provenance") or {}).get("source_sha256")) in gold_hashes
    })
    if leaked:
        raise GoldLeakError(f"gold-standard papers present in training data: {leaked}")


def build_sft_examples(
    papers: list[PaperInput],
    settings: ExtractionSettings,
    cache: ResponseReader,
    *,
    gold_paper_ids: set[str],
    paper_sha256: Mapping[str, str] | None = None,
    keep_empty_ratio: float = 0.1,
    replay_snapshots: Mapping[str, Mapping[str, Any]] | None = None,
) -> tuple[list[dict], DistillStats]:
    if not math.isfinite(keep_empty_ratio) or not 0 <= keep_empty_ratio <= 1:
        raise ValueError("keep_empty_ratio must be between 0 and 1")
    system_prompt = load_prompt(settings.prompt_version)
    stats = DistillStats()
    examples: list[dict] = []
    empty_budget = 0.0
    hashes = paper_sha256 or {}
    gold_hashes = _gold_hashes(gold_paper_ids, hashes)
    for paper in papers:
        source_sha256 = _normalized_sha(hashes.get(paper.paper_id))
        if paper.paper_id in gold_paper_ids or source_sha256 in gold_hashes:
            stats.excluded_gold_papers += 1
            stats.excluded_gold_aliases += paper.paper_id not in gold_paper_ids
            continue
        stats.papers += 1
        routing = route_paper(paper.paper_id, paper.markdown, title=paper.title)
        budget = settings.batch_char_budget
        modalities = _DEFAULT_MODALITIES
        snapshot = None
        if replay_snapshots is not None:
            snapshot = replay_snapshots.get(paper.paper_id)
            if not isinstance(snapshot, Mapping) or snapshot.get("paper_id") != paper.paper_id:
                raise ValueError(f"missing or mismatched replay snapshot for {paper.paper_id}")
            config = snapshot.get("replay_config")
            if not isinstance(config, Mapping) or any(
                config.get(key) != getattr(settings, key) for key in ("model", "prompt_version")
            ):
                raise ValueError(f"replay model/prompt mismatch for {paper.paper_id}")
            budget = config.get("batch_char_budget")
            raw_modalities = config.get("modalities")
            if type(budget) is not int or budget <= 0:
                raise ValueError(f"invalid replay batch_char_budget for {paper.paper_id}")
            if (not isinstance(raw_modalities, list) or not raw_modalities
                    or any(not isinstance(value, str) or value not in {"text", "table", "caption", "figure"}
                           for value in raw_modalities)
                    or len(set(raw_modalities)) != len(raw_modalities)):
                raise ValueError(f"invalid replay modalities for {paper.paper_id}")
            modalities = frozenset(raw_modalities)
            if snapshot.get("title") != paper.title or snapshot.get("system_prompt_sha256") != _sha256_text(system_prompt):
                raise ValueError(f"replay title/system prompt mismatch for {paper.paper_id}")
        batches = pack_batches(paper.paper_id, [chunk for chunk in routing.chunks if chunk.modality in modalities],
                               char_budget=budget)
        user_prompts = [build_user_prompt(routing.context, batch) for batch in batches]
        keys = [cache_key(settings.model, settings.prompt_version, system_prompt, prompt) for prompt in user_prompts]
        if snapshot is not None and snapshot.get("cache_keys") != keys:
            raise ValueError(f"replay cache_keys mismatch for {paper.paper_id}")
        for batch, user_prompt, key in zip(batches, user_prompts, keys, strict=True):
            stats.batches_seen += 1
            try:
                cached = cache.get(key)
            except (ValueError, TypeError):
                stats.batches_invalid_cache += 1
                continue
            if cached is None:
                stats.batches_missing_in_cache += 1
                continue
            if (not isinstance(cached, tuple) or len(cached) != 2 or not isinstance(cached[0], str)
                    or not isinstance(cached[1], Mapping) or cached[1].get("finish_reason") == "length"):
                stats.batches_invalid_cache += 1
                continue
            try:
                _validate_teacher_json(cached[0])
            except _TeacherJSONError:
                stats.batches_invalid_teacher += 1
                stats.teacher_errors += 1
                continue
            except ValueError:
                stats.batches_invalid_cache += 1
                continue
            try:
                parsed = parse_extraction(cached[0])
            except ValueError:
                stats.batches_invalid_cache += 1
                continue
            if parsed.invalid_items or parsed.errors:
                stats.batches_invalid_teacher += 1
                stats.teacher_invalid_items += parsed.invalid_items
                stats.teacher_errors += len(parsed.errors)
                continue
            extraction = parsed.extraction
            try:
                # Pydantic also accepts numeric strings such as "NaN"; validate the
                # parsed contract as well as the raw JSON before any target is kept.
                _canonical_json(extraction.model_dump(mode="json"))
            except ValueError:
                stats.batches_invalid_teacher += 1
                stats.teacher_errors += 1
                continue
            if extraction.controls:
                stats.batches_rejected_controls += 1
                continue
            invalid_materials = 0
            for item in extraction.materials:
                matches = exact_quote_chunk_ids(item.evidence_quote, batch.chunks)
                source = next((chunk for chunk in batch.chunks if len(matches) == 1 and chunk.chunk_id == matches[0]), None)
                # This locates the candidate's literal label; it does not validate its
                # formula, dopants, synthesis or other semantic claims.
                mention = _whitespace(item.mention)
                source_text = _whitespace(normalize_scientific_text(source.text)) if source else ""
                # Token boundaries prevent Na matching Nanosheets and NMCP matching
                # NMCP-extra. The label itself keeps its exact case and punctuation.
                if source is None or not mention or not re.search(r"(?<![\w-])" + re.escape(mention) + r"(?![\w-])", source_text):
                    invalid_materials += 1
            if invalid_materials:
                stats.batches_rejected_material_source += 1
                stats.materials_rejected_source += invalid_materials
                continue
            native_empty = not extraction.measurements and not extraction.materials
            stats.batches_native_empty += native_empty
            kept = ChunkExtraction(materials=list(extraction.materials))
            for item in extraction.measurements:
                if item.unit != CANONICAL_UNITS[item.property]:
                    stats.items_dropped_unit_mismatch += 1
                    continue  # Candidate data never guesses a unit conversion.
                status = ground_value(item.value, item.evidence_quote, batch.chunks).status
                if status == "pass":
                    kept.measurements.append(item)
                    stats.items_kept += 1
                else:
                    stats.items_dropped_ungrounded += 1
            if not kept.measurements and not kept.materials:
                if not native_empty:
                    stats.batches_filtered_empty += 1
                    continue  # Failed extraction must never teach a true-empty target.
                empty_budget += keep_empty_ratio
                if empty_budget + 1e-12 < 1.0:
                    stats.skipped_empty += 1
                    continue
                empty_budget -= 1.0
                stats.native_empty_kept += 1
            target = json.dumps(kept.model_dump(mode="json"), ensure_ascii=False, allow_nan=False)
            provenance = {
                "paper_id": paper.paper_id, "source_sha256": source_sha256, "batch_id": batch.batch_id,
                "input_chunk_ids": [chunk.chunk_id for chunk in batch.chunks],
                "chunks": [{"index": chunk.index, "modality": chunk.modality,
                            "text_sha256": _sha256_text(chunk.text)} for chunk in batch.chunks],
                "source_markdown_text_sha256": _sha256_text(paper.markdown),
                "cache_key": key, "cache_response_sha256": _sha256_text(cached[0]),
                "system_prompt_sha256": _sha256_text(system_prompt),
                "user_prompt_sha256": _sha256_text(user_prompt), "target_sha256": _sha256_text(target),
                "policy_version": POLICY_VERSION, "claim_support": "not_assessed",
                "artifact_status": "candidate_only",
                "replay_source": "input_snapshot" if snapshot is not None else "global_settings",
                "replay_config": {"model": settings.model, "prompt_version": settings.prompt_version,
                                  "batch_char_budget": budget, "modalities": sorted(modalities)},
            }
            examples.append(
                {
                    "paper_id": paper.paper_id,
                    "source_sha256": source_sha256,
                    "batch_id": batch.batch_id,
                    "example_id": _sha256_text(_canonical_json(provenance)),
                    "provenance": provenance,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                        {"role": "assistant", "content": target},
                    ],
                }
            )
            stats.batches_kept += 1
            stats.paper_ids.add(paper.paper_id)
    assert_no_gold_leak(examples, gold_paper_ids, paper_sha256=hashes)
    return examples, stats


def split_by_paper(examples: list[dict], *, val_fraction: float = 0.05, seed: int = 0) -> tuple[list[dict], list[dict]]:
    """Keep connected paper ids and normalized PDF hashes in the same split.

    A missing hash on one batch must not split that paper from its other batches;
    aliases and multiple hashes attached to one paper transitively stay together.
    """
    import random

    if not 0 < val_fraction < 1:
        raise ValueError("val_fraction must be between 0 and 1")
    parents: dict[tuple[str, str], tuple[str, str]] = {}

    def find(node: tuple[str, str]) -> tuple[str, str]:
        parents.setdefault(node, node)
        while parents[node] != node:
            parents[node] = parents[parents[node]]
            node = parents[node]
        return node

    for example in examples:
        paper = find(("paper", example["paper_id"]))
        sha = _normalized_sha(example.get("source_sha256"))
        if sha:
            roots = sorted((paper, find(("sha", sha))))
            parents[roots[1]] = roots[0]
    groups = sorted({find(("paper", example["paper_id"])) for example in examples})
    random.Random(seed).shuffle(groups)
    n_val = max(1, round(len(groups) * val_fraction)) if len(groups) > 1 else 0
    val_groups = set(groups[:n_val])
    return (
        [e for e in examples if find(("paper", e["paper_id"])) not in val_groups],
        [e for e in examples if find(("paper", e["paper_id"])) in val_groups],
    )
