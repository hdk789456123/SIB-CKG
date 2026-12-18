"""Read-only batch-4 evidence gates, common holdout coverage, and SHAP audit.

No extraction, model APIs, model fitting, old evaluation entry points, or graph
mutations. An unverified training pool or control is reported as missing, never
promoted to a label to make an experiment run. Outputs stay in eval/r3b and r4b.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import socket
import sys
from collections import Counter, defaultdict
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.infrastructure.eval.matching import materials_match, relative_error
from backend.infrastructure.graph.formula import ELEMENTS, parse_formula
from backend.infrastructure.ingestion.llm_extraction.schemas import MeasurementRecord
from backend.infrastructure.ml.features import featurize

R3 = ROOT / "outputs/eval/r3b"
R4 = ROOT / "outputs/eval/r4b"
GOLD = ROOT / "data/gold/versions/r0-final-20261215-v1"
ML = ROOT / "outputs/overnight/20261213-130205/ml"
RUN = ROOT / "outputs/overnight/20261213-130205/selected_run"
REGEX = ROOT / "outputs/audit/20261213-r3b-regex-corpus-candidates/candidate_rows.jsonl"
GRAPH = ROOT / "data/kg/v2.1-r4b-provenance-20261213-v2"
TASKS = ("specific_capacity", "capacity_retention")
UNITS = {"specific_capacity": "mAh/g", "capacity_retention": "%"}
CONDITIONS = ("current_density_mA_g", "c_rate", "voltage_low_V", "voltage_high_V", "cycle_number", "temperature_C")
CUTOFF = 2023


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def jsonl(path):
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def csv_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_csv(path, rows, fields):
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def number(value):
    if value is None or value == "" or isinstance(value, bool):
        return None
    try:
        val = float(value)
    except (TypeError, ValueError):
        return None
    return val if math.isfinite(val) else None


def condition_equal(a, b):
    """Exact scalar conditions; missing is not a wildcard, no C/mA/g conversion."""
    for key in CONDITIONS:
        av, bv = a.get(key), b.get(key)
        if any(value not in (None, "") and number(value) is None for value in (av, bv)):
            return False
        if number(av) != number(bv):
            return False
    return True


def feature_vector(row):
    """Build the predeclared shared columns without corpus-selected elements."""
    record = MeasurementRecord.model_validate(row)
    values = featurize(record, elements=sorted(ELEMENTS))
    if values is None:
        return None
    columns = ["el_" + element for element in sorted(ELEMENTS)] + [
        "log_current_density", "c_rate", "voltage_low_V", "voltage_high_V",
        "log_cycle_number", "temperature_C",
    ]
    return {key: values[key] for key in columns}


def match_pairs(gold, predicted, *, require_unit=True):
    """Existing 1% value/material rule plus strict conditions before assignment.

    Eligibility is applied before one-to-one greedy assignment so an ineligible
    close value cannot steal a match. This is a new coverage read, not R2 regrading.
    """
    candidates = []
    for gi, g in enumerate(gold):
        for pi, p in enumerate(predicted):
            if p["paper_id"] != g["paper_id"] or p["property"] != g["property"]:
                continue
            if require_unit and p.get("unit") != g.get("unit"):
                continue
            if not condition_equal(g, p):
                continue
            gv, pv = number(g["value"]), number(p["value"])
            if gv is None or pv is None or relative_error(gv, pv) > 0.01:
                continue
            gm, pm = MeasurementRecord.model_validate(g), MeasurementRecord.model_validate(p)
            if materials_match(gm, pm):
                candidates.append((relative_error(gv, pv), gi, pi))
    used_g, used_p, pairs = set(), set(), []
    for _, gi, pi in sorted(candidates):
        if gi not in used_g and pi not in used_p:
            used_g.add(gi)
            used_p.add(pi)
            pairs.append((gi, pi))
    return pairs


def modelability(row, *, require_binding=False):
    """Same source/target rules, no block-wide or neighbouring-text inference."""
    reasons = []
    task = row.get("property")
    if task not in TASKS:
        return ["outside_target_property"]
    if row.get("unit") != UNITS[task]:
        reasons.append("canonical_unit_missing_or_mismatch")
    if number(row.get("value")) is None or number(row.get("value")) <= 0:
        reasons.append("target_not_positive_finite")
    if parse_formula(row.get("formula") or "") is None:
        reasons.append("formula_unparseable")
    if not any(number(row.get(c)) is not None for c in ("c_rate", "current_density_mA_g")):
        reasons.append("rate_or_current_missing")
    if task == "capacity_retention" and number(row.get("cycle_number")) is None:
        reasons.append("cycle_missing")
    if (number(row.get("voltage_low_V")) is None) != (number(row.get("voltage_high_V")) is None):
        reasons.append("orphan_voltage_endpoint")
    if row.get("plausibility"):
        reasons.append("existing_plausibility_flag")
    if require_binding:
        if row.get("training_eligible") is False:
            reasons.append("training_eligible_false")
        if row.get("formula_value_binding") == "not_established_at_block_level":
            reasons.append("unverified_block_binding")
        if row.get("source") != "regex" and row.get("grounding_status") != "pass":
            reasons.append("grounding_not_pass")
    return reasons


def freeze_protocol():
    """Decisions fixed before computing outcome counts; no score-driven tuning."""
    sources = [REGEX, GOLD / "measurements.csv", GOLD / "sensitivity_membership.csv",
               GOLD / "R0-FREEZE.md", ROOT / "data/gold/papers.csv",
               RUN / "predictions.jsonl", RUN / "predictions_grounded.jsonl", RUN / "manifest.json",
               ROOT / "backend/infrastructure/graph/formula.py",
               ROOT / "backend/infrastructure/ml/features.py",
               ROOT / "backend/infrastructure/eval/matching.py",
               ROOT / "backend/infrastructure/tools/recommend.py",
               ROOT / "data/processed/publication_years.jsonl", GRAPH / "nodes.jsonl", GRAPH / "edges.jsonl"]
    for task in TASKS:
        sources += [ML / task / "grounded" / f for f in (
            "modelling_table.csv", "importance.csv", "shap_values.csv", "explanation_metadata.json")]
    protocol = {
        "review_date": "2026-12-18", "quality_certified": False, "exploratory": True,
        "holdout": "all 30 frozen gold papers excluded from both training pools",
        "sensitivity_scopes": ["all_616", "exclude_ambiguity_524"],
        "element_columns": ["el_" + element for element in sorted(ELEMENTS)],
        "other_feature_columns": ["log_current_density", "c_rate", "voltage_low_V", "voltage_high_V",
                                  "log_cycle_number", "temperature_C"],
        "feature_policy": "parser-wide fixed elements, independent of pools; no inferred dopant/structure metadata; no imputation of required conditions",
        "model_contract": {"class": "HistGradientBoostingRegressor", "max_iter": 300, "max_depth": 4,
                           "learning_rate": 0.05, "random_state": 0, "early_stopping": False,
                           "weight": "all eligible rows 1.0", "min_rows": 30, "min_papers": 5},
        "fit_gate": "both pools must have verified record-level binding and canonical units; no unilateral fit if counterpart empty",
        "matching": "existing strict material + relative value error <=1%; exact six condition fields including missingness; exact canonical units; one-to-one",
        "time_cutoff": CUTOFF, "time_rule": "both candidate and baseline evidence require year <2023; held-out papers 2023..2026; unknown/future excluded",
        "cutoff_reason": "fixed calendar boundary before the recent 2023-2026 papers, chosen before rankings; no cutoff search",
        "recommendation_gate": "verified paper/sample modification and explicit undoped control with exact conditions; no inference from empty dopants",
        "source_sha256": {str(p.relative_to(ROOT)): sha(p) for p in sources},
    }
    path = R3 / "batch4_protocol.json"
    if path.exists() and read_json(path) != protocol:
        raise ValueError("frozen batch4 protocol differs")
    if not path.exists():
        write_json(path, protocol)
    return protocol


def r3b(protocol):
    gold = csv_rows(GOLD / "measurements.csv")
    if (GOLD / "measurements.csv").read_bytes() != (ROOT / "data/gold/measurements.csv").read_bytes():
        raise ValueError("working gold differs from frozen version")
    papers = {r["paper_id"] for r in gold}
    assert len(gold) == 616 and len(papers) == 30
    membership = csv_rows(GOLD / "sensitivity_membership.csv")
    ambiguous = {int(r["measurement_row_1_based"]) - 1 for r in membership if r["in_frozen_measurements"] == "1"}
    assert len(ambiguous) == 92
    selected = set(read_json(RUN / "manifest.json")["paper_ids"])
    inventory = read_json(ROOT / "outputs/audit/20261213-r3b-regex-corpus-candidates/REPORT.json")
    expected_sources = inventory["inputs"]["source_markdown_sha256_by_paper"]
    registry = {r["paper_id"]: r for r in jsonl(ROOT / "data/processed/corpus_registry.jsonl")}
    assert selected == set(expected_sources) and len(selected) == 1934
    for paper, digest in expected_sources.items():
        assert sha(Path(registry[paper]["md_path"])) == digest, paper
    regex = jsonl(REGEX)
    assert sha(REGEX) == inventory["output"]["sha256"]
    assert all(r["training_eligible"] is False for r in regex)
    llm_source = jsonl(RUN / "predictions.jsonl")
    llm = jsonl(RUN / "predictions_grounded.jsonl")
    assert all(r["paper_id"] in selected for r in regex + llm)
    training, exclusions, holdout_cells = {}, [], []
    for task in TASKS:
        table = csv_rows(ML / task / "grounded/modelling_table.csv")
        bound = []
        for row in table:
            position = int(row["source_prediction_row"])
            raw = llm_source[position]
            assert raw["paper_id"] == row["paper_id"] and raw["property"] == task
            assert float(raw["value"]) == float(row["target"]) and raw["formula"] == row["formula"]
            bound.append(raw)
        training[task] = {}
        for name, rows in (("regex", [r for r in regex if r["property"] == task]), ("llm", bound)):
            outside = [r for r in rows if r["paper_id"] not in papers]
            counts = Counter()
            eligible = []
            for r in outside:
                reasons = modelability(r, require_binding=True)
                counts.update(reasons)
                if not reasons:
                    eligible.append(r)
            training[task][name] = {
                "input_rows": len(rows), "gold_paper_rows_removed": len(rows) - len(outside),
                "outside_gold_rows": len(outside), "outside_gold_papers": len({r["paper_id"] for r in outside}),
                "parseable_formula_rows": sum(parse_formula(r.get("formula") or "") is not None for r in outside),
                "eligible_rows": len(eligible), "eligible_papers": len({r["paper_id"] for r in eligible}),
                "eligibility_scope": "technical filters only; LLM grounding is not independent formula/condition certification",
                "exclusions_nonexclusive": dict(counts), "MAE": None, "R2": None,
                "model_fit": "未运行：正则训练绑定与canonical单位门失败，禁止非对称单侧拟合",
            }
            exclusions.extend({"task": task, "source": name, "reason": reason, "rows": n}
                              for reason, n in sorted(counts.items()))
    coverages = []
    for scope, indices in (("all_616", list(range(616))), ("exclude_ambiguity_524", [i for i in range(616) if i not in ambiguous])):
        for task in TASKS:
            indexed = [(i, gold[i]) for i in indices if gold[i]["property"] == task]
            target = [row for _, row in indexed]
            for name, raw in (("regex", regex), ("llm", llm)):
                predictions = [r for r in raw if r["paper_id"] in papers and r["property"] == task]
                diagnostic = match_pairs(target, predictions, require_unit=False)
                matched = match_pairs(target, predictions)
                matched_ids = {gi for gi, _ in matched}
                diagnostic_ids = {gi for gi, _ in diagnostic}
                available = {i for i, row in enumerate(target)
                             if not modelability(row) and feature_vector(row) is not None}
                coverage = {"scope": scope, "task": task, "source": name, "gold_rows": len(target),
                            "holdout_prediction_rows": len(predictions), "strict_extraction_matches": len(matched),
                            "strict_extraction_coverage": len(matched) / len(target) if target else None,
                            "unit_ignored_diagnostic_matches_not_quality": len(diagnostic),
                            "gold_feature_buildable_rows": len(available),
                            "matched_feature_buildable_rows": len(available & matched_ids),
                            "verified_trainable_model_predictions": 0, "MAE": None, "R2": None}
                coverages.append(coverage)
                for j, (gold_index, row) in enumerate(indexed):
                    holdout_cells.append({"scope": scope, "task": task, "source": name,
                                          "gold_row_1_based": gold_index + 1, "paper_id": row["paper_id"],
                                          "strict_extraction_match": int(j in matched_ids),
                                          "unit_ignored_diagnostic_match": int(j in diagnostic_ids),
                                          "feature_buildable": int(j in available), "model_prediction": "",
                                          "missing_reason": ";".join(modelability(row)) or "counterpart_training_gate_failed"})
    per_paper = []
    for (scope, task, source, paper), group in _group(holdout_cells, ("scope", "task", "source", "paper_id")).items():
        per_paper.append({"scope": scope, "task": task, "source": source, "paper_id": paper,
                          "gold_rows": len(group), "strict_extraction_matches": sum(r["strict_extraction_match"] for r in group),
                          "MAE": "", "R2": "", "reason": "no_valid_paired_models"})
    report = {"quality_certified": False, "exploratory": True, "review_method": "AI辅助审核", "review_entry": "AI-R3B-001",
              "judgment": "排除并写理由", "comparison_estimable": False, "open_question": "OQ-R3B-001",
              "holdout_rows": 616, "sensitivity_holdout_rows": 524, "ambiguous_rows_in_table": 92,
              "ambiguity_issue_ids": 107, "holdout_papers": sorted(papers),
              "selected_source_papers": 1934, "source_markdown_SHA_verified": 1934,
              "training_gold_paper_overlap_after_exclusion": 0,
              "protocol_sha256": sha(R3 / "batch4_protocol.json"), "training": training, "coverage": coverages,
              "limits": ["全6733正则行training_eligible=false且单位空；不能用parser可解析冒充绑定成功。",
                         "LLM数值grounded不代表材料、条件已科学认证；覆盖率是冻结规则的机械对照，不是重算R2历史分数。",
                         "两模型均未拟合，MAE/R²为null；缺失不能写为0，不能仅比较各自交叉验证。",
                         "六条件全等且缺失模式相同；缺失不当通配；块级未验证字段只作为未认证诊断。",
                         "共同特征为预固定解析器元素全集及六个测试条件；不从两池分别挑选，不推断结构或掺杂。"]}
    write_json(R3 / "regex_vs_llm_holdout.json", report)
    write_csv(R3 / "training_exclusions.csv", exclusions, ["task", "source", "reason", "rows"])
    write_csv(R3 / "holdout_coverage.csv", holdout_cells, list(holdout_cells[0]))
    write_csv(R3 / "holdout_per_paper.csv", per_paper, list(per_paper[0]))
    lines = ["# R3b共同留出对照（AI-R3B-001）", "", "结论：排除并写理由；当前不能估计可信的正则vsLLM预测差异。quality_certified=false，exploratory=true。",
             "", "同一1934篇Markdown的SHA逐篇核对；两侧排除全部30篇金标。616全量与524排歧口径均保留，107为问题编号，其中92行在冻结表内。",
             "全6733条正则候选training_eligible=false、formula_value_binding未建立且unit为空；未改标记、未猜单位、未从邻文补配。",
             "模型契约已在batch4_protocol.json固定，但正则门失败，两侧均未拟合；MAE/R²和逐论文误差留空，不制造零误差。", "",
             "|任务|源|排除金标后行|解析式行|满足技术过滤行（非认证）|",
             "|---|---|---:|---:|---:|"]
    for task in TASKS:
        for name, row in training[task].items():
            lines.append(f"|{task}|{name}|{row['outside_gold_rows']}|{row['parseable_formula_rows']}|{row['eligible_rows']}|")
    lines += ["", "|口径|任务|源|金标分母|单位+材料+数值+条件匹配|金标特征可构建|匹配且特征可构建|MAE/R²|",
              "|---|---|---|---:|---:|---:|---:|---|"]
    for r in coverages:
        lines.append(f"|{r['scope']}|{r['task']}|{r['source']}|{r['gold_rows']}|{r['strict_extraction_matches']}|{r['gold_feature_buildable_rows']}|{r['matched_feature_buildable_rows']}|未运行|")
    lines += ["", *report["limits"], "", "逐论文覆盖与未估计误差见holdout_per_paper.csv；逐行见holdout_coverage.csv。",
              "OQ-R3B-001记录解除门的必要条件；本轮不启动重抽或伪造训练标签。", ""]
    (R3 / "regex_vs_llm_holdout.md").write_text("\n".join(lines), encoding="utf-8")
    print("R3B holdout=616/524; gold_papers_excluded=30; source_markdown_SHA_verified=1934; comparison_estimable=False")
    for task in TASKS:
        print(f"R3B {task}: regex_eligible={training[task]['regex']['eligible_rows']}; llm_eligible={training[task]['llm']['eligible_rows']}; MAE=null; R2=null")
    return report


def _group(rows, keys):
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[k] for k in keys)].append(row)
    return groups


def temporal_side(year):
    if not isinstance(year, int) or isinstance(year, bool) or not 1900 <= year <= 2026:
        return "unknown_or_future"
    return "before_cutoff" if year < CUTOFF else "heldout"


def r4b(protocol):
    nodes = {r["id"]: r for r in jsonl(GRAPH / "nodes.jsonl")}
    edges = jsonl(GRAPH / "edges.jsonl")
    obs = [n for n in nodes.values() if n["_label"] == "MaterialObservation"]
    controls = [n for n in nodes.values() if n["_label"] == "ControlObservation"]
    years_list = jsonl(ROOT / "data/processed/publication_years.jsonl")
    years = {r["paper_id"]: r.get("year") for r in years_list}
    assert len(years) == len(years_list)
    by_side = _group(obs, ("paper_id",))
    side_counts = Counter(temporal_side(years.get(o["paper_id"])) for o in obs)
    side_papers = {side: sorted(p for (p,) in by_side if temporal_side(years.get(p)) == side)
                   for side in ("before_cutoff", "heldout", "unknown_or_future")}
    verified = [o for o in obs if o["claim_status"] == "verified" and o["dopant_support_status"] == "verified"]
    assert not verified and not controls
    supported, associated = defaultdict(list), defaultdict(list)
    for e in edges:
        if e["relation"] == "SUPPORTED_BY":
            supported[e["source"]].append({"evidence_id": e["target"], "quote": e.get("quote", ""),
                                           "chunk_id": nodes[e["target"]].get("chunk_id")})
        if e["relation"] == "ASSOCIATED_WITH_MEASUREMENT":
            associated[e["source"]].append(e["target"])
    tentative = set()
    for o in obs:
        if temporal_side(years.get(o["paper_id"])) != "heldout" or not o.get("proposed_dopants"):
            continue
        for mid in associated[o["id"]]:
            m = nodes[mid]
            if m.get("property") not in TASKS:
                continue
            tentative.add((o["paper_id"], o["sample_key"], m["property"], *(number(m.get(k)) for k in CONDITIONS)))
    report = {"quality_certified": False, "recommendation_ready": False, "exploratory": True,
              "review_method": "AI辅助审核", "review_entry": "AI-R4B-001", "judgment": "排除并写理由",
              "cutoff": CUTOFF, "cutoff_rule": protocol["time_rule"], "cutoff_reason": protocol["cutoff_reason"],
              "graph_version": GRAPH.name, "graph_nodes": len(nodes), "graph_edges": len(edges),
              "material_observations": len(obs), "claim_status": dict(Counter(o["claim_status"] for o in obs)),
              "dopant_support_status": dict(Counter(o["dopant_support_status"] for o in obs)),
              "year_file_rows": len(years_list), "year_file_valid_1900_2026": sum(temporal_side(y) != "unknown_or_future" for y in years.values()),
              "observations_by_time": dict(side_counts), "papers_by_time": side_papers,
              "unverified_heldout_target_signatures": len(tentative),
              "target_signature_warning": "paper+sample+property+six conditions; base material unresolved, not eligible targets",
              "verified_pre_cutoff_candidates": 0, "explicit_pre_cutoff_controls": 0,
              "verified_heldout_targets": 0, "rankable_targets": 0,
              "hit_at_3": {"hits": 0, "denominator": 0, "rate": None},
              "hit_at_5": {"hits": 0, "denominator": 0, "rate": None},
              "recommend_entry_modified": False, "open_question": "OQ-R4B-001",
              "reason": "所有改性观察未认证，明确ControlObservation=0，不能建立基体+策略真值和同条件基线；0/0不是0%",
              "source_sha256": {str(p.relative_to(ROOT)): sha(p) for p in [GRAPH / "nodes.jsonl", GRAPH / "edges.jsonl", ROOT / "data/processed/publication_years.jsonl"]}}
    cases = []
    for case_id, paper, family, task, term, rationale in [
        ("layered_oxide_high_voltage", "P0141", "layered_oxide", "capacity_retention", "LCT-667", "高压窗口2.0–4.5V、500圈保持率；Li/Cu/Ti协同改性没有单元素因果归因"),
        ("nvp_rate", "P069", "polyanion", "specific_capacity", "NVP/NSC-75", "100C初始87.2与10000圈后63必须区分；N/S碳界面并非可直接等同晶格掺杂"),
        ("pba_cycling", "P083", "pba", "capacity_retention", "Co0.7Ni0.3HCF", "25摄氏度5C500圈条件与高温保持率分开；实测式、缺陷和含水量也是混杂因素"),
    ]:
        candidate_obs = [o for o in obs if o["paper_id"] == paper and term in o.get("mention", "")]
        mids = {mid for o in candidate_obs for mid in associated[o["id"]]}
        measurement_evidence = []
        for mid in sorted(mids):
            m = nodes[mid]
            if m["property"] != task:
                continue
            if case_id == "nvp_rate" and m.get("c_rate") != 100:
                continue
            if case_id == "layered_oxide_high_voltage" and m.get("cycle_number") != 500:
                continue
            if case_id == "pba_cycling" and m.get("cycle_number") != 500:
                continue
            measurement_evidence.append({"measurement_id": mid, **{k: m.get(k) for k in
                                         ("material_mention", "property", "value", "unit", *CONDITIONS)},
                                         "evidence": supported[mid]})
        # A same-paper textual comparator is displayed, never promoted to an explicit control.
        baselines = {"P0141": ["NNMO", "LT"], "P069": ["NVP"], "P083": ["CoHCF"]}[paper]
        comparator_obs = [o for o in obs if o["paper_id"] == paper and o.get("mention") in baselines]
        comparison_evidence = []
        for o in comparator_obs:
            for mid in associated[o["id"]]:
                m = nodes[mid]
                if m["property"] == task and (task != "capacity_retention" or m.get("cycle_number") == 500):
                    comparison_evidence.append({"observation_id": o["id"], "measurement_id": mid,
                                                "mention": o["mention"], "value": m["value"], "unit": m["unit"],
                                                "conditions": {k: m.get(k) for k in CONDITIONS}, "evidence": supported[mid]})
        old = [o for o in obs if o["family"] == family and temporal_side(years.get(o["paper_id"])) == "before_cutoff"]
        exemplar = next((m for m in measurement_evidence
                         if number(m.get("c_rate")) is not None), None)
        prior_candidates = []
        if exemplar:
            for o in sorted(old, key=lambda o: (o["paper_id"], o["id"])):
                if not o.get("proposed_dopants"):
                    continue
                for mid in associated[o["id"]]:
                    m = nodes[mid]
                    if m["property"] != task or not condition_equal(exemplar, m):
                        continue
                    if case_id == "nvp_rate" and parse_formula(o.get("formula") or "") is not None:
                        parsed = parse_formula(o["formula"])
                        if parsed.canonical != parse_formula("Na3V2(PO4)3").canonical:
                            continue
                    prior_candidates.append({"observation_id": o["id"], "paper_id": o["paper_id"],
                                             "year": years[o["paper_id"]], "mention": o["mention"],
                                             "proposed_dopants": o["proposed_dopants"], "claim_status": o["claim_status"],
                                             "dopant_support_status": o["dopant_support_status"],
                                             "measurement_id": mid, "value": m["value"], "unit": m["unit"],
                                             "conditions": {k: m.get(k) for k in CONDITIONS},
                                             "evidence": supported[mid]})
            # Inventory samples only: fixed paper/id order, never rank by outcome.
            prior_candidates = prior_candidates[:3]
        cases.append({"case": case_id, "target_paper": paper, "target_year": years.get(paper),
                      "later_paper_used_for_ranking": False, "family": family, "property": task,
                      "base_material_verified": False, "candidate_observation_ids": [o["id"] for o in candidate_obs],
                      "later_candidate_measurements": measurement_evidence,
                      "later_textual_comparator_not_certified_baseline": comparison_evidence,
                      "pre_cutoff_family_observations": len(old),
                      "pre_cutoff_condition_equal_unverified_examples": prior_candidates,
                      "pre_cutoff_explicit_baseline_evidence": [],
                      "inventory_order": "paper_id then observation_id; not a recommendation rank",
                      "pre_cutoff_proposed_dopant_counts_not_ranked": dict(Counter(d for o in old for d in o["proposed_dopants"])),
                      "certified_candidate_evidence": [], "certified_baseline_evidence": [],
                      "ranking": [], "rankable": False, "hit_at_3": None, "hit_at_5": None,
                      "limitation": rationale + "；关联边/引文仅供定位，不认证改性或基体。",
                      "judgment": "保留原值并写理由", "review_method": "AI辅助审核", "review_entry": "AI-R4B-001"})
    write_json(R4 / "holdout_hit_at_k.json", report)
    write_json(R4 / "case_studies.json", cases)
    lines = ["# R4b时间留出与三个案例（AI-R4B-001）", "", "quality_certified=false；recommendation_ready=false；推荐入口未改、未调用。",
             f"固定cutoff={CUTOFF}，仅year<{CUTOFF}的证据允许进候选和基线；2023至2026论文作留出，未知/2027年份不进入任一证据侧。",
             f"图内论文按时间：{ {k: len(v) for k, v in side_papers.items()} }；未认证留出签名{len(tentative)}，基体尚未成立，不能当有效分母。",
             "有效候选0、明确对照0、有效留出目标0：Hit@3=0/0（未定义），Hit@5=0/0（未定义），不能写0%。OQ-R4B-001记录科学前置缺口。", ""]
    for c in cases:
        lines += [f"## {c['case']} / {c['target_paper']} ({c['target_year']})", "",
                  c["limitation"],
                  f"早于cutoff同族观察{c['pre_cutoff_family_observations']}条，仅为未认证库存；排序未运行。",
                  f"六条件同值的早期未认证示例：{c['pre_cutoff_condition_equal_unverified_examples']}；明确早期基线=[]。",
                  "留出论文候选测量（不进入早期排序）："]
        for m in c["later_candidate_measurements"]:
            lines.append(f"- {m['measurement_id']}：{m['material_mention']} / {m['value']} {m['unit']}；条件{ {k: m[k] for k in CONDITIONS} }；证据{m['evidence']}")
        lines.append("同论文原文比较项（不是认证baseline）：")
        for m in c["later_textual_comparator_not_certified_baseline"]:
            lines.append(f"- {m['mention']} / {m['value']} {m['unit']}；{m['conditions']}；证据{m['evidence']}")
        lines += ["正式候选证据=[]；正式基线证据=[]；ranking=[]；保留源值、排除推荐认证。", ""]
    (R4 / "case_studies.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"R4B observations={len(obs)}; explicit_controls={len(controls)}; verified_candidates={len(verified)}; valid_targets=0; Hit@3=null; Hit@5=null; cases=3")
    print("R4B observations_by_time=" + json.dumps(dict(side_counts), sort_keys=True))
    return report


def main():
    network_attempts = []

    def no_network(*args, **kwargs):
        network_attempts.append(True)
        raise RuntimeError("batch4 is offline; network forbidden")

    with patch.object(socket, "socket", no_network), patch.object(socket, "create_connection", no_network):
        protocol = freeze_protocol()
        r3b(protocol)
        r4b(protocol)
    assert not network_attempts
    print("model_API_calls=0; network_attempts=0; model_fits=0; historical_test_reruns=0; recommendation_entry_changes=0")


if __name__ == "__main__":
    main()
