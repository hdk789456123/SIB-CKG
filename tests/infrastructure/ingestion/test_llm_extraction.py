from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from backend.infrastructure.ingestion.llm_extraction.cache import ResponseCache, cache_key
from backend.infrastructure.ingestion.llm_extraction.client import (
    ExtractionClient,
    parse_extraction,
)
from backend.infrastructure.ingestion.llm_extraction.config import ExtractionSettings
from backend.infrastructure.ingestion.llm_extraction.grounding import (
    QUOTE_THRESHOLD,
    exact_quote_chunk_ids,
    ground_value,
    quote_similarity,
    value_in_text,
)
from backend.infrastructure.ingestion.llm_extraction.normalize import (
    normalize_current_density,
    normalize_value,
    plausibility,
)
from backend.infrastructure.ingestion.llm_extraction.router import (
    Chunk,
    find_abbreviations,
    has_performance_signal,
    pack_batches,
    route_paper,
)
from backend.infrastructure.ingestion.llm_extraction.runner import (
    ExtractionRunner,
    PaperInput,
    choose_formula,
    dedupe_measurements,
    merge_materials,
    write_run_outputs,
)
from backend.infrastructure.ingestion.llm_extraction.schemas import (
    MaterialRecord,
    MeasurementRecord,
)

PAPER = """# A High-Energy NASICON-Type Cathode

# Abstract

We designed Na4MnCr(PO4)3 (NMCP), a NASICON cathode with an average voltage of 3.59 V and a reversible capacity exceeding expectations for phosphate frameworks in sodium-ion batteries over many cycles.

# Introduction

Sodium is abundant. Previous work reported 140 mAh $g ^ { - 1 }$ for NaMnO2 [21].

The samples were annealed at 650 °C for 5 h.

# Results

NMCP delivers a discharge capacity of 130 mAh $g ^ { - 1 }$ at C/20 between $1 . 5 \\ – 4 . 5 \\mathrm { V }$.

Table 1. Rate performance of NMCP.

<table><tr><td>Rate</td><td>Capacity (mAh/g)</td></tr><tr><td>1C</td><td>98</td></tr></table>

Figure 3. Cycling of NMCP with 88% capacity retention after 20 cycles.

# References

[1] Someone, 150 mAh/g, 2020.
"""


# ── router ────────────────────────────────────────────────────────────────────


def test_route_paper_selects_evidence_and_drops_back_matter() -> None:
    routing = route_paper("P900", PAPER)
    modalities = [chunk.modality for chunk in routing.chunks]
    texts = " ".join(chunk.text for chunk in routing.chunks)
    assert "table" in modalities and "caption" in modalities and "text" in modalities
    assert "130 mAh/g" in texts and "1.5-4.5V" in texts
    assert "Someone" not in texts  # references removed
    assert "annealed at 650 °C" not in texts  # temperature is not a C-rate signal
    table = next(chunk for chunk in routing.chunks if chunk.modality == "table")
    assert table.text.startswith("Table 1.") and "| 1C | 98 |" in table.text
    assert routing.context.abbreviations == {"NMCP": "Na4MnCr(PO4)3"}
    assert routing.context.abstract.startswith("We designed")
    assert 0 < routing.routed_ratio < 1


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("delivers 130 mAh/g at 0.1 C", True),
        ("88% capacity retention after 200 cycles", True),
        ("an average voltage of 3.59 V", True),
        ("Ni content of 5 wt% was used", False),
        ("annealed at 650 °C", False),
        ("charged to 4.5 V in the glovebox", False),
    ],
)
def test_performance_signal(text: str, expected: bool) -> None:
    assert has_performance_signal(text) is expected


def test_abbreviations_reject_formula_groups_and_non_samples() -> None:
    text = "Na4MnCr(PO4)3 (NMCP) and Perdew-Burke-Ernzerhof (PBE); Na3V2(PO4)3 is common."
    assert find_abbreviations(text) == {"NMCP": "Na4MnCr(PO4)3"}


