from __future__ import annotations

import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BENCHMARK_PATH = PROJECT_ROOT / "data" / "benchmark" / "qa_benchmark.jsonl"
RAW_SAMPLE_PATH = PROJECT_ROOT / "data" / "raw" / "sample_sib_ckg_cathodes.md"
SAMPLE_SOURCE = "sample_sib_ckg_cathodes.md"
EXPECTED_CATEGORIES = {
    "factual",
    "comparison",
    "summary",
    "curve_interpretation",
    "evidence_traceability",
}
FORBIDDEN_TERMS = ("hard carbon", "anode", "electrolyte")
POSITIVE_ANCHORS = (
    "cathode",
    "layered oxide",
    "layered oxides",
    "polyanionic",
    "prussian blue",
    "high-voltage",
    "high voltage",
    "plateau",
    "traceability",
    "stability",
    "cycling",
    "retention",
)
REQUIRED_FIELDS = {
    "category",
    "question",
    "ground_truth",
    "required_terms",
    "expected_terms",
    "expected_sources",
}


def _load_records() -> list[dict[str, object]]:
    records: list[dict[str, object]] = []
    with BENCHMARK_PATH.open(encoding="utf-8") as fh:
        for line_no, raw_line in enumerate(fh, start=1):
            line = raw_line.strip()
            if not line:
                continue
            payload = json.loads(line)
            assert isinstance(payload, dict), f"Line {line_no} must be a JSON object."
            records.append(payload)
    return records


def _load_raw_sample_text() -> str:
    return RAW_SAMPLE_PATH.read_text(encoding="utf-8").lower()


def test_benchmark_dataset_contract_matches_cathode_casebook() -> None:
    records = _load_records()
    raw_text = _load_raw_sample_text()

    assert len(records) == 10, "Benchmark should contain exactly 10 curated examples."
    assert {record["category"] for record in records} == EXPECTED_CATEGORIES

    category_counts: dict[str, int] = {category: 0 for category in EXPECTED_CATEGORIES}

    for index, record in enumerate(records, start=1):
        assert REQUIRED_FIELDS.issubset(record), f"Record {index} is missing required fields."

        category = record["category"]
        assert category in EXPECTED_CATEGORIES, f"Record {index} has unexpected category: {category!r}"
        category_counts[category] += 1

        required_terms = record["required_terms"]
        expected_terms = record["expected_terms"]
        assert isinstance(required_terms, list) and required_terms, f"Record {index} required_terms must be a non-empty list."
        assert isinstance(expected_terms, list) and expected_terms, f"Record {index} expected_terms must be a non-empty list."
        assert all(isinstance(term, str) and term.strip() for term in required_terms), (
            f"Record {index} required_terms must contain only non-empty strings."
        )
        assert all(isinstance(term, str) and term.strip() for term in expected_terms), (
            f"Record {index} expected_terms must contain only non-empty strings."
        )

        question = str(record["question"]).lower()
        for forbidden_term in FORBIDDEN_TERMS:
            assert forbidden_term not in question, f"Record {index} question leaks {forbidden_term!r}."

        merged_text = " ".join(
            [
                str(record["question"]),
                str(record["ground_truth"]),
                " ".join(str(item) for item in record["required_terms"]),
                " ".join(str(item) for item in record["expected_terms"]),
            ]
        ).lower()
        assert any(anchor in merged_text for anchor in POSITIVE_ANCHORS), (
            f"Record {index} must stay on the cathode mainline."
        )

        expected_sources = record["expected_sources"]
        assert isinstance(expected_sources, list), f"Record {index} expected_sources must be a list."
        assert SAMPLE_SOURCE in expected_sources, f"Record {index} must cite {SAMPLE_SOURCE!r}."

        for term in required_terms + expected_terms:
            term_text = term.lower()
            assert term_text in raw_text, f"Record {index} term {term!r} must align with the raw sample text."

    assert all(count == 2 for count in category_counts.values()), "Each category must appear exactly twice."
