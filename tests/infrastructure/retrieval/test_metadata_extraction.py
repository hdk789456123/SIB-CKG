from __future__ import annotations

from backend.infrastructure.retrieval.metadata_extraction import extract_metadata


def test_extract_metadata_filters_common_figure_words_from_formulas() -> None:
    metadata = extract_metadata(
        "As shown in Fig. 3b, Figure 4 compares Alt text from Previous work on NaFePO4."
    )

    assert "NaFePO4" in metadata["formulas"]
    assert "Fig" not in metadata["formulas"]
    assert "Figure" not in metadata["formulas"]
    assert "Alt" not in metadata["formulas"]
    assert "Previous" not in metadata["formulas"]


def test_extract_metadata_collects_core_retrieval_metrics() -> None:
    metadata = extract_metadata(
        "NaFePO4 delivers 120 mAh g-1 with 92% retention after 100 cycles at 2 C and 25 °C."
    )

    assert metadata["material_system"] == "sodium-ion"
    assert metadata["formulas"] == ["NaFePO4"]
    assert metadata["max_capacity_mAh_g"] == 120.0
    assert metadata["best_retention_pct"] == 92.0
    assert metadata["max_c_rate"] == 2.0
    assert metadata["max_cycle_count"] == 100
    assert metadata["temperature_c"] == 25.0


def test_extract_metadata_retention_prefers_retention_context_over_other_percentages() -> None:
    metadata = extract_metadata(
        "NaFePO4 shows initial Coulombic efficiency 95% and capacity retention 80% after 100 cycles."
    )

    assert metadata["best_retention_pct"] == 80.0


def test_extract_metadata_does_not_confuse_plain_celsius_with_c_rate() -> None:
    metadata = extract_metadata("NaFePO4 was tested at 25 C for 100 cycles.")

    assert metadata["max_c_rate"] is None
    assert metadata["temperature_c"] == 25.0


def test_extract_metadata_recognizes_retains_verb_form_as_retention_signal() -> None:
    metadata = extract_metadata("NaFePO4 retains 90% after 100 cycles.")

    assert metadata["best_retention_pct"] == 90.0


def test_extract_metadata_preserves_high_c_rate_when_rate_word_is_present() -> None:
    metadata = extract_metadata("NaFePO4 delivered 110 mAh g-1 at 20 C rate after 100 cycles.")

    assert metadata["max_c_rate"] == 20.0
    assert metadata["temperature_c"] is None


def test_extract_metadata_uses_context_to_keep_high_plain_c_as_c_rate() -> None:
    metadata = extract_metadata("NaFePO4 delivered 110 mAh g-1 at 15 C after 100 cycles.")

    assert metadata["max_c_rate"] == 15.0
    assert metadata["temperature_c"] is None


def test_extract_metadata_keeps_retention_sentence_plain_c_as_temperature() -> None:
    metadata = extract_metadata("NaFePO4 shows 80% retention at 25 C.")

    assert metadata["max_c_rate"] is None
    assert metadata["temperature_c"] == 25.0


def test_extract_metadata_keeps_capacity_sentence_plain_c_as_temperature_without_rate_cues() -> None:
    metadata = extract_metadata("NaFePO4 discharge capacity is 110 mAh g-1 at 25 C.")

    assert metadata["max_c_rate"] is None
    assert metadata["temperature_c"] == 25.0


def test_extract_metadata_recognizes_cathode_specific_schema_fields() -> None:
    metadata = extract_metadata(
        "Mg-doped P2 layered oxide Na0.67Mn0.9Mg0.1O2 was prepared by solid-state reaction, "
        "characterized by XRD and SEM, and delivered 156 mAh g-1 with 89% retention after 120 cycles in 2.0-4.2 V."
    )

    assert metadata["cathode_family"] == "layered oxide"
    assert metadata["structure_type"] == "P2"
    assert metadata["dopant"] == "Mg"
    assert metadata["voltage_window"] == "2.0-4.2 V"
    assert metadata["synthesis_method"] == "solid-state reaction"
    assert metadata["characterization_method"] == "XRD; SEM"