def test_pack_batches_respects_budget_and_order() -> None:
    chunks = [Chunk("P1", index, "text", "x" * 400) for index in range(5)]
    batches = pack_batches("P1", chunks, char_budget=1000)
    assert [len(batch.chunks) for batch in batches] == [2, 2, 1]
    assert [chunk.index for batch in batches for chunk in batch.chunks] == list(range(5))


# ── grounding / normalize ─────────────────────────────────────────────────────


def test_grounding_pass_partial_fail() -> None:
    chunk = Chunk("P1", 1, "text", "NMCP delivers a discharge capacity of 130 mAh/g at C/20 between 1.5-4.5V.")
    assert ground_value(130, "discharge capacity of 130 mAh/g", [chunk]).status == "pass"
    # quote exists but the number is not in it
    assert ground_value(130, "NMCP delivers a discharge capacity", [chunk]).status == "partial"
    # fabricated quote
    assert ground_value(150, "a capacity of 150 mAh/g at 1C", [chunk]).status == "fail"


def test_grounding_rejects_an_altered_number_in_an_otherwise_exact_quote() -> None:
    source = "The electrode delivered a specific discharge capacity of 130 mAh/g at 1 C."
    quote = "The electrode delivered a specific discharge capacity of 150 mAh/g at 1 C."
    chunk = Chunk("P1", 1, "text", source)
    assert quote_similarity(quote, source) >= QUOTE_THRESHOLD
    assert not value_in_text(150, source)
    assert ground_value(150, quote, [chunk]).status == "fail"


def test_grounding_tolerates_latex_and_whitespace_drift() -> None:
    chunk = Chunk("P1", 1, "text", "retains 80.3 % capacity after 300 cycles")
    assert quote_similarity("retains 80.3% capacity after 300 cycles", chunk.text) == 1.0
    assert ground_value(80.3, "80.3 % capacity after $3 0 0$ cycles", [chunk]).status == "pass"


def test_value_in_text_accepts_unit_conversions() -> None:
    assert value_in_text(130.0, "0.13 Ah/g")
    assert not value_in_text(130.0, "0.14 Ah/g")


@pytest.mark.parametrize(
    "quote",
    [
        "the DNa+ value of NNFM-CaTi (9.33 × 1e-11~cm2~s-1) is higher than that of NNFM",
        "D = 9.33 × 10-11 cm2/s",
        "D = 9.33×10^{−11} cm2 s−1",
        "D = 9.33*10^-11 cm2 s-1",
        "DNa+ = 9.33 e-11 cm2 s-1",
    ],
)
def test_value_in_text_reads_times_ten_notation(quote: str) -> None:
    """The coefficient and the exponent are reported as one number, not two.

    Papers write "9.33 × 10-11" as often as "9.33e-11"; read as separate literals the pair
    comes out as 9.33 / 10 / 11 and the correct value can never match.
    """
    assert value_in_text(9.33e-11, quote)
    assert value_in_text(9.33e-11, f"value: {quote}")


def test_value_in_text_still_separates_unrelated_numbers() -> None:
    assert not value_in_text(9.33e-11, "samples were held at 9.33 and 11 hours")
    assert not value_in_text(130.0, "a capacity of 1300 mAh/g")


def test_grounding_accepts_a_quote_the_model_abbreviated() -> None:
    """A "..."-elided quote must still ground if its fragments are really in the text.

    The prompt asks for a supporting quote and models elide what they do not need. Compared
    as one contiguous string such a quote can never clear the threshold, so a correct
    extraction was rejected for being abbreviated.
    """
    chunk = Chunk(
        "P1", 1, "text",
        "Co0.7Ni0.3HCF could deliver a discharge capacity of 137.0 mAh/g at the rates of "
        "0.5 C, respectively, while CoHCF only reaches 102.2 mAh/g under similar conditions.",
    )
    quote = "Co0.7Ni0.3HCF could deliver ... 137.0 ... mAh/g at the rates of ... 0.5 ... C"
    assert quote_similarity(quote, chunk.text) >= QUOTE_THRESHOLD
    assert ground_value(137.0, quote, [chunk]).status == "pass"


