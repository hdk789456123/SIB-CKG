from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys
import types
from pathlib import Path

import pytest

from backend.infrastructure.ingestion.llm_extraction.cache import ResponseCache, cache_key
from backend.infrastructure.ingestion.llm_extraction.config import ExtractionSettings
from backend.infrastructure.ingestion.llm_extraction.distill import (
    GoldLeakError,
    assert_no_gold_leak,
    build_sft_examples,
    split_by_paper,
)
from backend.infrastructure.ingestion.llm_extraction.router import (
    Chunk,
    PaperContext,
    RoutingResult,
    pack_batches,
    route_paper,
)
from backend.infrastructure.ingestion.llm_extraction.runner import (
    PaperInput,
    build_user_prompt,
    load_prompt,
)
from tests.infrastructure.ingestion.test_llm_extraction import PAPER


def _settings(tmp_path: Path) -> ExtractionSettings:
    return ExtractionSettings(_env_file=None, model="teacher", api_key="x", batch_char_budget=100000,  # type: ignore[call-arg]
                              cache_path=str(tmp_path / "c.sqlite3"))


def _teacher_output() -> str:
    good = {"material_mention": "NMCP", "property": "specific_capacity", "value": 130, "unit": "mAh/g",
            "evidence_quote": "discharge capacity of 130 mAh/g at C/20", "modality": "text",
            "conditions": {"c_rate": 0.05}}
    fake = {**good, "value": 155, "evidence_quote": "an invented sentence with 155 mAh/g"}
    return json.dumps({"materials": [{"mention": "NMCP", "formula": "Na4MnCr(PO4)3",
                                     "evidence_quote": "NMCP delivers a discharge capacity of 130 mAh/g at C/20"}],
                       "measurements": [good, fake]})


def _prime_cache(settings: ExtractionSettings, paper_id: str, *, title: str = "") -> ResponseCache:
    cache = ResponseCache(settings.cache_path)
    routing = route_paper(paper_id, PAPER, title=title)
    system = load_prompt(settings.prompt_version)
    for batch in pack_batches(paper_id, routing.chunks, char_budget=settings.batch_char_budget):
        cache.put(cache_key(settings.model, settings.prompt_version, system, build_user_prompt(routing.context, batch)),
                  _teacher_output(), {}, model="teacher", prompt_version=settings.prompt_version)
    return cache


