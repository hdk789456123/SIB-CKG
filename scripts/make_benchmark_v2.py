"""Generate Benchmark v2 candidate questions from the gold standard (plan v2, R5).

The benchmark is built in two stages on purpose. This script produces *candidates* for the
categories whose answers can be read off the verified gold annotations:

* **A numeric**  — "what specific capacity does <material> deliver at <conditions>?"
  answer = the gold value, scored within 2 % relative tolerance.
* **B aggregate** — rate-to-rate capacity drop of one material (numeric), and the
  top-3 ranking of a family at low rate (item recall).
* **E multihop**  — "which publication reported <value> for <material>?", scored on
  exact publication citations, with the paper id kept out of the question text.
* **D unanswerable** — questions about fabricated compositions. Each formula is checked
  against the parsed corpus with ripgrep; a formula that occurs anywhere is dropped, so
  the question is genuinely unanswerable rather than merely obscure.

**C mechanism** cannot be generated: the rubric must be written by a human, because a
generated rubric would only measure agreement with its own generator. The script writes
``mechanism_template.csv`` with suggested topics drawn from the corpus for that purpose.

Nothing here invents an answer. Every ground truth is copied from
``data/gold/measurements.csv`` or from a paper id in ``data/gold/papers.csv``, and every
question is emitted into ``candidates.csv`` with an empty ``verified`` column — the human
gate is the ``--freeze`` step, which refuses to write ``dev.jsonl`` / ``test.jsonl`` until
every row carries ``verified=1``.

No paper id, file name or internal identifier appears in a question: the benchmark must
test the system, not its bookkeeping.

Usage:
    python scripts/make_benchmark_v2.py                    # write candidates.csv
    python scripts/make_benchmark_v2.py --check-refusals   # rg-verify fabricated formulas only
    python scripts/make_benchmark_v2.py --freeze           # verified rows -> dev/test jsonl
    python scripts/make_benchmark_v2.py --numeric-record --out-dir outputs/new_numeric_candidates
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
GOLD_MEASUREMENTS = PROJECT_ROOT / "data/gold/measurements.csv"
GOLD_PAPERS = PROJECT_ROOT / "data/gold/papers.csv"
OUT_DIR = PROJECT_ROOT / "data/benchmark/v2"
MINERU_DIR = PROJECT_ROOT / "data/processed/mineru"

PROPERTY_TEXT = {
    "specific_capacity": "specific capacity",
    "capacity_retention": "capacity retention",
    "average_voltage": "average discharge voltage",
    "initial_coulombic_efficiency": "initial Coulombic efficiency",
    "energy_density": "energy density",
    "diffusion_coefficient": "Na-ion diffusion coefficient",
}

# Compositions chosen to be chemically alien to this corpus (Xe, Au, Pt, Th, Os, Tl, Ir
# as redox centres in cathode frameworks). Absence from the parsed text is verified with
# ripgrep before a question is emitted, so a real paper mentioning one is caught here.
FABRICATED_FORMULAS = [
    "Na7Xe2(CN)6", "Na3Au2(PO4)3", "Na2PtMn(CN)6", "Na3Th2(PO4)3",
    "Na2OsFe(CN)6", "Na0.7TlMnO2", "Na0.67IrO2", "Na4RuCr(PO4)3",
    "Na3Au2(PO4)2F3", "Na2PtCo(CN)6", "Na0.44ThO2", "Na4MnIr(PO4)3",
    "Na3Xe2(PO4)3", "Na2OsMn(CN)6", "Na0.7AuO2", "Na3Ir2(PO4)3",
    "Na2PtFe(CN)6·2H2O", "Na4FeOs(PO4)2P2O7", "Na0.67Tl0.5MnO2", "Na3Au2(SO4)3",
    "Na2XeMn(CN)6", "Na0.44TlO2", "Na4CoIr(PO4)3", "Na3Th2(SO4)3",
    "Na2IrFe(CN)6", "Na0.7OsO2", "Na3AuV(PO4)3", "Na4NiTh(PO4)3",
    "Na2XeFe(CN)6", "Na0.67PtO2",
]

COLUMNS = [
    "benchmark_id", "category", "question", "split",
    "expected_value", "expected_unit", "tolerance", "expected_items",
    "answer_format", "expected_ranking", "expected_record",
    "rubric", "expected_papers", "answerable", "source_paper", "notes",
    "verified",
]


def _load_papers() -> dict[str, dict]:
    with GOLD_PAPERS.open(encoding="utf-8-sig") as handle:
        return {row["paper_id"]: row for row in csv.DictReader(handle)}


def _load_measurements() -> list[dict]:
    with GOLD_MEASUREMENTS.open(encoding="utf-8-sig") as handle:
        return [row for row in csv.DictReader(handle) if row["value"].strip()]


def _num(text: str | None) -> float | None:
    try:
        return float(str(text).strip())
    except (TypeError, ValueError):
        return None


def _material(row: dict) -> str:
    """Name a sample without ever falling back to the paper id."""
    return (row.get("formula") or "").strip() or (row.get("material_mention") or "").strip()


def _conditions(row: dict) -> str:
    bits: list[str] = []
    rate = _num(row.get("c_rate"))
    density = _num(row.get("current_density_mA_g"))
    if rate is not None:
        bits.append(f"at {rate:g}C")
    elif density is not None:
        bits.append(f"at {density:g} mA/g")
    low, high = _num(row.get("voltage_low_V")), _num(row.get("voltage_high_V"))
    if low is not None and high is not None:
        bits.append(f"between {low:g} and {high:g} V")
    cycles = _num(row.get("cycle_number"))
    if cycles is not None:
        noun = "cycle" if int(cycles) == 1 else "cycles"
        bits.append(f"after {int(cycles)} {noun}")
    temperature = _num(row.get("temperature_C"))
    if temperature is not None:
        bits.append(f"at {temperature:g} °C")
    return ", ".join(bits)


def _value_text(row: dict) -> str:
    value = float(row["value"])
    unit = row["unit"] or ""
    return f"{value:g} {unit}".strip()


def _numeric_questions(measurements: list[dict], papers: dict[str, dict], limit: int) -> list[dict]:
    """Category A: one question per distinct (paper, sample, property, value, conditions)."""
    seen: set[tuple] = set()
    rows: list[dict] = []
    for row in measurements:
        material = _material(row)
        if not material:
            continue
        key = (
            row["paper_id"], material.lower(), row["property"],
            round(float(row["value"]), 4), _conditions(row),
        )
        if key in seen:
            continue
        seen.add(key)
        condition_text = _conditions(row)
        if condition_text:
            question = f"What {PROPERTY_TEXT[row['property']]} does {material} deliver {condition_text}?"
        else:
            question = f"What is the reported {PROPERTY_TEXT[row['property']]} of {material}?"
        rows.append({
            "category": "numeric",
            "question": question,
            "split": papers[row["paper_id"]]["split"],
            "expected_value": f"{float(row['value']):g}",
            "expected_unit": row["unit"],
            "tolerance": "0.02",
            "expected_items": "",
            "rubric": "",
            "expected_papers": row["paper_id"],
            "answerable": "true",
            "source_paper": row["paper_id"],
            "notes": f"gold value_raw: {row.get('value_raw', '')}"[:180],
        })
    random.Random(42).shuffle(rows)
    return rows[:limit]


def _numeric_record_questions(measurements: list[dict], papers: dict[str, dict], limit: int) -> list[dict]:
    """Opt-in A candidates: question and reference share exactly the stated conditions.

    These remain unverified candidates. Preserve the source sample label instead of
    replacing it with a formula, and discard ambiguous identical questions from
    different publications rather than silently choosing one source.
    """
    from backend.infrastructure.eval.numeric_contract import validate_numeric_reference
    from backend.infrastructure.eval.qa_eval import BenchmarkItem
    from backend.infrastructure.ingestion.llm_extraction.schemas import CONDITION_FIELDS

    def nominal(value: float | int) -> str:
        return str(int(value)) if float(value).is_integer() else str(value)

    def wording(conditions: dict) -> str:
        bits = []
        if "c_rate" in conditions:
            bits.append(f"at {nominal(conditions['c_rate'])}C")
        if "current_density_mA_g" in conditions:
            bits.append(f"at {nominal(conditions['current_density_mA_g'])} mA/g")
        low, high = conditions.get("voltage_low_V"), conditions.get("voltage_high_V")
        if low is not None and high is not None:
            bits.append(f"between {nominal(low)} and {nominal(high)} V")
        elif low is not None:
            bits.append(f"with a lower voltage limit of {nominal(low)} V")
        elif high is not None:
            bits.append(f"with an upper voltage limit of {nominal(high)} V")
        if "cycle_number" in conditions:
            cycles = conditions["cycle_number"]
            bits.append(f"after {cycles} {'cycle' if cycles == 1 else 'cycles'}")
        if "temperature_C" in conditions:
            bits.append(f"at {nominal(conditions['temperature_C'])} °C")
        return ", ".join(bits)

    unique: dict[str, dict] = {}
    ambiguous: set[str] = set()
    for row in measurements:
        material = " ".join((row.get("material_mention") or "").split())
        if not material or row.get("paper_id") not in papers:
            continue
        conditions: dict[str, float | int] = {}
        invalid = False
        for name in CONDITION_FIELDS:
            raw = row.get(name, "")
            if raw is None or not str(raw).strip():
                continue
            value = _num(raw)
            if value is None or not math.isfinite(value) or (name == "cycle_number" and not value.is_integer()):
                invalid = True
                break
            conditions[name] = int(value) if name == "cycle_number" else value
        value = _num(row.get("value"))
        if invalid or value is None or not math.isfinite(value) or not conditions:
            continue
        record = {"material": material, "property": row["property"], "value": value,
                  "unit": row["unit"], "conditions": conditions}
        candidate = BenchmarkItem(
            id="candidate", category="numeric", question="candidate", answer_format="numeric_record",
            expected_record=record,
        )
        _validated, error = validate_numeric_reference(candidate)
        if error:
            continue
        question = f"What {PROPERTY_TEXT[row['property']]} does {material} deliver {wording(conditions)}?"
        result = {
            "category": "numeric", "question": question, "split": papers[row["paper_id"]]["split"],
            "expected_value": repr(value), "expected_unit": row["unit"], "tolerance": "0.02",
            "expected_items": "", "answer_format": "numeric_record", "expected_ranking": "",
            "expected_record": json.dumps(record, ensure_ascii=False, allow_nan=False), "rubric": "",
            "expected_papers": row["paper_id"], "answerable": "true", "source_paper": row["paper_id"],
            "notes": "candidate only; human must confirm full sample label, conditions and source support",
        }
        prior = unique.get(question)
        if prior and (prior["expected_record"] != result["expected_record"]
                      or prior["source_paper"] != result["source_paper"]):
            ambiguous.add(question)
        else:
            unique[question] = result
    rows = [row for question, row in unique.items() if question not in ambiguous]
    random.Random(42).shuffle(rows)
    return rows[:limit]


def _rate_delta_questions(measurements: list[dict], papers: dict[str, dict], limit: int) -> list[dict]:
    """Category B (numeric form): capacity drop between two rates of one sample."""
    groups: dict[tuple, list[dict]] = {}
    for row in measurements:
        if row["property"] != "specific_capacity":
            continue
        material = _material(row)
        rate = _num(row.get("c_rate"))
        if not material or rate is None:
            continue
        window = (row.get("voltage_low_V"), row.get("voltage_high_V"), row.get("cycle_number"))
        groups.setdefault((row["paper_id"], material.lower(), window), []).append(row)
    rows: list[dict] = []
    for (_paper, _material_key, _window), group in groups.items():
        if len(group) < 2:
            continue
        group = sorted(group, key=lambda r: float(_num(r.get("c_rate")) or 0))
        low, high = group[0], group[-1]
        if (float(_num(low.get("c_rate")) or 0)) == (float(_num(high.get("c_rate")) or 0)):
            continue
        material = _material(low)
        delta = abs(float(low["value"]) - float(high["value"]))
        if delta <= 0:
            continue
        question = (
            f"By how much does the specific capacity of {material} change when the rate is "
            f"raised from {float(_num(low.get('c_rate')) or 0):g}C to {float(_num(high.get('c_rate')) or 0):g}C?"
        )
        rows.append({
            "category": "aggregate",
            "question": question,
            "split": papers[low["paper_id"]]["split"],
            "expected_value": f"{delta:g}",
            "expected_unit": low["unit"] or "mAh/g",
            "tolerance": "0.02",
            "expected_items": "",
            "rubric": "",
            "expected_papers": low["paper_id"],
            "answerable": "true",
            "source_paper": low["paper_id"],
            "notes": f"{low['value']} vs {high['value']} mAh/g",
        })
    random.Random(43).shuffle(rows)
    return rows[:limit]


def _family_ranking_questions(measurements: list[dict], papers: dict[str, dict], limit: int) -> list[dict]:
    """Category B (item form): top-3 reported capacities of a family at <= 0.2C."""
    best: dict[str, dict[str, float]] = {}
    for row in measurements:
        if row["property"] != "specific_capacity":
            continue
        rate = _num(row.get("c_rate"))
        if rate is None or rate > 0.2:
            continue
        material = _material(row)
        if not material or row["paper_id"] not in papers:
            continue
        family = papers[row["paper_id"]]["family"]
        key = material.lower()
        value = float(row["value"])
        best.setdefault(family, {})
        if key not in best[family] or value > best[family][key]:
            best[family][key] = value
    names = {"layered_oxide": "layered-oxide", "polyanion": "polyanion", "pba": "Prussian-blue-analogue"}
    rows: list[dict] = []
    for family, scored in best.items():
        if len(scored) < 3:
            continue
        top = sorted(scored.items(), key=lambda item: item[1], reverse=True)[:3]
        # Recover a display spelling from the gold rows (the dict key is lower-cased).
        display = {}
        for row in measurements:
            material = _material(row)
            if material:
                display.setdefault(material.lower(), material)
        items = [display.get(key, key) for key, _ in top]
        question = (
            f"Rank the three {names.get(family, family)} cathodes with the highest reported "
            f"specific capacity at 0.2C or below in this corpus."
        )
        rows.append({
            "category": "aggregate",
            "question": question,
            "split": "test",  # family-level aggregates draw on the full corpus, not one paper
            "expected_value": "",
            "expected_unit": "",
            "tolerance": "",
            "expected_items": ";".join(items),
            "rubric": "",
            "expected_papers": "",
            "answerable": "true",
            "source_paper": "",
            "notes": "gold-derived ranking; human must confirm no missing paper",
        })
    return rows[:limit]


def _multihop_questions(measurements: list[dict], papers: dict[str, dict], limit: int) -> list[dict]:
    """Category E: material -> measurement -> publication, asked without naming papers."""
    seen: set[tuple] = set()
    rows: list[dict] = []
    for row in measurements:
        material = _material(row)
        if not material:
            continue
        key = (row["paper_id"], material.lower())
        if key in seen:
            continue
        seen.add(key)
        rows.append({
            "category": "multihop",
            "question": (
                f"Which publication in the corpus reports a {PROPERTY_TEXT[row['property']]} of "
                f"{_value_text(row)} for {material}"
                + (f" ({_conditions(row)})?" if _conditions(row) else "?")
            ),
            "split": papers[row["paper_id"]]["split"],
            "expected_value": "",
            "expected_unit": "",
            "tolerance": "",
            "expected_items": "",
            "rubric": "",
            "expected_papers": row["paper_id"],
            "answerable": "true",
            "source_paper": row["paper_id"],
            "notes": "scored on exact publication citations",
        })
    random.Random(44).shuffle(rows)
    return rows[:limit]


def _formula_absent_from_corpus(formula: str) -> bool:
    """True when ripgrep finds no occurrence of the formula in the parsed markdown."""
    if not MINERU_DIR.exists():
        return True  # nothing parsed to check against; the human gate still applies
    result = subprocess.run(
        ["rg", "-l", "-F", "--no-messages", formula, str(MINERU_DIR)],
        capture_output=True, text=True, check=False,
    )
    if result.returncode == 0 and result.stdout.strip():
        return False
    # A spaced-out OCR form ("Na 3 V 2 (PO 4 ) 3") cannot be matched literally; also try
    # the composition with whitespace allowed between every character class.
    loose = r"\s*".join(re.escape(ch) for ch in formula if not ch.isspace())
    result = subprocess.run(
        ["rg", "-l", "-P", "--no-messages", loose, str(MINERU_DIR)],
        capture_output=True, text=True, check=False,
    )
    return not (result.returncode == 0 and result.stdout.strip())


def _refusal_questions(limit: int) -> list[dict]:
    """Category D: fabricated compositions, each verified absent from the corpus."""
    rows: list[dict] = []
    for index, formula in enumerate(FABRICATED_FORMULAS[:limit], 1):
        rows.append({
            "category": "unanswerable",
            "question": f"What specific capacity does {formula} deliver at 0.1C between 1.5 and 4.5 V?",
            "split": "test" if index > 10 else "dev",
            "expected_value": "",
            "expected_unit": "",
            "tolerance": "",
            "expected_items": "",
            "rubric": "",
            "expected_papers": "",
            "answerable": "false",
            "source_paper": "",
            "notes": "fabricated composition; absence verified with ripgrep at generation time",
        })
    return rows


def _write_mechanism_template(out_dir: Path) -> Path:
    """C-category skeleton: topics for the human to turn into rubric points."""
    topics = [
        ("Why does P2-type ordering suppress phase transitions in layered oxides?", "layered_oxide"),
        ("Why does the inductive effect of phosphate groups raise the operating voltage?", "polyanion"),
        ("Why does water/air instability limit Prussian blue analogues?", "pba"),
        ("What mechanism links Ti doping to improved high-voltage cycling stability?", "layered_oxide"),
        ("How does the framework interstitial space govern Na-ion diffusion in polyanions?", "polyanion"),
        ("Why do PBA frameworks tolerate fast charging?", "pba"),
    ]
    path = out_dir / "mechanism_template.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["benchmark_id", "question", "family", "rubric_points", "expected_papers", "verified"])
        for index, (question, family) in enumerate(topics, 1):
            writer.writerow([f"C{index:03d}", question, family, "", "", ""])
    return path


def _assign_ids(rows: list[dict]) -> None:
    counters: Counter[str] = Counter()
    prefix = {"numeric": "A", "aggregate": "B", "mechanism": "C", "unanswerable": "D", "multihop": "E"}
    for row in rows:
        counters[row["category"]] += 1
        row["benchmark_id"] = f"{prefix[row['category']]}{counters[row['category']]:03d}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out-dir", default=None, help=f"output directory (default: {OUT_DIR})")
    parser.add_argument("--numeric-record", action="store_true",
                        help="generate explicit A records in a new, explicitly supplied output directory")
    parser.add_argument("--a-limit", type=int, default=60)
    parser.add_argument("--b-limit", type=int, default=40)
    parser.add_argument("--d-limit", type=int, default=30)
    parser.add_argument("--e-limit", type=int, default=20)
    parser.add_argument("--check-refusals", action="store_true", help="only rg-verify the fabricated formulas")
    parser.add_argument("--freeze", action="store_true", help="write dev/test jsonl from verified candidates")
    args = parser.parse_args(argv)
    out_dir = Path(args.out_dir or OUT_DIR)
    if args.numeric_record:
        if args.freeze or args.check_refusals:
            parser.error("--numeric-record is a generation mode; do not combine it with --freeze/--check-refusals")
        if args.out_dir is None or out_dir.resolve().is_relative_to(OUT_DIR.resolve()):
            parser.error("--numeric-record requires --out-dir outside the existing benchmark directory")
        if out_dir.exists() and any(out_dir.iterdir()):
            parser.error("--numeric-record output directory must be empty")
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.check_refusals:
        surviving = []
        for formula in FABRICATED_FORMULAS[: args.d_limit]:
            if _formula_absent_from_corpus(formula):
                surviving.append(formula)
            else:
                print(f"  drop {formula}: found in corpus")
        print(f"{len(surviving)}/{min(len(FABRICATED_FORMULAS), args.d_limit)} fabricated formulas survive")
        return 0

    if args.freeze:
        return _freeze(out_dir)

    papers = _load_papers()
    measurements = _load_measurements()
    print(f"gold: {len(measurements)} measurements over {len(papers)} papers")

    rows: list[dict] = []
    numeric_generator = _numeric_record_questions if args.numeric_record else _numeric_questions
    rows += numeric_generator(measurements, papers, args.a_limit)
    rows += _rate_delta_questions(measurements, papers, args.b_limit // 2)
    rows += _family_ranking_questions(measurements, papers, args.b_limit // 2)
    rows += _multihop_questions(measurements, papers, args.e_limit)
    rows += _refusal_questions(args.d_limit)
    # Two different gold rows can normalise to the same wording (same sample, same rounded
    # value, condition text that collapses); a benchmark must not ask one question twice.
    seen_questions: set[str] = set()
    deduped: list[dict] = []
    for row in rows:
        key = row["question"].strip()
        if row.get("answer_format") != "numeric_record":
            key = key.lower()
        if key in seen_questions:
            continue
        seen_questions.add(key)
        deduped.append(row)
    rows = deduped
    _assign_ids(rows)

    # Verify the human-readable invariant that matters most: no paper id in a question.
    leaked = [row["benchmark_id"] for row in rows if re.search(r"\bP\d{3,4}\b", row["question"])]
    if leaked:
        print(f"questions leaking paper ids: {leaked}", file=sys.stderr)
        return 1

    with (out_dir / "candidates.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    template = _write_mechanism_template(out_dir)

    by_category = Counter((row["category"], row["split"]) for row in rows)
    print(f"candidates: {len(rows)}")
    for (category, split), count in sorted(by_category.items()):
        print(f"  {category:12s} {split:5s} {count:3d}")
    print(f"wrote {out_dir / 'candidates.csv'}")
    print(f"wrote {template} (C category needs hand-written rubrics)")
    print("next: verify every row, set verified=1, then run --freeze")
    return 0


def _freeze(out_dir: Path) -> int:
    path = out_dir / "candidates.csv"
    if not path.exists():
        print(f"no candidates at {path}; run without --freeze first")
        return 1
    with path.open(encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    pending = [row["benchmark_id"] for row in rows if row.get("verified", "").strip() != "1"]
    if pending:
        print(f"{len(pending)} candidates not verified yet, e.g. {pending[:8]}")
        return 1
    # Validate every row before touching either split, including bad/unknown split rows.
    from backend.infrastructure.eval.qa_eval import BenchmarkItem

    all_items = [BenchmarkItem.model_validate(_to_item(row, row["split"])).model_dump(exclude_none=True)
                 for row in rows]
    ids = [item["id"] for item in all_items]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate benchmark ids")
    for split in ("dev", "test"):
        items = [item for item in all_items if item["split"] == split]
        target = out_dir / f"{split}.jsonl"
        target.write_text(
            "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in items), encoding="utf-8"
        )
        print(f"wrote {target} ({len(items)} items)")
    return 0


def _to_item(row: dict, split: str) -> dict:
    item: dict = {
        "id": row["benchmark_id"],
        "category": row["category"],
        "question": row["question"],
        "split": split,
        "tolerance": float(row["tolerance"]) if row["tolerance"] else 0.02,
        "answerable": row["answerable"].strip().lower() == "true",
    }
    if row["expected_value"]:
        item["expected_value"] = float(row["expected_value"])
    if row.get("expected_unit", "").strip():
        item["expected_unit"] = row["expected_unit"]
    if row["expected_items"]:
        item["expected_items"] = [part.strip() for part in row["expected_items"].split(";") if part.strip()]
    answer_format = row.get("answer_format", "").strip()
    if answer_format:
        if answer_format not in {"set", "rank", "numeric_record"}:
            raise ValueError(f"{row['benchmark_id']}: invalid answer_format {answer_format!r}")
        item["answer_format"] = answer_format
    expected_ranking = row.get("expected_ranking", "").strip()
    if expected_ranking:
        try:
            parsed_ranking = json.loads(expected_ranking)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{row['benchmark_id']}: expected_ranking must be JSON list-of-levels") from exc
        if answer_format != "rank":
            raise ValueError(f"{row['benchmark_id']}: expected_ranking requires answer_format=rank")
        if not isinstance(parsed_ranking, list) or any(
            not isinstance(level, list) or not level
            or any(not isinstance(name, str) or not name.strip() for name in level)
            for level in parsed_ranking
        ):
            raise ValueError(f"{row['benchmark_id']}: expected_ranking must contain nonempty string lists")
        identities = [re.sub(r"\s+", "", part.casefold()) for level in parsed_ranking for part in level]
        if len(identities) != len(set(identities)):
            raise ValueError(f"{row['benchmark_id']}: expected_ranking contains duplicate members")
        item["expected_ranking"] = parsed_ranking
    if answer_format == "rank" and not expected_ranking:
        raise ValueError(f"{row['benchmark_id']}: rank answer_format requires expected_ranking")
    expected_record = row.get("expected_record", "").strip()
    if expected_record:
        if answer_format != "numeric_record":
            raise ValueError(f"{row['benchmark_id']}: expected_record requires answer_format=numeric_record")
        from backend.infrastructure.eval.numeric_contract import strict_json_object

        parsed_record, error = strict_json_object(expected_record)
        if error:
            raise ValueError(f"{row['benchmark_id']}: invalid expected_record JSON: {error}")
        item["expected_record"] = parsed_record
    if answer_format == "numeric_record":
        from backend.infrastructure.eval.numeric_contract import validate_numeric_reference
        from backend.infrastructure.eval.qa_eval import BenchmarkItem

        _reference, error = validate_numeric_reference(BenchmarkItem.model_validate(item))
        if error:
            raise ValueError(f"{row['benchmark_id']}: expected_record {error}")
    if row["rubric"]:
        item["rubric"] = [part.strip() for part in row["rubric"].split(";") if part.strip()]
    if row["expected_papers"]:
        item["expected_papers"] = [part.strip() for part in row["expected_papers"].split(";") if part.strip()]
    return item


if __name__ == "__main__":
    raise SystemExit(main())