@pytest.mark.parametrize(
    "quote",
    [
        # value changed
        "Co0.7Ni0.3HCF could deliver ... 999.9 ... mAh/g at the rates of ... 0.5 ... C",
        # fragments in the wrong order
        "0.5 ... C ... deliver ... mAh/g",
        # stitched from unrelated sentences
        "The sample showed an extraordinary capacity ... while CoHCF only reaches 102.2",
        # invented
        "The sample showed an extraordinary capacity ... far beyond prior reports ... at 200 C",
    ],
)
def test_grounding_rejects_abbreviated_quotes_that_misrepresent_the_text(quote: str) -> None:
    chunk = Chunk(
        "P1", 1, "text",
        "Co0.7Ni0.3HCF could deliver a discharge capacity of 137.0 mAh/g at the rates of "
        "0.5 C, respectively, while CoHCF only reaches 102.2 mAh/g under similar conditions.",
    )
    assert quote_similarity(quote, chunk.text) < QUOTE_THRESHOLD


def test_abbreviated_quote_does_not_weaken_the_contiguous_check() -> None:
    """A plain quote with no ellipsis keeps the original strict behaviour."""
    chunk = Chunk("P1", 1, "text", "retains 80.3 % capacity after 300 cycles")
    assert quote_similarity("first discharge to 4.2 V then holds 60 % of it", chunk.text) < QUOTE_THRESHOLD


def test_material_quote_locator_requires_one_exact_source_chunk() -> None:
    quote = "The Mg-doped sample delivers 130 mAh/g at 1 C."
    first = Chunk("P1", 1, "text", quote)
    duplicate = Chunk("P1", 2, "text", quote)
    paraphrase = Chunk("P1", 3, "text", "The Mg doped sample reached 130 mAh per gram at 1 C.")
    assert exact_quote_chunk_ids(quote, [first]) == [first.chunk_id]
    assert exact_quote_chunk_ids(quote, [first, duplicate]) == [first.chunk_id, duplicate.chunk_id]
    assert exact_quote_chunk_ids(quote, [paraphrase]) == []
    assert exact_quote_chunk_ids("", [first]) == []


def test_normalize_value_and_plausibility() -> None:
    assert normalize_value("specific_capacity", 0.13, "Ah g-1") == (130.0, "mAh/g")
    assert normalize_value("specific_capacity", 130, "mAh g−1") == (130, "mAh/g")
    assert normalize_value("diffusion_coefficient", 1e-15, "m2/s") == (pytest.approx(1e-11), "cm2/s")
    assert plausibility("specific_capacity", 1300, "mAh/g") == "implausible"
    assert plausibility("specific_capacity", 130, "mAh/g") == ""
    assert normalize_current_density(1.0, "at 1 A g-1") == 1000.0
    assert normalize_current_density(20.0, "at 20 mA/g") == 20.0


# ── client ────────────────────────────────────────────────────────────────────


def _measurement(value: float, quote: str, **extra: object) -> dict[str, object]:
    return {
        "material_mention": "NMCP",
        "property": "specific_capacity",
        "value": value,
        "unit": "mAh/g",
        "value_raw": f"{value} mAh/g",
        "conditions": {"c_rate": 0.05, "voltage_low_V": 1.5, "voltage_high_V": 4.5, "cycle_number": None},
        "evidence_quote": quote,
        "modality": "text",
        **extra,
    }