def test_examples_keep_only_grounded_items_and_exclude_gold(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    cache = _prime_cache(settings, "P900")
    papers = [PaperInput("P900", PAPER), PaperInput("P001", PAPER)]
    examples, stats = build_sft_examples(papers, settings, cache, gold_paper_ids={"P001"})
    assert stats.excluded_gold_papers == 1 and {e["paper_id"] for e in examples} == {"P900"}
    target = json.loads(examples[0]["messages"][2]["content"])
    assert [m["value"] for m in target["measurements"]] == [130]
    assert stats.items_dropped_ungrounded == 1 and stats.items_kept == 1
    assert examples[0]["messages"][0]["content"] == load_prompt(settings.prompt_version)


def test_missing_cache_entries_are_counted_not_invented(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    examples, stats = build_sft_examples([PaperInput("P900", PAPER)], settings, ResponseCache(settings.cache_path), gold_paper_ids=set())
    assert examples == [] and stats.batches_missing_in_cache == stats.batches_seen == 1


def test_leak_guard_is_a_hard_error_and_split_is_by_paper() -> None:
    with pytest.raises(GoldLeakError):
        assert_no_gold_leak([{"paper_id": "P7"}], {"P7"})
    examples = [{"paper_id": f"P{i % 10}", "messages": []} for i in range(40)]
    train, val = split_by_paper(examples, val_fraction=0.2)
    assert val and not {e["paper_id"] for e in train} & {e["paper_id"] for e in val}


def test_gold_sha_aliases_are_excluded_with_paper_id_fallback(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    cache = _prime_cache(settings, "safe")
    papers = [PaperInput(paper_id, PAPER) for paper_id in ("gold", "alias", "gold_missing_sha", "safe")]
    examples, stats = build_sft_examples(
        papers, settings, cache,
        gold_paper_ids={"gold", "gold_missing_sha"},
        paper_sha256={"gold": "same-pdf", "alias": "same-pdf", "safe": "different-pdf"},
    )
    cache.close()
    assert [example["paper_id"] for example in examples] == ["safe"]
    assert examples[0]["source_sha256"] == "different-pdf"
    assert stats.excluded_gold_papers == 3
    assert stats.excluded_gold_aliases == 1
    with pytest.raises(GoldLeakError):
        assert_no_gold_leak(
            [{"paper_id": "alias"}], {"gold"},
            paper_sha256={"gold": "same-pdf", "alias": "same-pdf"},
        )


def test_train_and_validation_do_not_split_aliases_of_the_same_pdf() -> None:
    examples = [
        {"paper_id": paper_id, "source_sha256": sha, "messages": []}
        for paper_id, sha in (("P1", "pdf-a"), ("P2", "pdf-a"), ("P3", "pdf-b"), ("P4", "pdf-c"))
    ]
    train, val = split_by_paper(examples, val_fraction=0.5)
    assert train and val
    assert not {row["source_sha256"] for row in train} & {row["source_sha256"] for row in val}


class _PayloadReader:
    def __init__(self, payload, usage=None):
        self.content = payload if isinstance(payload, str) else json.dumps(payload)
        self.usage = usage or {}
        self.keys = []

    def get(self, key):
        self.keys.append(key)
        return self.content, self.usage


def _snapshot(settings, paper, *, budget=200, modalities=None):
    modalities = sorted(modalities or ["text", "table", "caption"])
    routing = route_paper(paper.paper_id, paper.markdown, title=paper.title)
    batches = pack_batches(paper.paper_id, [chunk for chunk in routing.chunks if chunk.modality in modalities],
                           char_budget=budget)
    prompt = load_prompt(settings.prompt_version)
    return {
        "paper_id": paper.paper_id, "title": paper.title,
        "markdown_path": "/offline/example/full.md", "markdown_sha256": hashlib.sha256(paper.markdown.encode()).hexdigest(),
        "source_manifest": "/offline/example/manifest.json", "source_manifest_sha256": "manifest-sha",
        "system_prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
        "runtime_from_source": True,
        "replay_config": {"model": settings.model, "prompt_version": settings.prompt_version,
                          "batch_char_budget": budget, "modalities": modalities},
        "cache_keys": [cache_key(settings.model, settings.prompt_version, prompt,
                                 build_user_prompt(routing.context, batch)) for batch in batches],
    }


def test_filtered_failures_are_never_empty_training_targets(tmp_path):
    payload = json.loads(_teacher_output())
    payload["materials"] = []
    payload["measurements"] = payload["measurements"][1:]
    examples, stats = build_sft_examples(
        [PaperInput(f"P{i}", PAPER) for i in range(11)], _settings(tmp_path), _PayloadReader(payload), gold_paper_ids=set()
    )
    assert examples == []
    assert stats.batches_filtered_empty == stats.items_dropped_ungrounded == 11
    assert stats.batches_native_empty == stats.skipped_empty == stats.native_empty_kept == 0


def test_filtered_empty_batches_do_not_contribute_to_native_empty_budget(tmp_path):
    bad = json.loads(_teacher_output())["measurements"][1:]

    class SequenceReader:
        calls = 0

        def get(self, key):
            self.calls += 1
            return json.dumps({"materials": [], "measurements": bad if self.calls <= 10 else []}), {}

    examples, stats = build_sft_examples(
        [PaperInput(f"P{i}", PAPER) for i in range(20)], _settings(tmp_path), SequenceReader(), gold_paper_ids=set()
    )
    assert len(examples) == stats.native_empty_kept == 1
    assert stats.batches_filtered_empty == stats.batches_native_empty == 10
    assert stats.skipped_empty == 9
    assert json.loads(examples[0]["messages"][2]["content"])["measurements"] == []


@pytest.mark.parametrize("payload", ["{broken", "[]", "{}", '{"materials":[]}'])
def test_malformed_cached_teacher_output_is_counted_and_rejected(tmp_path, payload):
    examples, stats = build_sft_examples([PaperInput("safe", PAPER)], _settings(tmp_path),
                                         _PayloadReader(payload), gold_paper_ids=set(), keep_empty_ratio=1)
    assert examples == [] and stats.batches_invalid_cache == 1
    assert stats.batches_native_empty == 0


def test_truncated_cache_output_is_rejected_even_when_json_is_parseable(tmp_path):
    examples, stats = build_sft_examples([PaperInput("safe", PAPER)], _settings(tmp_path),
                                         _PayloadReader(_teacher_output(), {"finish_reason": "length"}),
                                         gold_paper_ids=set())
    assert examples == [] and stats.batches_invalid_cache == 1


@pytest.mark.parametrize("payload", [
    '{"materials":[],"measurements":[],"materials":[]}',
    '```json\n{"materials":[],"measurements":[],"measurements":[]}\n```',
    '{"materials":[{"mention":"NMCP","mention":"WRONG"}],"measurements":[]}',
    '{"materials":[],"measurements":[],"unused":NaN}',
    '{"materials":[],"measurements":[],"unused":Infinity}',
    '{"materials":[],"measurements":[],"unused":1e309}',
    '{"materials":[],"measurements":[{"property":"specific_capacity","value":"NaN","unit":"mAh/g"}]}',
])
def test_ambiguous_or_non_finite_teacher_json_is_rejected_not_sampled(tmp_path, payload):
    rows, stats = build_sft_examples([PaperInput("safe", PAPER)], _settings(tmp_path), _PayloadReader(payload),
                                    gold_paper_ids=set(), keep_empty_ratio=1)
    assert rows == [] and stats.batches_invalid_teacher == stats.teacher_errors == 1
    assert stats.batches_native_empty == 0


@pytest.mark.parametrize(("field", "value"), [
    ("value", True), ("value", "130"), ("c_rate", False), ("c_rate", "0.05"),
    ("temperature_C", "25"), ("cycle_number", True), ("cycle_number", "20"),
    ("cycle_number", 20.5), ("cycle_number", -1), ("cycle_number", -1.0),
])
def test_raw_teacher_numeric_types_are_checked_before_pydantic_coercion(tmp_path, field, value):
    item = json.loads(_teacher_output())["measurements"][0]
    if field == "value":
        item[field] = value
    else:
        item["conditions"][field] = value
    rows, stats = build_sft_examples([PaperInput("safe", PAPER)], _settings(tmp_path),
                                    _PayloadReader({"materials": [], "measurements": [item]}),
                                    gold_paper_ids=set(), keep_empty_ratio=1)
    assert rows == [] and stats.batches_invalid_teacher == stats.teacher_errors == 1
    assert stats.batches_native_empty == 0


@pytest.mark.parametrize(("property_name", "unit"), [
    ("energy_density", "%"), ("average_voltage", "%"), ("average_voltage", "mAh/g"),
    ("average_voltage", "mV"), ("diffusion_coefficient", "eV"), ("specific_capacity", "%"),
    ("energy_density", "Wh/L"), ("specific_capacity", "Ah/g"), ("specific_capacity", " mAh/g "),
])
def test_noncanonical_units_are_dropped_without_guessing_conversions(tmp_path, property_name, unit):
    item = json.loads(_teacher_output())["measurements"][0]
    item.update(property=property_name, unit=unit)
    rows, stats = build_sft_examples([PaperInput("safe", PAPER)], _settings(tmp_path),
                                    _PayloadReader({"materials": [], "measurements": [item]}),
                                    gold_paper_ids=set(), keep_empty_ratio=1)
    assert rows == [] and stats.items_dropped_unit_mismatch == stats.batches_filtered_empty == 1
    assert stats.items_dropped_ungrounded == stats.batches_native_empty == 0


@pytest.mark.parametrize("cycle_number", [20, 20.0])
def test_canonical_measurements_survive_a_mixed_unit_batch(tmp_path, cycle_number):
    item = json.loads(_teacher_output())["measurements"][0]
    bad = {**item, "unit": "%"}
    item["conditions"]["cycle_number"] = cycle_number
    rows, stats = build_sft_examples([PaperInput("safe", PAPER)], _settings(tmp_path),
                                    _PayloadReader({"materials": [], "measurements": [item, bad]}), gold_paper_ids=set())
    target = json.loads(rows[0]["messages"][2]["content"])
    assert len(target["measurements"]) == stats.items_kept == stats.items_dropped_unit_mismatch == 1
    assert target["measurements"][0]["unit"] == "mAh/g"
    assert target["measurements"][0]["conditions"]["cycle_number"] == 20
    assert type(target["measurements"][0]["conditions"]["cycle_number"]) is int


def test_explicit_null_conditions_rejects_the_whole_batch(tmp_path):
    item = json.loads(_teacher_output())["measurements"][0]
    item["conditions"] = None
    rows, stats = build_sft_examples([PaperInput("safe", PAPER)], _settings(tmp_path),
                                    _PayloadReader({"materials": [], "measurements": [item]}),
                                    gold_paper_ids=set(), keep_empty_ratio=1)
    assert rows == [] and stats.batches_invalid_teacher == stats.teacher_errors == 1
    assert stats.batches_native_empty == 0


@pytest.mark.parametrize("conditions", ["missing", {}, {"cycle_number": None}, {"cycle_number": 0}, {"cycle_number": 0.0}])
def test_missing_or_empty_conditions_and_nonnegative_integer_cycles_remain_valid(tmp_path, conditions):
    item = json.loads(_teacher_output())["measurements"][0]
    if conditions == "missing":
        item.pop("conditions")
    else:
        item["conditions"] = conditions
    rows, stats = build_sft_examples([PaperInput("safe", PAPER)], _settings(tmp_path),
                                    _PayloadReader({"materials": [], "measurements": [item]}), gold_paper_ids=set())
    assert len(rows) == stats.items_kept == 1 and stats.batches_invalid_teacher == 0
    target_conditions = json.loads(rows[0]["messages"][2]["content"])["measurements"][0]["conditions"]
    if isinstance(conditions, dict) and conditions.get("cycle_number") is not None:
        assert target_conditions["cycle_number"] == 0 and type(target_conditions["cycle_number"]) is int
    else:
        assert target_conditions["cycle_number"] is None


def test_item_level_parser_errors_reject_the_whole_teacher_batch(tmp_path):
    payload = json.loads(_teacher_output())
    payload["measurements"].append({"property": "not_a_property", "value": 99, "unit": "%"})
    examples, stats = build_sft_examples([PaperInput("safe", PAPER)], _settings(tmp_path),
                                         _PayloadReader(payload), gold_paper_ids=set())
    assert examples == [] and stats.batches_invalid_teacher == 1
    assert stats.teacher_invalid_items == stats.teacher_errors == 1
    assert stats.items_kept == stats.batches_native_empty == 0


@pytest.mark.parametrize("payload", [
    {"materials": [[["mention", "NMCP"], ["evidence_quote", "NMCP delivers a discharge capacity of 130 mAh/g at C/20"]]],
     "measurements": []},
    {"materials": [], "measurements": [[["property", "specific_capacity"], ["value", 130], ["unit", "mAh/g"]]]},
    {"materials": [], "measurements": [], "controls": [[["mention", "NMCP"], ["control_type", "explicit_undoped"]]]},
    {"materials": [], "measurements": [], "unrecognized": "must not disappear"},
    {"materials": [{"mention": "NMCP", "unrecognized": "must not disappear"}], "measurements": []},
    {"materials": [], "measurements": [{"property": "specific_capacity", "value": 130, "unit": "mAh/g", "unknown": 1}]},
    {"materials": [], "measurements": [{"property": "specific_capacity", "value": 130, "unit": "mAh/g", "conditions": {"unknown": 1}}]},
    {"materials": [], "measurements": [{"property": "specific_capacity", "value": 130, "unit": "mAh/g", "conditions": [["c_rate", 1]]}]},
])
def test_raw_shape_and_unknown_fields_cannot_be_silently_coerced(tmp_path, payload):
    rows, stats = build_sft_examples([PaperInput("safe", PAPER)], _settings(tmp_path), _PayloadReader(payload),
                                    gold_paper_ids=set(), keep_empty_ratio=1)
    assert rows == [] and stats.batches_invalid_teacher == stats.teacher_errors == 1
    assert stats.batches_native_empty == 0


@pytest.mark.parametrize(("mention", "source_label"), [("Na", "Nanosheets"), ("NMCP", "NMCP-extra"), ("Na3", "Na3V2")])
def test_material_label_must_not_be_a_word_or_sample_prefix(tmp_path, mention, source_label):
    source = f"{source_label} deliver a specific capacity of 130 mAh/g at 1C."
    payload = {"materials": [{"mention": mention, "evidence_quote": source}], "measurements": []}
    rows, stats = build_sft_examples([PaperInput("safe", source)], _settings(tmp_path), _PayloadReader(payload),
                                    gold_paper_ids=set(), keep_empty_ratio=1)
    assert rows == [] and stats.batches_rejected_material_source == 1


def test_parser_errors_alone_are_sufficient_to_reject_teacher_batch(tmp_path, monkeypatch):
    from backend.infrastructure.ingestion.llm_extraction import distill
    from backend.infrastructure.ingestion.llm_extraction.client import ParsedResponse
    from backend.infrastructure.ingestion.llm_extraction.schemas import ChunkExtraction

    monkeypatch.setattr(distill, "parse_extraction", lambda content: ParsedResponse(ChunkExtraction(), errors=["invalid"]))
    examples, stats = build_sft_examples([PaperInput("safe", PAPER)], _settings(tmp_path),
                                         _PayloadReader({"materials": [], "measurements": []}),
                                         gold_paper_ids=set(), keep_empty_ratio=1)
    assert examples == [] and stats.batches_invalid_teacher == stats.teacher_errors == 1
    assert stats.teacher_invalid_items == stats.batches_native_empty == 0


def test_controls_are_rejected_instead_of_silently_discarded(tmp_path):
    payload = json.loads(_teacher_output())
    payload["controls"] = [{"mention": "NMCP", "control_type": "explicit_undoped", "evidence_quote": "NMCP"}]
    examples, stats = build_sft_examples([PaperInput("safe", PAPER)], _settings(tmp_path),
                                         _PayloadReader(payload), gold_paper_ids=set())
    assert examples == [] and stats.batches_rejected_controls == 1


@pytest.mark.parametrize(("mention", "quote"), [
    ("NMCP", ""), ("NMCP", "Invented material prepared on Mars."),
    ("nmcp", "NMCP delivers a discharge capacity of 130 mAh/g at C/20"),
    ("NMCP-XYZ", "NMCP delivers a discharge capacity of 130 mAh/g at C/20"),
    ("N M C P", "NMCP delivers a discharge capacity of 130 mAh/g at C/20"),
    (" ", "NMCP delivers a discharge capacity of 130 mAh/g at C/20"),
])
def test_material_without_unique_literal_source_rejects_whole_batch(tmp_path, mention, quote):
    payload = json.loads(_teacher_output())
    payload["materials"][0].update(mention=mention, evidence_quote=quote)
    examples, stats = build_sft_examples([PaperInput("safe", PAPER)], _settings(tmp_path),
                                         _PayloadReader(payload), gold_paper_ids=set(), keep_empty_ratio=1)
    assert examples == [] and stats.batches_rejected_material_source == stats.materials_rejected_source == 1
    assert stats.items_kept == stats.batches_native_empty == 0


@pytest.mark.parametrize("same_quote_twice", [False, True])
def test_material_quote_must_locate_one_chunk_containing_its_label(tmp_path, monkeypatch, same_quote_twice):
    from backend.infrastructure.ingestion.llm_extraction import distill

    quote = "The electrode was prepared by solid state synthesis."
    chunks = [Chunk("safe", 0, "text", quote), Chunk("safe", 1, "text", "NMCP delivered 130 mAh/g.")]
    if same_quote_twice:
        chunks = [Chunk("safe", i, "text", "NMCP. " + quote) for i in range(2)]
    monkeypatch.setattr(distill, "route_paper", lambda *args, **kwargs:
                        RoutingResult(PaperContext("safe", "", ""), chunks, sum(len(c.text) for c in chunks)))
    payload = {"materials": [{"mention": "NMCP", "evidence_quote": quote}], "measurements": []}
    examples, stats = build_sft_examples([PaperInput("safe", PAPER)], _settings(tmp_path),
                                         _PayloadReader(payload), gold_paper_ids=set())
    assert examples == [] and stats.batches_rejected_material_source == 1


def test_material_locator_keeps_claims_explicitly_unassessed(tmp_path):
    payload = json.loads(_teacher_output())
    payload["materials"][0].update(mention="  NMCP\n", dopants=["Au"], formula="UNVERIFIED-FORMULA")
    payload["measurements"][0]["conditions"] = {"c_rate": 50, "temperature_C": 999}
    examples, _ = build_sft_examples([PaperInput("safe", PAPER)], _settings(tmp_path),
                                      _PayloadReader(payload), gold_paper_ids=set())
    assert len(examples) == 1
    assert examples[0]["provenance"]["claim_support"] == "not_assessed"
    assert examples[0]["provenance"]["artifact_status"] == "candidate_only"
    target = json.loads(examples[0]["messages"][2]["content"])
    assert target["materials"][0]["dopants"] == ["Au"]
    assert target["measurements"][0]["conditions"]["temperature_C"] == 999


def test_provenance_binds_exact_prompts_target_cache_and_source(tmp_path):
    settings = _settings(tmp_path)
    paper = PaperInput("safe", PAPER, "Exact title")
    reader = _PayloadReader(_teacher_output())
    examples, _ = build_sft_examples([paper], settings, reader, gold_paper_ids=set(), paper_sha256={"safe": " SHA "})
    row = examples[0]
    provenance = row["provenance"]
    def sha(value):
        return hashlib.sha256(value.encode()).hexdigest()
    assert provenance["source_sha256"] == row["source_sha256"] == "sha"
    assert provenance["paper_id"] == "safe" and provenance["batch_id"] == row["batch_id"]
    assert provenance["source_markdown_text_sha256"] == sha(PAPER)
    assert provenance["cache_key"] == reader.keys[0]
    assert provenance["cache_response_sha256"] == sha(reader.content)
    for key, message in zip(("system_prompt_sha256", "user_prompt_sha256", "target_sha256"), row["messages"], strict=True):
        assert provenance[key] == sha(message["content"])
    routing = route_paper(paper.paper_id, PAPER, title=paper.title)
    assert provenance["input_chunk_ids"] == [chunk.chunk_id for chunk in routing.chunks]
    assert provenance["chunks"] == [{"index": c.index, "modality": c.modality, "text_sha256": sha(c.text)} for c in routing.chunks]
    assert provenance["replay_source"] == "global_settings"
    assert provenance["policy_version"] == "r7_source_candidate_v2"
    assert row["example_id"] == sha(json.dumps(provenance, ensure_ascii=False, sort_keys=True,
                                               separators=(",", ":"), allow_nan=False))
    again, _ = build_sft_examples([paper], settings, reader, gold_paper_ids=set(), paper_sha256={"safe": "sha"})
    assert again[0]["example_id"] == row["example_id"]
    changed, _ = build_sft_examples([paper], settings, _PayloadReader(reader.content + " "),
                                    gold_paper_ids=set(), paper_sha256={"safe": "sha"})
    assert changed[0]["example_id"] != row["example_id"]


@pytest.mark.parametrize("modalities", [["text", "table", "caption"], ["caption"]])
def test_replay_uses_snapshot_budget_modalities_and_cache_order(tmp_path, modalities):
    settings = _settings(tmp_path)
    paper = PaperInput("P0543", PAPER, "Frozen title")
    snapshot = _snapshot(settings, paper, budget=200, modalities=modalities)
    reader = _PayloadReader({"materials": [], "measurements": []})
    rows, stats = build_sft_examples([paper], settings, reader, gold_paper_ids=set(),
                                    replay_snapshots={paper.paper_id: snapshot}, keep_empty_ratio=1)
    assert reader.keys == snapshot["cache_keys"]
    assert len(rows) == stats.batches_native_empty == len(reader.keys) > 0
    assert all(row["provenance"]["replay_source"] == "input_snapshot" for row in rows)
    assert all(row["provenance"]["replay_config"] == snapshot["replay_config"] for row in rows)
    if len(modalities) > 1:
        assert len(rows) > 1  # The global 100000-character budget would make a single batch.


@pytest.mark.parametrize("mutation", ["missing", "paper", "model", "prompt", "budget", "modalities", "title", "system", "keys", "order"])
def test_replay_drift_is_a_hard_error_before_reading_the_cache(tmp_path, mutation):
    settings = _settings(tmp_path)
    paper = PaperInput("safe", PAPER, "Frozen title")
    snapshot = _snapshot(settings, paper)
    snapshots = {paper.paper_id: snapshot}
    if mutation == "missing":
        snapshots = {}
    elif mutation == "paper":
        snapshot["paper_id"] = "other"
    elif mutation in {"model", "prompt"}:
        snapshot["replay_config"]["model" if mutation == "model" else "prompt_version"] = "changed"
    elif mutation == "budget":
        snapshot["replay_config"]["batch_char_budget"] = True
    elif mutation == "modalities":
        snapshot["replay_config"]["modalities"] = ["unknown"]
    elif mutation == "title":
        snapshot["title"] = "changed"
    elif mutation == "system":
        snapshot["system_prompt_sha256"] = "changed"
    elif mutation == "keys":
        snapshot["cache_keys"] = ["changed"]
    else:
        assert len(snapshot["cache_keys"]) > 1
        snapshot["cache_keys"] = list(reversed(snapshot["cache_keys"]))
    reader = _PayloadReader({"materials": [], "measurements": []})
    with pytest.raises(ValueError, match="replay"):
        build_sft_examples([paper], settings, reader, gold_paper_ids=set(), replay_snapshots=snapshots)
    assert reader.keys == []


def test_gold_exclusion_precedes_snapshot_requirements(tmp_path):
    settings = _settings(tmp_path)
    paper = PaperInput("safe", PAPER)
    rows, stats = build_sft_examples([PaperInput("gold", PAPER), paper], settings,
                                    _PayloadReader(_teacher_output()), gold_paper_ids={"gold"},
                                    replay_snapshots={"safe": _snapshot(settings, paper, budget=100000)})
    assert len(rows) == 1 and stats.excluded_gold_papers == 1


@pytest.mark.parametrize(("registry_sha", "example_sha"), [("safe", " GOLD-SHA "), (" GOLD-SHA ", "safe")])
def test_registry_and_example_hash_are_both_checked_for_gold_leaks(registry_sha, example_sha):
    with pytest.raises(GoldLeakError):
        assert_no_gold_leak([{"paper_id": "alias", "source_sha256": example_sha}], {"gold"},
                            paper_sha256={"gold": "gold-sha", "alias": registry_sha})


def test_blank_gold_hash_never_matches_missing_source_hash(tmp_path):
    rows, stats = build_sft_examples([PaperInput("safe", PAPER)], _settings(tmp_path), _PayloadReader(_teacher_output()),
                                    gold_paper_ids={"gold"}, paper_sha256={"gold": " ", "safe": ""})
    assert len(rows) == 1 and stats.excluded_gold_papers == 0


def test_split_keeps_missing_hash_batches_and_normalized_aliases_together():
    rows = [{"paper_id": paper_id, "source_sha256": sha} for paper_id, sha in [
        ("P1", " SHA-A "), ("P1", ""), ("P2", "sha-a"), ("P3", "sha-b"), ("P4", "sha-c")
    ]]
    train, val = split_by_paper(rows, val_fraction=0.5)
    assert train and val
    assert not {row["paper_id"] for row in train} & {row["paper_id"] for row in val}
    def clean(split):
        return {row["source_sha256"].strip().lower() for row in split if row["source_sha256"].strip()}
    assert not clean(train) & clean(val)
    _, reverse_val = split_by_paper(list(reversed(rows)), val_fraction=0.5)
    assert {row["paper_id"] for row in reverse_val} == {row["paper_id"] for row in val}


def test_split_transitively_groups_multiple_hashes_attached_to_one_paper():
    rows = [{"paper_id": paper_id, "source_sha256": sha} for paper_id, sha in [
        ("P1", "sha-a"), ("P1", "sha-b"), ("P2", "sha-b"), ("P2", "")
    ]]
    train, val = split_by_paper(rows)
    assert train == rows and val == []


def test_prepare_cli_reuses_teacher_titles_and_writes_registered_validation_data(tmp_path, monkeypatch) -> None:
    from scripts import extract_llm

    spec = importlib.util.spec_from_file_location(
        "prepare_lora_data", Path(__file__).resolve().parents[3] / "scripts/prepare_lora_data.py"
    )
    assert spec and spec.loader
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    monkeypatch.setattr(script, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(extract_llm, "PROJECT_ROOT", tmp_path)
    registry = []
    for paper_id in ("P900", "P901", "gold"):
        directory = tmp_path / "data/processed/mineru" / f"{paper_id}_a"
        directory.mkdir(parents=True)
        (directory / "full.md").write_text(PAPER)
        registry.append({"paper_id": paper_id, "sha256": f"pdf-{paper_id}", "parse_status": "done",
                         "screen_label": "cathode_research"})
    # The teacher always resolves the first path and keeps the title from its title table.
    alternate = tmp_path / "data/processed/mineru/P900_z"
    alternate.mkdir()
    (alternate / "full.md").write_text("An unselected later parse.")
    (tmp_path / "data/processed/corpus_registry.jsonl").write_text(
        "\n".join(json.dumps(row) for row in registry)
    )
    titles = tmp_path / "outputs/paper/tables"
    titles.mkdir(parents=True)
    (titles / "literature_master.csv").write_text(
        "paper_id,title\nP900,The exact teacher title\nP901,A second teacher title\n"
    )
    gold_dir = tmp_path / "data/gold"
    gold_dir.mkdir()
    (gold_dir / "papers.csv").write_text("paper_id,split\ngold,test\n")
    settings = _settings(tmp_path)
    monkeypatch.setenv("EXTRACTION_MODEL", settings.model)
    monkeypatch.setenv("EXTRACTION_PROMPT_VERSION", settings.prompt_version)
    monkeypatch.setenv("EXTRACTION_CACHE_PATH", settings.cache_path)
    monkeypatch.setenv("EXTRACTION_BATCH_CHARS", str(settings.batch_char_budget))
    papers = extract_llm.resolve_papers(argparse.Namespace(
        paper=["P900", "P901"], gold_split=None, all_mineru=False, limit=0
    ))
    for paper in papers:
        cache = _prime_cache(settings, paper.paper_id, title=paper.title)
        cache.close()
    cache_mtime = Path(settings.cache_path).stat().st_mtime_ns
    out_dir = tmp_path / "training/lora/data"
    assert script.main(["--out-dir", str(out_dir)]) == 0
    summary = json.loads((out_dir / "data_summary.json").read_text())
    assert summary["batches_missing_in_cache"] == 0
    assert summary["train"] == summary["val"] == 1
    assert summary["train_papers"] == summary["val_papers"] == 1
    assert summary["excluded_gold_papers"] == 1
    assert Path(settings.cache_path).stat().st_mtime_ns == cache_mtime
    info = json.loads((out_dir / "dataset_info.json").read_text())
    assert info["sib_extract"]["file_name"] == "train.jsonl"
    assert info["sib_extract_val"]["file_name"] == "val.jsonl"
    assert info["sib_extract_val"]["tags"]["role_tag"] == "role"
    config = (Path(__file__).resolve().parents[3] / "training/lora/config_qwen3_4b.yaml").read_text()
    assert "dataset_dir: training/lora/data" in config
    assert "eval_dataset: sib_extract_val" in config


def test_distillation_import_boundary_does_not_load_torch() -> None:
    code = """
import builtins, os, sys
os.environ.pop('USE_TORCH', None)
os.environ.pop('USE_TF', None)
original_import = builtins.__import__
def text_only_import(name, globals=None, locals=None, fromlist=(), level=0):
    if name == 'torch' or name.startswith('torch.'):
        raise RuntimeError('unexpected torch import')
    return original_import(name, globals, locals, fromlist, level)
builtins.__import__ = text_only_import
from backend.infrastructure.ingestion.llm_extraction import distill
assert callable(distill.build_sft_examples)
assert 'torch' not in sys.modules
"""
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=Path(__file__).resolve().parents[3],
        capture_output=True, text=True, timeout=20,
    )
    assert result.returncode == 0, result.stderr


def test_ingestion_keeps_explicit_chunking_exports_available(monkeypatch) -> None:
    from backend.infrastructure import ingestion

    # Stub only the optional heavy splitter module: callers must still receive its
    # public functions when explicitly requesting the backwards-compatible package API.
    chunking = types.ModuleType("backend.infrastructure.ingestion.chunking")
    chunking.split_documents = lambda documents, **kwargs: list(documents)
    chunking.apply_contextual_prefix = lambda document: document
    monkeypatch.setitem(sys.modules, chunking.__name__, chunking)
    missing = object()
    originals = {name: ingestion.__dict__.pop(name, missing)
                 for name in ("split_documents", "apply_contextual_prefix")}
    try:
        assert ingestion.split_documents(["one"]) == ["one"]
        assert ingestion.apply_contextual_prefix("one") == "one"
    finally:
        for name, original in originals.items():
            ingestion.__dict__.pop(name, None)
            if original is not missing:
                ingestion.__dict__[name] = original
