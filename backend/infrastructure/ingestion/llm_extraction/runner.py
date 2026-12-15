"""Orchestrate routing -> LLM extraction -> grounding -> normalization for many papers
(plan v2, R2), with caching, bounded concurrency, a cost ledger and a run manifest."""

from __future__ import annotations

import asyncio
import json
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from backend.infrastructure.eval.matching import condition_matches, normalize_mention
from backend.infrastructure.graph.formula import parse_formula
from backend.infrastructure.ingestion.llm_extraction.cache import ResponseCache, cache_key
from backend.infrastructure.ingestion.llm_extraction.client import (
    ExtractionClient,
    ParsedResponse,
    parse_extraction,
)
from backend.infrastructure.ingestion.llm_extraction.config import ExtractionSettings
from backend.infrastructure.ingestion.llm_extraction.grounding import (
    exact_quote_chunk_ids,
    ground_value,
)
from backend.infrastructure.ingestion.llm_extraction.normalize import (
    normalize_current_density,
    normalize_value,
    plausibility,
)
from backend.infrastructure.ingestion.llm_extraction.provenance import observation_id, sample_key
from backend.infrastructure.ingestion.llm_extraction.router import (
    Batch,
    PaperContext,
    pack_batches,
    route_paper,
)
from backend.infrastructure.ingestion.llm_extraction.schemas import (
    CONDITION_FIELDS,
    ChunkExtraction,
    ControlObservationRecord,
    MaterialObservationRecord,
    MaterialRecord,
    MeasurementRecord,
)

POSTPROCESS_VERSION = "r2_integrity_v1"
PROMPT_DIR = Path(__file__).parent / "prompts"


def load_prompt(version: str) -> str:
    return (PROMPT_DIR / f"{version}.md").read_text(encoding="utf-8")


def build_user_prompt(context: PaperContext, batch: Batch) -> str:
    return f"PAPER CONTEXT (for resolving sample labels only; do not extract from it):\n{context.render()}\n\nINPUT:\n{batch.text}"


@dataclass
class PaperInput:
    paper_id: str
    markdown: str
    title: str = ""


@dataclass
class RunStats:
    papers: int = 0
    batches: int = 0
    cache_hits: int = 0
    cache_misses: int = 0
    cache_invalid: int = 0
    api_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    invalid_items: int = 0
    body_chars: int = 0
    routed_chars: int = 0
    measurements_raw: int = 0
    measurements_kept: int = 0
    duplicates_removed: int = 0
    grounding: Counter[str] = field(default_factory=Counter)
    implausible: int = 0
    errors: list[str] = field(default_factory=list)
    failed_batches: int = 0
    failed_papers: list[dict[str, str]] = field(default_factory=list)

    def as_dict(self, settings: ExtractionSettings) -> dict[str, Any]:
        cost = (
            self.prompt_tokens * settings.price_input_per_mtok
            + self.completion_tokens * settings.price_output_per_mtok
        ) / 1e6
        return {
            "postprocess_version": POSTPROCESS_VERSION,
            "papers": self.papers,
            "batches": self.batches,
            "api_calls": self.api_calls,
            "cache_hits": self.cache_hits,
            "cache_misses": self.cache_misses,
            "cache_invalid": self.cache_invalid,
            "cache_hit_rate": round(self.cache_hits / self.batches, 4) if self.batches else 0.0,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "cost_cny": round(cost, 4),
            "routed_ratio": round(self.routed_chars / self.body_chars, 4) if self.body_chars else 0.0,
            "measurements_raw": self.measurements_raw,
            "duplicates_removed": self.duplicates_removed,
            "measurements_kept": self.measurements_kept,
            "grounding": dict(self.grounding),
            "implausible": self.implausible,
            "invalid_items": self.invalid_items,
            "errors_sample": self.errors[:20],
            "failed_papers": self.failed_papers,
            "failed_batches": self.failed_batches,
            "papers_failed": len(self.failed_papers),
        }