def test_parse_extraction_keeps_valid_items_and_counts_invalid() -> None:
    content = "```json\n" + json.dumps(
        {
            "materials": [{"mention": "NMCP", "formula": "Na4MnCr(PO4)3", "dopants": None}],
            "measurements": [_measurement(130, "130 mAh/g"), {"property": "density", "value": 1}],
        }
    ) + "\n```"
    parsed = parse_extraction(content)
    assert len(parsed.extraction.measurements) == 1
    assert parsed.extraction.materials[0].dopants == []
    assert parsed.invalid_items == 1


def test_parse_extraction_accepts_only_explicit_undoped_control_records() -> None:
    parsed = parse_extraction(json.dumps({
        "materials": [],
        "measurements": [],
        "controls": [{
            "mention": "pristine NMCP", "formula": "Na4MnCr(PO4)3",
            "control_type": "explicit_undoped",
            "evidence_quote": "Pristine NMCP was used as the undoped control.",
        }],
    }))
    assert len(parsed.extraction.controls) == 1
    assert parsed.extraction.controls[0].control_type == "explicit_undoped"


@pytest.mark.parametrize(
    "payload",
    [{}, {"measurements": []}, {"materials": []},
     {"materials": None, "measurements": []},
     {"materials": [], "measurements": {}},
     {"materials": [], "measurements": ""}],
)
def test_response_schema_requires_both_explicit_arrays(payload) -> None:
    with pytest.raises(ValueError, match="arrays"):
        parse_extraction(json.dumps(payload))


def test_malformed_item_is_dropped_without_losing_valid_measurement() -> None:
    parsed = parse_extraction(json.dumps({
        "materials": ["not an object"],
        "measurements": [
            _measurement(130, "130 mAh/g"),
            _measurement(99, "99 mAh/g", conditions={"cycle_number": 50.9}),
            _measurement(98, "98 mAh/g", conditions="not an object"),
        ],
    }))
    assert [item.value for item in parsed.extraction.measurements] == [130]
    assert parsed.invalid_items == 3


class FakeBackend:
    def __init__(self, responses: list[object]) -> None:
        self.responses = list(responses)
        self.calls: list[list[dict[str, str]]] = []

    async def complete(self, messages: list[dict[str, str]]) -> tuple[str, dict[str, int]]:
        self.calls.append(messages)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return str(response), {"prompt_tokens": 100, "completion_tokens": 20}


def test_client_retries_transport_errors_and_bad_json() -> None:
    good = json.dumps({"materials": [], "measurements": [_measurement(130, "130 mAh/g")]})
    backend = FakeBackend([RuntimeError("503"), "not json", good])
    client = ExtractionClient(backend, max_retries=2, base_delay_s=0)
    result = asyncio.run(client.extract("sys", "user"))
    assert len(result.parsed.extraction.measurements) == 1
    assert result.attempts == 3
    assert result.usage == {"prompt_tokens": 200, "completion_tokens": 40}
    assert backend.calls[-1][-1]["content"].startswith("Your output could not be parsed")


class TruncatingBackend:
    """Returns JSON cut off mid-object, as a model does when it hits max_tokens."""

    def __init__(self) -> None:
        self.calls = 0

    async def complete(self, messages: list[dict[str, str]]) -> tuple[str, dict[str, object]]:
        self.calls += 1
        return '{"materials": [], "measurements": [{"value": 13', {
            "prompt_tokens": 100,
            "completion_tokens": 4096,
            "finish_reason": "length",
        }


def test_truncated_output_is_reported_not_retried() -> None:
    # Re-sending the same prompt would be cut off at the same token, only costing money.
    backend = TruncatingBackend()
    client = ExtractionClient(backend, max_retries=2, base_delay_s=0)
    result = asyncio.run(client.extract("sys", "user"))
    assert backend.calls == 1
    assert result.attempts == 1
    assert result.parsed.extraction.measurements == []
    assert "truncated" in result.parsed.errors[0]


