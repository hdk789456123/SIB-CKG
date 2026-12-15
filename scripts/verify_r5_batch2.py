"""Read frozen R5 decisions and independently check references and sensitivity."""

import csv
import hashlib
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.infrastructure.eval.numeric_contract import validate_numeric_reference  # noqa: E402
from backend.infrastructure.eval.qa_eval import BenchmarkItem  # noqa: E402
from scripts.run_controlled_qa import check_review  # noqa: E402

OUT = ROOT / "data/benchmark/v2"
GOLD = ROOT / "data/gold/versions/r0-final-20261215-v1"


def read(path):
    return json.loads(path.read_text())


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    manifest = read(OUT / "freeze_manifest.json")
    for path, digest in manifest["input_sha256"].items():
        assert sha(ROOT / path) == digest, path
    original = rows(OUT / "candidates.csv")
    ds = rows(OUT / "candidate_decisions.csv")
    assert len(ds) == len({d["benchmark_id"] for d in ds}) == len(original) == 131
    by_id = {r["benchmark_id"]: r for r in original}
    assert Counter(d["结论"] for d in ds) == {"采纳": 118, "排除": 13}
    for d in ds:
        assert json.loads(d["原值"]) == by_id[d["benchmark_id"]]
        assert d["理由"].strip() and d["审核方式"] == "AI辅助审核"
    all_items = []
    for split, n, clean in [("dev", 29, 27), ("test", 95, 78)]:
        path = OUT / f"{split}.jsonl"
        items = [json.loads(line) for line in path.read_text().splitlines()]
        assert len(items) == n and sha(path) == manifest["splits"][split]["sha256"]
        assert sum(not item["scientific_ambiguity"] for item in items) == clean
        assert check_review(OUT / f"{split}.review.json", path)["reviewed_items"] == n
        assert all(item["verified"] == 1 and item["split"] == split for item in items)
        all_items += items
    assert len(all_items) == len({item["id"] for item in all_items}) == 124
    assert len({item["question"] for item in all_items}) == 124
    assert Counter(item["category"] for item in all_items) == {"numeric": 53, "aggregate": 16, "mechanism": 6, "unanswerable": 30, "multihop": 19}
    assert {item["id"] for item in all_items} == {d["benchmark_id"] for d in ds if d["结论"] == "采纳"} | {f"C{i:03d}" for i in range(1, 7)}
    membership = rows(GOLD / "sensitivity_membership.csv")
    ambiguities = {r["record_id"] for r in membership}
    provenance = [json.loads(line) for line in (GOLD / "measurement_provenance.jsonl").read_text().splitlines()]
    gold = {p["record_id"]: r for p, r in zip(provenance, rows(GOLD / "measurements.csv"), strict=True)}
    for item in all_items:
        model = BenchmarkItem.model_validate(item)
        assert item["review_method"] == "AI辅助审核" and item["review_entry"] == "AI-R5-001"
        assert not re.search(r"\bP\d{3,4}\b", item["question"])
        assert item["scientific_ambiguity"] == bool(set(item["source_record_ids"]) & ambiguities)
        assert item["rubric"] and all(str(point).strip() for point in item["rubric"])
        if item["category"] == "numeric":
            ref, error = validate_numeric_reference(model)
            assert error is None and len(item["source_record_ids"]) == 1
            r = gold[item["source_record_ids"][0]]
            assert ref["material"] == r["material_mention"] and ref["property"] == r["property"]
            assert ref["unit"] == r["unit"] and ref["value"] == float(r["value"])
            expected_conditions = {k: float(r[k]) for k in ["c_rate", "current_density_mA_g", "voltage_low_V", "voltage_high_V", "cycle_number", "temperature_C"] if r[k]}
            assert ref["conditions"] == expected_conditions
        elif item["category"] == "aggregate":
            rs = [gold[rid] for rid in item["source_record_ids"]]
            if item.get("answer_format") == "rank":
                assert len(rs) == 3 and "Rank only these entries" in item["question"]
                score = {r["material_mention"]: float(r["value"]) for r in rs}
                assert item["expected_ranking"] == [[name for name, value in score.items() if value == level] for level in sorted(set(score.values()), reverse=True)]
            else:
                assert len(rs) == 2 and math.isclose(item["expected_value"], abs(float(rs[0]["value"]) - float(rs[1]["value"])), abs_tol=1e-9)
                assert rs[0]["material_mention"] == rs[1]["material_mention"]
                assert rs[0]["temperature_C"] == rs[1]["temperature_C"]
        elif item["category"] == "multihop":
            assert item["expected_papers"] == sorted({gold[rid]["paper_id"] for rid in item["source_record_ids"]})
        elif item["category"] == "unanswerable":
            assert item["answerable"] is False and item["question"].startswith("Using evidence available in the parsed literature corpus")
    sources = read(OUT / "item_sources.json")
    for a in sources["mechanism_anchors"]:
        source_path = ROOT / f"outputs/audit/20261215-r0-full-source-review/inputs/{a['paper_id']}.json"
        paper = read(source_path)
        s = next(s for s in paper["sources"] if s["source_id"] == f"pdf:{a['physical_page']}")
        assert s["text"][a["start"]:a["end"]] == a["quote"] and len(a["quote"]) >= 20
    assert len({a["benchmark_id"] for a in sources["mechanism_anchors"]}) == 6
    assert len(rows(OUT / "mechanism_decisions.csv")) == 6
    absent = read(OUT / "refusal_scope.json")
    assert absent["exit_code"] == 1 and absent["stdout"] == "" and len(absent["formulas"]) == 30
    assert manifest["both_sensitivity_scopes_required"] is True and manifest["human_judge_calibrated"] is False
    print("candidate_coverage=131/131; adopted=118; excluded=13; mechanism_templates=6; frozen=124; verified_1=124")
    print("dev_all=29; dev_excluding_ambiguity=27; test_all=95; test_excluding_ambiguity=78; missing_categories=0")
    print("numeric_contracts_checked=53; aggregate_contracts_checked=16; mechanism_source_records=6; refusal_scope_formulas=30; human_review_claims=0")


if __name__ == "__main__":
    main()