@dataclass
class PaperResult:
    paper_id: str
    measurements: list[MeasurementRecord]
    materials: list[MaterialRecord]
    material_observations: list[MaterialObservationRecord] = field(default_factory=list)
    control_observations: list[ControlObservationRecord] = field(default_factory=list)


def _source_match_status(quote: str, matches: list[str]) -> str:
    if not quote.strip():
        return "empty_quote"
    if len(matches) == 1:
        return "unique_exact"
    if len(matches) > 1:
        return "ambiguous_exact"
    return "not_found"


class ExtractionRunner:
    def __init__(
        self,
        client: ExtractionClient,
        settings: ExtractionSettings,
        *,
        cache: ResponseCache | None = None,
        run_id: str = "",
        modalities: frozenset[str] = frozenset({"text", "table", "caption"}),
    ) -> None:
        self._client = client
        self._settings = settings
        self._cache = cache
        self._run_id = run_id
        self._modalities = modalities
        self._system_prompt = load_prompt(settings.prompt_version)
        self._semaphore = asyncio.Semaphore(max(1, settings.concurrency))
        self.stats = RunStats()

    @property
    def source_tag(self) -> str:
        return f"llm:{self._settings.model}:{self._settings.prompt_version}"

    def _mark_paper_failed(self, paper_id: str, error: str) -> None:
        # Several batches from one paper may fail concurrently. One manifest entry is
        # enough to requeue it; successful batches stay cached for the next attempt.
        if not any(failure["paper_id"] == paper_id for failure in self.stats.failed_papers):
            self.stats.failed_papers.append({"paper_id": paper_id, "error": error})

    def _record_parsed(self, parsed: ParsedResponse, batch: Batch) -> bool:
        self.stats.invalid_items += parsed.invalid_items
        self.stats.errors.extend(parsed.errors)
        invalid_empty = bool(parsed.errors) and not (
            parsed.extraction.materials or parsed.extraction.measurements or parsed.extraction.controls
        )
        if invalid_empty:
            self.stats.failed_batches += 1
            self._mark_paper_failed(
                batch.paper_id, f"{batch.paper_id} chunk {batch.chunks[0].index}: {'; '.join(parsed.errors)}"
            )
        return invalid_empty

    async def _call(self, context: PaperContext, batch: Batch) -> ChunkExtraction:
        user_prompt = build_user_prompt(context, batch)
        key = cache_key(self._settings.model, self._settings.prompt_version, self._system_prompt, user_prompt)
        self.stats.batches += 1
        if self._cache is not None:
            cache_lookup_failed = False
            try:
                cached = self._cache.get(key)
            except ValueError:
                self.stats.cache_invalid += 1
                cache_lookup_failed = True
                cached = None
            if cached is not None:
                try:
                    parsed = parse_extraction(cached[0])
                except ValueError:
                    self.stats.cache_invalid += 1
                    pass  # corrupted entry: fall through and call again
                else:
                    if self._record_parsed(parsed, batch):
                        self.stats.cache_invalid += 1
                    else:
                        self.stats.cache_hits += 1
                    return parsed.extraction
            elif not cache_lookup_failed:
                self.stats.cache_misses += 1
        async with self._semaphore:
            try:
                result = await self._client.extract(self._system_prompt, user_prompt)
            except Exception as error:  # exhausted retries on one batch must not lose the paper
                message = f"{batch.paper_id} chunk {batch.chunks[0].index}: {type(error).__name__}: {error}"
                self.stats.errors.append(message)
                self.stats.failed_batches += 1
                self._mark_paper_failed(batch.paper_id, message)
                return ChunkExtraction()
        self.stats.api_calls += 1
        self.stats.prompt_tokens += result.usage.get("prompt_tokens", 0)
        self.stats.completion_tokens += result.usage.get("completion_tokens", 0)
        invalid_empty = self._record_parsed(result.parsed, batch)
        if self._cache is not None and result.content and not invalid_empty:
            self._cache.put(
                key,
                result.content,
                result.usage,
                model=self._settings.model,
                prompt_version=self._settings.prompt_version,
            )
        return result.parsed.extraction

    async def extract_paper(self, paper: PaperInput) -> PaperResult:
        routing = route_paper(paper.paper_id, paper.markdown, title=paper.title)
        chunks = [chunk for chunk in routing.chunks if chunk.modality in self._modalities]
        self.stats.papers += 1
        self.stats.body_chars += routing.body_chars
        self.stats.routed_chars += sum(len(chunk.text) for chunk in chunks)
        batches = pack_batches(paper.paper_id, chunks, char_budget=self._settings.batch_char_budget)
        outputs = await asyncio.gather(*(self._call(routing.context, batch) for batch in batches))

        candidates_by_mention: dict[str, list[str]] = {}
        materials: list[MaterialRecord] = []
        material_observations: list[MaterialObservationRecord] = []
        control_observations: list[ControlObservationRecord] = []
        for batch, extraction in zip(batches, outputs, strict=True):
            for item in extraction.materials:
                if item.formula:
                    candidates_by_mention.setdefault(normalize_mention(item.mention), []).append(item.formula)
                materials.append(
                    MaterialRecord(
                        paper_id=paper.paper_id,
                        mention=item.mention,
                        formula=item.formula,
                        family=item.family_hint,
                        structure_type=item.structure_type,
                        dopants=";".join(item.dopants),
                        synthesis_method=item.synthesis_method,
                        evidence_quote=item.evidence_quote,
                        source=self.source_tag,
                    )
                )
            for item_index, item in enumerate(extraction.materials):
                matches = exact_quote_chunk_ids(item.evidence_quote, batch.chunks)
                match_status = _source_match_status(item.evidence_quote, matches)
                source_modality = next((chunk.modality for chunk in batch.chunks if chunk.chunk_id == matches[0]), None) if len(matches) == 1 else None
                material_observations.append(
                    MaterialObservationRecord(
                        observation_id=observation_id(paper.paper_id, batch.batch_id, "material", item_index, item.model_dump()),
                        paper_id=paper.paper_id,
                        sample_key=sample_key(paper.paper_id, item.mention),
                        mention=item.mention,
                        formula=item.formula,
                        family=item.family_hint,
                        structure_type=item.structure_type,
                        proposed_dopants=item.dopants,
                        synthesis_method=item.synthesis_method,
                        evidence_quote=item.evidence_quote,
                        source_match_status=match_status,
                        source_chunk_id=matches[0] if len(matches) == 1 else None,
                        source_modality=source_modality,
                        candidate_chunk_ids=matches,
                        input_chunk_ids=[chunk.chunk_id for chunk in batch.chunks],
                        claim_status="candidate_only",
                        dopant_support_status="not_assessed",
                        source=self.source_tag,
                        extraction_run_id=self._run_id,
                    )
                )
            for item_index, item in enumerate(extraction.controls):
                matches = exact_quote_chunk_ids(item.evidence_quote, batch.chunks)
                match_status = _source_match_status(item.evidence_quote, matches)
                source_modality = next((chunk.modality for chunk in batch.chunks if chunk.chunk_id == matches[0]), None) if len(matches) == 1 else None
                control_observations.append(
                    ControlObservationRecord(
                        observation_id=observation_id(paper.paper_id, batch.batch_id, "control", item_index, item.model_dump()),
                        paper_id=paper.paper_id,
                        sample_key=sample_key(paper.paper_id, item.mention),
                        mention=item.mention,
                        formula=item.formula,
                        control_type=item.control_type,
                        evidence_quote=item.evidence_quote,
                        source_match_status=match_status,
                        source_chunk_id=matches[0] if len(matches) == 1 else None,
                        source_modality=source_modality,
                        candidate_chunk_ids=matches,
                        input_chunk_ids=[chunk.chunk_id for chunk in batch.chunks],
                        claim_status="candidate_only",
                        control_support_status="not_assessed",
                        source=self.source_tag,
                        extraction_run_id=self._run_id,
                    )
                )
        # Abbreviations found by the router come last: MinerU sometimes garbles the
        # defining formula (e.g. "Mg0.2Mn0.802"), while the model reads it in context.
        for short, full in routing.context.abbreviations.items():
            candidates_by_mention.setdefault(normalize_mention(short), []).append(full)
        formula_by_mention = {
            mention: chosen
            for mention, candidates in candidates_by_mention.items()
            if (chosen := choose_formula(candidates)) is not None
        }
        materials = merge_materials(materials, formula_by_mention)

        measurements: list[MeasurementRecord] = []
        for batch, extraction in zip(batches, outputs, strict=True):
            for item in extraction.measurements:
                self.stats.measurements_raw += 1
                value, unit = normalize_value(item.property, item.value, item.unit)
                grounding = ground_value(item.value, item.evidence_quote, batch.chunks)
                if grounding.status != "pass" and value != item.value:
                    # The quote may state the converted value; re-check with it.
                    alternative = ground_value(value, item.evidence_quote, batch.chunks)
                    if alternative.status == "pass":
                        grounding = alternative
                self.stats.grounding[grounding.status] += 1
                conditions = item.conditions
                formula = formula_by_mention.get(normalize_mention(item.material_mention))
                if formula is None and parse_formula(item.material_mention) is not None:
                    formula = item.material_mention
                record = MeasurementRecord(
                    paper_id=paper.paper_id,
                    material_mention=item.material_mention,
                    formula=formula,
                    property=item.property,
                    value=value,
                    unit=unit,
                    value_raw=item.value_raw,
                    current_density_mA_g=normalize_current_density(conditions.current_density_mA_g, conditions.raw),
                    c_rate=conditions.c_rate,
                    voltage_low_V=conditions.voltage_low_V,
                    voltage_high_V=conditions.voltage_high_V,
                    cycle_number=conditions.cycle_number,
                    temperature_C=conditions.temperature_C,
                    modality=grounding.chunk.modality if grounding.chunk else item.modality,
                    evidence_quote=item.evidence_quote,
                    source=self.source_tag,
                    grounding_status=grounding.status,
                    grounding_similarity=grounding.similarity,
                    plausibility=plausibility(item.property, value, unit),
                    chunk_id=grounding.chunk.chunk_id if grounding.chunk else "",
                    extraction_run_id=self._run_id,
                )
                if record.plausibility:
                    self.stats.implausible += 1
                measurements.append(record)
        measurements, removed = dedupe_measurements(measurements)
        self.stats.duplicates_removed += removed
        self.stats.measurements_kept += len(measurements)
        return PaperResult(paper.paper_id, measurements, materials, material_observations, control_observations)

    async def _safe_extract(self, paper: PaperInput) -> PaperResult:
        try:
            return await self.extract_paper(paper)
        except Exception as error:  # a single malformed paper must not sink the whole round
            self._mark_paper_failed(paper.paper_id, f"{type(error).__name__}: {error}")
            return PaperResult(paper.paper_id, [], [], [], [])

    async def run(self, papers: list[PaperInput]) -> list[PaperResult]:
        return list(await asyncio.gather(*(self._safe_extract(paper) for paper in papers)))