def test_length_finish_is_failure_even_if_json_is_syntactically_complete() -> None:
    class LengthBackend:
        async def complete(self, messages):
            return json.dumps({"materials": [], "measurements": [_measurement(130, "130 mAh/g")]}), {
                "prompt_tokens": 100, "completion_tokens": 4096, "finish_reason": "length",
            }

    result = asyncio.run(ExtractionClient(LengthBackend(), base_delay_s=0).extract("sys", "user"))
    assert result.parsed.extraction.measurements == []
    assert result.attempts == 1
    assert "truncated" in result.parsed.errors[0]


# ── cache + runner end-to-end ─────────────────────────────────────────────────


def _settings(tmp_path: Path) -> ExtractionSettings:
    return ExtractionSettings(
        _env_file=None,  # type: ignore[call-arg]
        model="fake-model",
        api_key="x",
        batch_char_budget=100000,
        concurrency=2,
        cache_path=str(tmp_path / "cache.sqlite3"),
    )


def test_cache_round_trip(tmp_path: Path) -> None:
    cache = ResponseCache(tmp_path / "c.sqlite3")
    key = cache_key("m", "v1", "sys", "user")
    assert cache.get(key) is None
    cache.put(key, "{}", {"prompt_tokens": 1}, model="m", prompt_version="v1")
    assert cache.get(key) == ("{}", {"prompt_tokens": 1})
    assert cache_key("m", "v2", "sys", "user") != key


def test_runner_end_to_end_with_grounding_dedup_and_cache(tmp_path: Path) -> None:
    response = json.dumps(
        {
            "materials": [{"mention": "NMCP", "formula": "Na4MnCr(PO4)3", "family_hint": "polyanion"}],
            "measurements": [
                _measurement(130, "discharge capacity of 130 mAh/g at C/20"),
                _measurement(130, "NMCP delivers a discharge capacity of 130 mAh/g"),  # duplicate
                _measurement(98, "| 1C | 98 |", modality="table"),
                _measurement(155, "an invented sentence with 155 mAh/g"),  # fabricated
                {
                    **_measurement(88, "88% capacity retention after 20 cycles"),
                    "property": "capacity_retention",
                    "unit": "%",
                    "conditions": {"cycle_number": 20},
                },
            ],
        }
    )
    settings = _settings(tmp_path)
    cache = ResponseCache(settings.cache_path)
    backend = FakeBackend([response])
    runner = ExtractionRunner(ExtractionClient(backend, base_delay_s=0), settings, cache=cache, run_id="t1")
    [result] = asyncio.run(runner.run([PaperInput("P900", PAPER)]))

    by_value = {record.value: record for record in result.measurements}
    assert set(by_value) == {130, 98, 155, 88}
    assert runner.stats.duplicates_removed == 1
    assert by_value[130].formula == "Na4MnCr(PO4)3"
    assert by_value[130].grounding_status == "pass"
    assert by_value[98].modality == "table" and by_value[98].grounding_status == "pass"
    assert by_value[155].grounding_status == "fail"
    assert by_value[88].modality == "caption" and by_value[88].cycle_number == 20

    paths = write_run_outputs(tmp_path / "run", [result], {"run_id": "t1"})
    grounded = [json.loads(line) for line in paths["grounded"].read_text().splitlines()]
    assert {row["value"] for row in grounded} == {130, 98, 88}

    # Second run: served from cache, no backend call.
    rerun = ExtractionRunner(ExtractionClient(FakeBackend([]), base_delay_s=0), settings, cache=cache, run_id="t2")
    [cached] = asyncio.run(rerun.run([PaperInput("P900", PAPER)]))
    assert rerun.stats.cache_hits == rerun.stats.batches == 1 and rerun.stats.api_calls == 0
    assert {r.value for r in cached.measurements} == set(by_value)


