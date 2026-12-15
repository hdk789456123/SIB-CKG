from __future__ import annotations

import importlib

import pytest

from backend.infrastructure.ingestion.llm_extraction.router import route_paper
from backend.infrastructure.ingestion.text_normalization import normalize_scientific_text


def _units():
    return importlib.import_module("backend.infrastructure.ingestion.llm_extraction.unit_markup")


def _policy():
    return importlib.import_module("backend.infrastructure.ingestion.llm_extraction.routing_policy")


@pytest.mark.parametrize(("raw", "expected"), [
    ("107 mA h g<sup>-1</sup>", "107 mAh/g"),
    ("65 mAhg<sup>−1</sup>", "65 mAh/g"),
    ("130 mAh·g<sup>&minus;1</sup>", "130 mAh/g"),
    ("0.13 A h g<sup>− 1</sup>", "0.13 Ah/g"),
    ("20 mA g<SUP class='power'>-1</SUP>", "20 mA/g"),
    ("1 A g<sup>-1</sup>", "1 A/g"),
    ("300 W h kg<sup>−1</sup>", "300 Wh/kg"),
    ("D=2.5e-11 cm<sup>2</sup> s<sup>−1</sup>", "D=2.5e-11 cm2/s"),
    ("D=2.5e-11 cm2·s<sup>-1</sup>", "D=2.5e-11 cm2/s"),
])
def test_complete_html_unit_markup_preserves_number_and_unit_scale(raw, expected):
    result = _units().rewrite_html_units(raw)
    assert result.text == expected
    assert len(result.replacements) == 1
    replacement = result.replacements[0]
    assert raw[replacement.start:replacement.end] == replacement.original
    assert result.text == raw[:replacement.start] + replacement.replacement + raw[replacement.end:]
    assert _units().rewrite_html_units(result.text).replacements == ()


@pytest.mark.parametrize("raw", [
    "Ni<sup>2+</sup> and Na<sup>+</sup>",
    "Na<sub>3</sub>V<sub>2</sub>(PO<sub>4</sub>)<sub>3</sub>",
    "citation<sup>1-3</sup>",
    "107 mAh g<sup>−</sup>",
    "107 mAh g<sup>2</sup>",
    "107 mAh g<sup><b>-1</b></sup>",
    "2.5 × 10<sup>-11</sup>",
    "20 µA g<sup>-1</sup>",
    "20 MAh g<sup>-1</sup>",
])
def test_ambiguous_exponents_charges_citations_and_unhandled_prefixes_are_not_guessed(raw):
    result = _units().rewrite_html_units(raw)
    assert result.text == raw and not result.replacements


def test_candidate_recovers_html_capacity_without_changing_old_normalization_or_route():
    raw = "# Abstract\n\nInitial discharge capacity is 107 mA h g<sup>-1</sup>; reversible capacity is 65 mA h g<sup>-1</sup>."
    assert "<sup>" in normalize_scientific_text(raw)
    assert not route_paper("P2182", raw).chunks
    candidate = _policy().route_with_policy("P2182", raw, policy="section_units_v3")
    assert len(candidate.chunks) == 1
    assert "107 mAh/g" in candidate.chunks[0].text and "65 mAh/g" in candidate.chunks[0].text
    assert not _policy().route_with_policy("P2182", raw, policy="legacy_v1").chunks


def test_candidate_composes_section_filter_and_units_without_rescuing_reference_prose():
    raw = "# Acknowledgements\n\n107 mA h g<sup>-1</sup> grant.\n\n# Results\n\n65 mA h g<sup>-1</sup>.\n\n# References\n\n999 mA h g<sup>-1</sup> citation."
    routed = _policy().route_with_policy("P1", raw, policy="section_units_v3")
    text = " ".join(c.text for c in routed.chunks)
    assert "65 mAh/g" in text and "107" not in text and "999" not in text


def test_multiple_replacement_source_intervals_are_original_offsets():
    raw = "107 mA h g<sup>-1</sup>, 1 A g<sup>-1</sup>."
    result = _units().rewrite_html_units(raw)
    previous = 0
    parts = []
    for item in result.replacements:
        assert previous <= item.start < item.end
        parts += [raw[previous:item.start], item.replacement]
        previous = item.end
    parts.append(raw[previous:])
    assert "".join(parts) == result.text == "107 mAh/g, 1 A/g."


def test_unknown_policy_is_rejected():
    with pytest.raises(ValueError, match="unknown routing policy"):
        _policy().route_with_policy("P1", "118 mAh/g", policy="latest")