def choose_formula(candidates: list[str]) -> str | None:
    """First candidate that parses and contains Na; else first that parses; else None."""
    parseable = [candidate for candidate in candidates if parse_formula(candidate) is not None]
    for candidate in parseable:
        parsed = parse_formula(candidate)
        if parsed is not None and "Na" in parsed.composition:
            return candidate
    return parseable[0] if parseable else None


def merge_materials(
    materials: list[MaterialRecord], formula_by_mention: dict[str, str]
) -> list[MaterialRecord]:
    """One record per sample: later mentions fill fields the earlier ones left empty."""
    merged: dict[str, MaterialRecord] = {}
    for material in materials:
        key = normalize_mention(material.mention)
        if key not in merged:
            merged[key] = material.model_copy()
            continue
        current = merged[key]
        updates = {
            name: getattr(material, name)
            for name in ("structure_type", "synthesis_method", "evidence_quote")
            if not getattr(current, name) and getattr(material, name)
        }
        if current.family == "unknown" and material.family != "unknown":
            updates["family"] = material.family
        if not current.dopants and material.dopants:
            updates["dopants"] = material.dopants
        merged[key] = current.model_copy(update=updates)
    return [
        material.model_copy(update={"formula": formula_by_mention.get(key, material.formula)})
        for key, material in merged.items()
    ]