def test_runner_writes_separate_unverified_paper_scoped_observation_sidecars(tmp_path: Path) -> None:
    material_quote = "The Mg-doped NMCP sample delivers 130 mAh/g at 1 C."
    control_quote = "Pristine NMCP was used as the undoped control and delivers 120 mAh/g."
    paper = f"# Results\n\n{material_quote}\n\n{control_quote}\n"
    response = json.dumps({
        "materials": [{
            "mention": "Mg-NMCP", "formula": "Na4MnCr(PO4)3", "family_hint": "polyanion",
            "dopants": ["Mg"], "evidence_quote": material_quote,
        }],
        "controls": [{
            "mention": "pristine NMCP", "formula": "Na4MnCr(PO4)3",
            "control_type": "explicit_undoped", "evidence_quote": control_quote,
        }],
        "measurements": [],
    })
    settings = _settings(tmp_path)
    runner = ExtractionRunner(ExtractionClient(FakeBackend([response]), base_delay_s=0), settings, run_id="r4b")
    [result] = asyncio.run(runner.run([PaperInput("P900", paper)]))

    assert len(result.materials) == 1  # existing ML-facing output remains the same shape
    [material_observation] = result.material_observations
    [control_observation] = result.control_observations
    assert material_observation.source_match_status == "unique_exact"
    assert material_observation.source_chunk_id in material_observation.input_chunk_ids
    assert material_observation.claim_status == "candidate_only"
    assert material_observation.dopant_support_status == "not_assessed"
    assert control_observation.source_match_status == "unique_exact"
    assert control_observation.claim_status == "candidate_only"
    assert control_observation.control_support_status == "not_assessed"

    paths = write_run_outputs(tmp_path / "run", [result], {"run_id": "r4b"})
    material_rows = [json.loads(line) for line in paths["material_observations"].read_text().splitlines()]
    control_rows = [json.loads(line) for line in paths["control_observations"].read_text().splitlines()]
    old_material_rows = [json.loads(line) for line in paths["materials"].read_text().splitlines()]
    manifest = json.loads(paths["manifest"].read_text())
    assert len(material_rows) == len(control_rows) == len(old_material_rows) == 1
    assert "chunk_id" not in old_material_rows[0]
    assert manifest["material_observations_count"] == 1
    assert manifest["control_observations_count"] == 1


def test_choose_formula_prefers_parseable_sodium_formula() -> None:
    # Router abbreviation garbled by MinerU ("0.802" = "0.8O2" misread) vs model's formula.
    assert choose_formula(["Mg0.2Mn0.802", "Na0.67Mg0.2Mn0.8O2"]) == "Na0.67Mg0.2Mn0.8O2"
    assert choose_formula(["NVP", "Na3V2(PO4)3"]) == "Na3V2(PO4)3"
    assert choose_formula(["NVP"]) is None


def _rec(value: float, **conditions: object) -> MeasurementRecord:
    return MeasurementRecord.model_validate(
        {"paper_id": "P1", "material_mention": "NMZMO", "property": "specific_capacity",
         "value": value, "grounding_status": "pass", **conditions}
    )


def test_dedupe_merges_restatements_but_keeps_conflicting_conditions() -> None:
    records = [
        _rec(233, c_rate=0.1, voltage_low_V=1.5, voltage_high_V=4.5),
        _rec(233, c_rate=0.1, voltage_low_V=1.5, voltage_high_V=4.5, cycle_number=1),  # more complete
        _rec(233, c_rate=5.0),  # same value, conflicting C-rate -> separate measurement
        _rec(125, c_rate=5.0),
    ]
    kept, removed = dedupe_measurements(records)
    assert removed == 1
    assert len(kept) == 3
    first = next(r for r in kept if r.value == 233 and r.c_rate == 0.1)
    assert first.cycle_number == 1


@pytest.mark.parametrize(
    ("property_name", "values"),
    [
        ("diffusion_coefficient", (1e-11, 2e-9)),
        ("specific_capacity", (100.00001, 100.00002)),
    ],
)
def test_dedupe_preserves_distinct_values_at_their_reported_scale(
    property_name: str, values: tuple[float, float]
) -> None:
    records = [
        _rec(value, property=property_name, c_rate=1.0)
        for value in (*values, values[0])
    ]
    kept, removed = dedupe_measurements(records)
    assert removed == 1
    assert {record.value for record in kept} == set(values)