def _conditions_compatible(left: MeasurementRecord, right: MeasurementRecord) -> bool:
    for name in CONDITION_FIELDS:
        a, b = getattr(left, name), getattr(right, name)
        if a is not None and b is not None and not condition_matches(name, a, b):
            return False
    return True


def _completeness(record: MeasurementRecord) -> tuple[int, int]:
    stated = sum(getattr(record, name) is not None for name in CONDITION_FIELDS)
    return (1 if record.grounding_status == "pass" else 0, stated)


def dedupe_measurements(records: list[MeasurementRecord]) -> tuple[list[MeasurementRecord], int]:
    """Collapse restatements of the same value (annotation guideline §6.1).

    Records with the same property, value and sample are merged when their conditions do
    not conflict (one may simply state fewer of them); the most complete, grounded record
    is kept. Conflicting conditions (same value at 0.1C and at 5C) stay separate (§6.2).
    """
    groups: dict[tuple[str, str, str], list[MeasurementRecord]] = {}
    order: list[tuple[str, str, str]] = []
    for record in records:
        # Significant digits retain diffusion coefficients (e.g. 1e-11 vs 2e-9) and
        # distinct reported values, while ignoring floating noise from unit conversion.
        value_key = format(record.value, ".12g")
        key = (record.property, value_key, normalize_mention(record.material_mention))
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(record)
    kept: list[MeasurementRecord] = []
    for key in order:
        group_kept: list[MeasurementRecord] = []
        for record in sorted(groups[key], key=_completeness, reverse=True):
            if not any(_conditions_compatible(record, existing) for existing in group_kept):
                group_kept.append(record)
        kept.extend(group_kept)
    return kept, len(records) - len(kept)