def test_dedupe_still_merges_unit_conversion_floating_point_noise() -> None:
    kept, removed = dedupe_measurements([_rec(0.1123 * 1000), _rec(112.3, c_rate=1.0)])
    assert removed == 1
    assert len(kept) == 1 and kept[0].c_rate == 1.0


def test_merge_materials_fills_missing_fields() -> None:
    materials = [
        MaterialRecord(paper_id="P1", mention="NMMO", formula="Mg0.2Mn0.802", family="layered_oxide"),
        MaterialRecord(paper_id="P1", mention="NMMO", synthesis_method="sol-gel", structure_type="P2"),
    ]
    [merged] = merge_materials(materials, {"nmmo": "Na0.67Mg0.2Mn0.8O2"})
    assert merged.formula == "Na0.67Mg0.2Mn0.8O2"
    assert merged.synthesis_method == "sol-gel" and merged.structure_type == "P2"


def test_runner_modality_filter_for_ablation_b(tmp_path: Path) -> None:
    backend = FakeBackend([json.dumps({"materials": [], "measurements": []})])
    runner = ExtractionRunner(
        ExtractionClient(backend, base_delay_s=0), _settings(tmp_path), modalities=frozenset({"text"})
    )
    asyncio.run(runner.run([PaperInput("P900", PAPER)]))
    sent = backend.calls[0][-1]["content"]
    assert "[TEXT #" in sent and "[TABLE #" not in sent and "[CAPTION #" not in sent


def test_grounding_ignores_mineru_ligature_glyphs() -> None:
    """MinerU encodes "fi" from embedded fonts as U+E103; a quoting model writes U+FB01.

    Without normalisation the same sentence scores 0.867 and a correct extraction is
    downgraded to ``partial`` (and dropped by the runner, which keeps only ``pass``).
    """
    pua = chr(0xE103)
    ligature = chr(0xFB01)
    source = (
        "the discharge speci<sup>" + pua + "</sup>c capacities are 80.1, 90.1, and "
        "100.3 mAh g<sup>" + pua + "</sup>1 at 0.1, 0.2, and 0.5 C, respectively"
    )
    quote = (
        "discharge speci" + ligature + "c capacities are 80.1, 90.1, and 100.3 mAh g-1 "
        "at 0.1, 0.2, and 0.5 C, respectively"
    )
    chunk = Chunk("P089", 1, "text", source)
    assert quote_similarity(quote, chunk.text) >= QUOTE_THRESHOLD
    for value in (80.1, 90.1, 100.3):
        assert ground_value(value, quote, [chunk]).status == "pass"


class AlwaysFailingBackend:
    """Every call exhausts its retries, as a batch does when the endpoint is down."""

    async def complete(self, messages):  # noqa: ANN001
        raise TimeoutError("Request timed out.")


def test_one_failed_batch_does_not_lose_the_rest_of_the_run(tmp_path: Path) -> None:
    """A transport failure that outlives the retries must not abort the round.

    The whole-corpus run is one process over hundreds of papers; before this was caught in
    ``_call``, a single ``APITimeoutError`` propagated out of ``asyncio.gather`` and took
    the other 119 papers with it, and the driver then saw "no progress" and stopped.
    """
    good = json.dumps({"materials": [], "measurements": [_measurement(130, "130 mAh/g")]})
    settings = _settings(tmp_path)
    runner = ExtractionRunner(
        ExtractionClient(AlwaysFailingBackend(), max_retries=0, base_delay_s=0),
        settings,
        run_id="t_fail",
    )
    [result] = asyncio.run(runner.run([PaperInput("P900", PAPER)]))
    assert result.paper_id == "P900" and result.measurements == []
    assert runner.stats.failed_batches >= 1 and runner.stats.errors
    assert [failure["paper_id"] for failure in runner.stats.failed_papers] == ["P900"]

    # The same runner over a healthy backend still returns the other papers' records.
    healthy = ExtractionRunner(ExtractionClient(FakeBackend([good]), base_delay_s=0), settings, run_id="t_ok")
    [ok] = asyncio.run(healthy.run([PaperInput("P901", PAPER)]))
    assert {record.value for record in ok.measurements} == {130}


def test_partial_paper_is_requeued_once_and_successful_batches_remain_cached(tmp_path: Path) -> None:
    paper = PaperInput(
        "P902",
        "# Results\n\nNMCP delivers 130 mAh/g at 1 C.\n\n"
        "NMCP delivers 98 mAh/g at 2 C.\n\nNMCP delivers 88 mAh/g at 3 C.",
    )
    good = json.dumps({"materials": [], "measurements": [_measurement(130, "130 mAh/g")]})

    class PartlyFailingBackend:
        async def complete(self, messages):  # noqa: ANN001
            if "130 mAh/g" in messages[-1]["content"]:
                return good, {"prompt_tokens": 100, "completion_tokens": 20}
            raise TimeoutError("Request timed out.")

    settings = _settings(tmp_path).model_copy(update={"batch_char_budget": 1})
    cache = ResponseCache(settings.cache_path)
    runner = ExtractionRunner(
        ExtractionClient(PartlyFailingBackend(), max_retries=0, base_delay_s=0),
        settings,
        cache=cache,
    )
    [partial] = asyncio.run(runner.run([paper]))
    assert [record.value for record in partial.measurements] == [130]
    assert runner.stats.failed_batches == 2
    assert [failure["paper_id"] for failure in runner.stats.failed_papers] == ["P902"]
    manifest = runner.stats.as_dict(settings)
    assert manifest["papers_failed"] == 1
    assert manifest["postprocess_version"] == "r2_integrity_v1"

    # The driver requeues the paper; only missing batches should reach the backend.
    backend = FakeBackend([
        json.dumps({"materials": [], "measurements": [_measurement(value, f"{value} mAh/g")]})
        for value in (98, 88)
    ])
    rerun = ExtractionRunner(
        ExtractionClient(backend, max_retries=0, base_delay_s=0), settings, cache=cache
    )
    [complete] = asyncio.run(rerun.run([paper]))
    assert {record.value for record in complete.measurements} == {130, 98, 88}
    assert rerun.stats.cache_hits == 1 and len(backend.calls) == 2
    assert rerun.stats.failed_batches == 0 and rerun.stats.failed_papers == []


@pytest.mark.parametrize("truncated", [False, True])
def test_runner_marks_unparseable_or_truncated_batches_as_incomplete(
    tmp_path: Path, truncated: bool
) -> None:
    backend = TruncatingBackend() if truncated else FakeBackend(["not json"])
    settings = _settings(tmp_path)
    runner = ExtractionRunner(
        ExtractionClient(backend, max_retries=0, base_delay_s=0), settings
    )
    [result] = asyncio.run(runner.run([PaperInput("P900", PAPER)]))
    assert result.measurements == []
    assert runner.stats.api_calls == 1
    assert runner.stats.failed_batches == 1
    assert [failure["paper_id"] for failure in runner.stats.failed_papers] == ["P900"]


def test_runner_accepts_a_valid_empty_batch_without_requeueing_it(tmp_path: Path) -> None:
    runner = ExtractionRunner(
        ExtractionClient(FakeBackend(['{"materials": [], "measurements": []}']), base_delay_s=0),
        _settings(tmp_path),
    )
    [result] = asyncio.run(runner.run([PaperInput("P900", PAPER)]))
    assert result.measurements == []
    assert runner.stats.failed_batches == 0 and runner.stats.failed_papers == []