def write_run_outputs(
    out_dir: Path,
    results: list[PaperResult],
    manifest: dict[str, Any],
) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "all": out_dir / "predictions.jsonl",
        "grounded": out_dir / "predictions_grounded.jsonl",
        "materials": out_dir / "materials.jsonl",
        "material_observations": out_dir / "material_observations.jsonl",
        "control_observations": out_dir / "control_observations.jsonl",
        "manifest": out_dir / "manifest.json",
    }
    with paths["all"].open("w", encoding="utf-8") as all_handle, paths["grounded"].open(
        "w", encoding="utf-8"
    ) as grounded_handle:
        for result in results:
            for record in result.measurements:
                line = record.model_dump_json() + "\n"
                all_handle.write(line)
                if record.grounding_status == "pass" and not record.plausibility:
                    grounded_handle.write(line)
    with paths["materials"].open("w", encoding="utf-8") as handle:
        for result in results:
            for material in result.materials:
                handle.write(material.model_dump_json() + "\n")
    with paths["material_observations"].open("w", encoding="utf-8") as handle:
        for result in results:
            for observation in result.material_observations:
                handle.write(observation.model_dump_json() + "\n")
    with paths["control_observations"].open("w", encoding="utf-8") as handle:
        for result in results:
            for observation in result.control_observations:
                handle.write(observation.model_dump_json() + "\n")
    manifest = {
        **manifest,
        "material_observations_count": sum(len(result.material_observations) for result in results),
        "control_observations_count": sum(len(result.control_observations) for result in results),
    }
    manifest = {**manifest, "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    paths["manifest"].write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return paths
