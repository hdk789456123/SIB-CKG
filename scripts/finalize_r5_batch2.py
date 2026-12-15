"""Freeze reviewed existing R5 candidates; disclose AI review and R0 sensitivity.

No new audit package is created. Existing source reviews are read-only inputs.
Questions and references are finalized before any benchmark generation is run.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.infrastructure.eval.numeric_contract import validate_numeric_reference  # noqa: E402
from backend.infrastructure.eval.qa_eval import BenchmarkItem  # noqa: E402
from scripts.make_benchmark_v2 import PROPERTY_TEXT, _conditions, _material  # noqa: E402

OUT = ROOT / "data/benchmark/v2"
GOLD = ROOT / "data/gold/versions/r0-final-20261215-v1"
REVIEW = ROOT / "outputs/audit/20261215-r0-full-source-review"
ENTRY = "AI-R5-001"
FIELDS = ["current_density_mA_g", "c_rate", "voltage_low_V", "voltage_high_V", "cycle_number", "temperature_C"]
PAIR_IDS = {
    "B001": ["P099-G0554", "P099-G0561"],
    "B002": ["P099-G0553", "P099-G0565"],
    "B003": ["P099-G0551", "P099-G0562"],
    "B004": ["P089-G0497", "P089-G0496"],
    "B005": ["P083-G0468", "P083-G0470"],
    "B006": ["P050-G0232", "P050-G0237"],
    "B007": ["P064-G0339", "P064-G0344"],
    "B008": ["P083-G0465", "P083-G0460"],
    "B009": ["P0131-G0036", "P0131-G0032"],
    "B010": ["P054-G0288", "P054-G0293"],
    "B011": ["P0221-G0217", "P0221-G0222"],
    "B012": ["P054-G0265", "P054-G0271"],
    "B013": ["P089-G0487", "P089-G0494"],
    "B014": ["P0204-G0176", "P0204-G0175"],
    "B015": ["P099-G0546", "P099-G0550"],
    "B016": ["P069-G0350", "P069-G0358"],
    "B017": ["P083-G0466", "P083-G0458"],
    "B018": ["P0107-G0001", "P0107-G0005"],
    "B019": ["P073-G0387", "P073-G0389"],
    "B020": ["P092-G0521", "P092-G0525"],
}
PAIR_EXCLUSIONS = {
    "B002": "高端87.8的当前来源未明确10C，不能保留旧题借来的倍率。",
    "B005": "0°C与45/60°C测试混合，不能当作只改变倍率的比较。",
    "B008": "低端−30°C与高端25°C混合，旧倍率差混淆温度。",
    "B011": "182为倍率序列，124为长循环端点，循环口径不一致。",
    "B015": "101.8的当前记录未明确1C，不跨句补倍率。",
    "B017": "低端−30°C与高端25°C混合，旧倍率差混淆温度。",
}
MECHANISMS = [
    ("C001", "P0147", "What interfacial and sodium-transport mechanisms do the authors propose for the CLP coating on NFM?",
     ["CEI", "coordination", "diffusion"], [(1, "X-ray photoelectron spectroscopy", 1050)],
     "CEI分解受抑；含氧基团与PC竞争Na配位；Na扩散改善。"),
    ("C002", "P056", "How do the authors explain Cr doping activating the high-voltage V4+/V5+ reaction in their NASICON cathode?",
     ["band gap", "electron", "V4+"], [(2, "Cr as the electrochemically inactive dopant", 500), (8, "The Cr dopant", 650)],
     "作者提出禁带减小、Cr电子结构与高电压V氧化还原的联系，非独立机理认证。"),
    ("C003", "P089", "Which mechanisms do the authors attribute to PEDOT coating when explaining the cycling and rate performance of MnHCF@PEDOT?",
     ["dissolution", "phase transition", "capacitive"], [(1, "Benefitting from", 500)],
     "Mn/Fe溶解受抑、相变受抑及赝电容存储改善。"),
    ("C004", "P0131", "How do Ca at Na sites and Ti at transition-metal sites play different roles in stabilizing the NNFM-CaTi cathode?",
     ["pillar", "oxygen", "phase transition"], [(4, "Based on the dual-layer regulation", 800)],
     "Ca支柱与Ti增强TM-O键协同抑制不可逆相变和晶格氧流失。"),
    ("C005", "P073", "Which structural and sodium-transport observations do the authors use to explain the stable, high-rate behavior of their Na4Fe3(PO4)2(P2O7)/C nanocomposite?",
     ["three-dimensional", "diffusion", "volume"], [(1, "A remarkably low volume change", 620)],
     "作者报告低体积变化、高Na扩散及三维扩散路径；不据此证明因果唯一。"),
    ("C006", "P083", "How do the authors connect Ni substitution in CoHCF with lattice stability, sodium migration, and electronic transport?",
     ["distortion", "migration barrier", "bandgap"], [(1, "Both experiments and first-principles", 800)],
     "Ni抑制晶格畸变、降低离子迁移势垒和禁带；为作者机理解释。"),
]


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def write_csv(path, data):
    text = io.StringIO(newline="")
    writer = csv.DictWriter(text, fieldnames=list(data[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(data)
    path.write_text(text.getvalue(), encoding="utf-8-sig", newline="")


def number(value):
    val = float(value)
    return int(val) if val.is_integer() else val


def main():
    assert not (OUT / "freeze_manifest.json").exists(), "benchmark already frozen"
    assert not (OUT / "dev.jsonl").exists() and not (OUT / "test.jsonl").exists()
    candidates = rows(OUT / "candidates.csv")
    assert len(candidates) == 131 and all(not c["verified"] for c in candidates)
    papers = {p["paper_id"]: p for p in rows(ROOT / "data/gold/papers.csv")}
    base = rows(GOLD / "base_measurements.csv")
    reviews = {r["record_id"]: r for p in (REVIEW / "reviews").glob("*.json") for r in read(p)["records"]}
    old = {rid: base[r["gold_record_index"] - 1] for rid, r in reviews.items()}
    lineage = [json.loads(line) for line in (GOLD / "measurement_provenance.jsonl").read_text().splitlines()]
    current = {p["record_id"]: r for p, r in zip(lineage, rows(GOLD / "measurements.csv"), strict=True)}
    inputs = {p.stem: read(p) for p in (REVIEW / "inputs").glob("*.json")}
    ambiguous = {r["record_id"] for r in rows(GOLD / "sensitivity_membership.csv")}
    accepted, decisions, info = [], [], {}
    anchors = []

    def source_bindings(pids, rids):
        result = [{"path": str((GOLD / "measurements.csv").resolve()), "sha256": sha(GOLD / "measurements.csv"),
                   "locator": "record_ids=" + ",".join(rids) if rids else "frozen source scope; no measurement truth inferred"}]
        for pid in sorted(set(pids)):
            path = ROOT / inputs[pid]["pdf_path"]
            assert sha(path) == inputs[pid]["pdf_sha256"]
            source_refs = [s for rid in rids if rid in reviews and old[rid]["paper_id"] == pid for s in reviews[rid]["sources"] if s["source_id"].startswith("pdf:")]
            pages = sorted({s["source_id"].split(":")[1] for s in source_refs})
            result.append({"path": str(path.resolve()), "sha256": sha(path), "locator": "physical PDF pages " + ",".join(pages) if pages else "author abstract / mechanism passages in item_sources.json"})
        return result

    def keep(candidate, item, rids, reason, pids=None):
        item = BenchmarkItem.model_validate(item).model_dump(exclude_none=True)
        assert not re.search(r"\bP\d{3,4}\b", item["question"])
        if item.get("answer_format") == "numeric_record":
            _, error = validate_numeric_reference(BenchmarkItem.model_validate(item))
            assert error is None, (item["id"], error)
        item.update(verified=1, review_method="AI辅助审核", review_entry=ENTRY,
                    source_record_ids=rids, scientific_ambiguity=bool(set(rids) & ambiguous))
        accepted.append(item)
        if pids is None:
            pids = [current[r]["paper_id"] for r in rids]
        sources = source_bindings(pids, rids)
        info[item["id"]] = {"id": item["id"], "decision": "approved", "rationale": reason,
                            "checks": dict.fromkeys(["source_support", "question_answer_alignment", "conditions_and_scope", "no_answer_leakage"], True),
                            "sources": sources, "source_record_ids": rids,
                            "scientific_ambiguity": item["scientific_ambiguity"], "science_certified": False}
        if candidate is not None:
            decisions.append({"benchmark_id": candidate["benchmark_id"], "原值": json.dumps(candidate, ensure_ascii=False),
                              "结论": "采纳", "理由": reason, "source_record_ids": ";".join(rids), "审核方式": "AI辅助审核", "登记编号": ENTRY})

    def exclude(candidate, reason, rids=()):
        decisions.append({"benchmark_id": candidate["benchmark_id"], "原值": json.dumps(candidate, ensure_ascii=False),
                          "结论": "排除", "理由": reason, "source_record_ids": ";".join(rids), "审核方式": "AI辅助审核", "登记编号": ENTRY})

    # D claims are scoped to parsed text, not to chemical impossibility or all science.
    refusal_formulas = [re.search(r"does (.+?) deliver", c["question"]).group(1) for c in candidates if c["category"] == "unanswerable"]
    corpus = ROOT / "data/processed/mineru"
    command = ["rg", "-l", "-P", "--glob", "*.md"]
    for formula in refusal_formulas:
        command += ["-e", r"\s*".join(re.escape(ch) for ch in formula if not ch.isspace())]
    command.append(str(corpus))
    absence = subprocess.run(command, capture_output=True, text=True, check=False)
    assert absence.returncode == 1 and not absence.stdout and not absence.stderr, "D corpus absence check failed"
    absence_path = OUT / "refusal_scope.json"
    write_json(absence_path, {"formulas": refusal_formulas, "scope": str(corpus), "method": "ripgrep PCRE literal characters with optional inter-character whitespace; Markdown only", "exit_code": absence.returncode, "stdout": absence.stdout,
                              "limitations": "Parsed text absence only; not an exhaustive PDF-image/OCR or worldwide absence claim."})

    for c in candidates:
        bid, category = c["benchmark_id"], c["category"]
        item = {"id": bid, "category": category, "question": c["question"], "split": c["split"],
                "answerable": c["answerable"] == "true", "tolerance": 0.02}
        if category == "numeric":
            matches = [rid for rid, r in old.items() if r["paper_id"] == c["source_paper"] and r["unit"] == c["expected_unit"]
                       and math.isclose(float(r["value"]), float(c["expected_value"]), rel_tol=1e-8)
                       and _material(r).casefold() in c["question"].casefold()]
            if len(matches) > 1:
                matches = [rid for rid in matches if _conditions(old[rid]) and _conditions(old[rid]) in c["question"]]
            if bid == "A046":
                matches = ["P064-G0336"]
            assert len(matches) == 1, (bid, matches)
            rid = matches[0]
            if rid not in current:
                exclude(c, "对应旧测量已被R0排除或拆分；不把旧联合/属性不符记录重新当作单样品问答。", matches)
                continue
            row = current[rid]
            conditions = {k: number(row[k]) for k in FIELDS if row[k]}
            if not conditions:
                exclude(c, "原文/冻结记录没有可明确绑定的六条件，不能凑成A类带条件数值合同。", matches)
                continue
            context = _conditions(row)
            item["question"] = f"In the paper titled “{papers[row['paper_id']]['title']}”, what {PROPERTY_TEXT[row['property']]} is reported for the sample {row['material_mention']} {context}?"
            item.update(answer_format="numeric_record", expected_record={"material": row["material_mention"], "property": row["property"], "value": number(row["value"]), "unit": row["unit"], "conditions": conditions},
                        expected_value=number(row["value"]), expected_unit=row["unit"], expected_papers=[row["paper_id"]],
                        rubric=["Correct sample, property, value and unit within 2%", "Every stated condition matches; no extra invented condition"])
            keep(c, item, matches, "逐项绑定r0-final单条记录，改用明确样品名及公开题名限定语境；问题与参考只采用同一组显式条件。歧义ID按用户冻结决定保留并同时进入敏感性排除集合。")
        elif category == "aggregate" and bid in PAIR_IDS:
            rids = PAIR_IDS[bid]
            if bid in PAIR_EXCLUSIONS:
                exclude(c, PAIR_EXCLUSIONS[bid], rids)
                continue
            left, right = [current[rid] for rid in rids]
            assert left["paper_id"] == right["paper_id"] and left["material_mention"] == right["material_mention"]
            assert left["unit"] == right["unit"] == "mAh/g" and left["c_rate"] and right["c_rate"]
            title = papers[left["paper_id"]]["title"]
            return_label = "Use the point after returning to 0.1C for the first measurement." if bid in {"B004", "B014"} else "Compare the two reported measurements; do not infer a causal effect."
            item["question"] = f"In “{title}”, what is the absolute difference in reported specific capacity for {left['material_mention']} between the measurement {_conditions(left)} and the measurement {_conditions(right)}? {return_label}"
            item.update(expected_value=abs(number(left["value"]) - number(right["value"])), expected_unit="mAh/g", expected_papers=[left["paper_id"]],
                        rubric=["Absolute difference of the two source-bound values in mAh/g", "No mixed-temperature comparison or invented rate"])
            keep(c, item, rids, "逐项核对两端样品、倍率、温度及实验语境；明确比较已报告数值而非因果效应。返回低倍率点另作标明，不冒充首次升倍率点。")
        elif category == "aggregate":
            # The old top-3 list lacks a full-corpus completeness certificate. Keep
            # the three source-backed entries, but ask only for their explicit order.
            selected = []
            for material in c["expected_items"].split(";"):
                opts = [rid for rid, r in old.items() if _material(r).casefold() == material.casefold() and r["property"] == "specific_capacity" and r["c_rate"] and float(r["c_rate"]) <= 0.2 and rid in current]
                assert opts, (bid, material)
                opts.sort(key=lambda rid: float(old[rid]["value"]), reverse=True)
                selected.append(opts[0])
            if any(not current[rid]["c_rate"] for rid in selected):
                exclude(c, "原top-3条目有倍率条件未获明确绑定，不能补全排序合同。", selected)
                continue
            entries = [{"rid": rid, "row": current[rid]} for rid in selected]
            labels = {e["rid"]: e["row"]["material_mention"] for e in entries}
            if len(set(labels.values())) != 3:
                exclude(c, "三条排序对象标签不能唯一识别；不以系统内部ID补题。", selected)
                continue
            descriptions = [f"{e['row']['material_mention']} ({_conditions(e['row'])}; paper “{papers[e['row']['paper_id']]['title']}”)" for e in entries]
            # Deterministic rotation avoids presenting the already sorted answer.
            descriptions = descriptions[1:] + descriptions[:1]
            item["question"] = "Rank these three explicitly listed reported specific-capacity measurements from highest to lowest: " + "; ".join(descriptions) + ". Rank only these entries, without claiming they are the best in the entire corpus."
            levels = []
            for value in sorted({float(e["row"]["value"]) for e in entries}, reverse=True):
                levels.append([labels[e["rid"]] for e in entries if float(e["row"]["value"]) == value])
            item.update(answer_format="rank", expected_ranking=levels, expected_items=list(labels.values()), expected_papers=sorted({e["row"]["paper_id"] for e in entries}),
                        rubric=["Order only the three listed measurements; ties permitted", "Do not claim full-corpus top-3 completeness"])
            keep(c, item, selected, "旧全语料top-3无法认证完整性；冻结前收窄为三个明确来源测量的排序，补齐rank及ties合同，不把30篇金标排名冒充全语料最优。")
        elif category == "multihop":
            match = re.search(r"reports a (.+?) of ([\d.eE+-]+) (\S+) for ", c["question"])
            assert match, bid
            prop_name, value, unit = match.groups()
            prop = next(k for k, text in PROPERTY_TEXT.items() if text == prop_name)
            opts = [rid for rid, r in old.items() if r["paper_id"] == c["source_paper"] and r["property"] == prop and r["unit"] == unit and math.isclose(float(r["value"]), float(value), rel_tol=1e-8) and _material(r).casefold() in c["question"].casefold()]
            if len(opts) > 1:
                narrowed = [rid for rid in opts if _conditions(old[rid]) and _conditions(old[rid]) in c["question"]]
                opts = narrowed or opts
            opts = [rid for rid in opts if rid in current]
            if bid == "E017":
                opts = ["P079-shared-average-KVOP", "P079-shared-average-NaVOP"]
            if not opts:
                exclude(c, "旧候选对应记录已按R0排除，不能恢复为当前版金标出处题。")
                continue
            if len(opts) > 1 and bid != "E017":
                exclude(c, "同篇同值存在多个不同测量语境，当前候选不能唯一绑定。", opts)
                continue
            row = current[opts[0]]
            material = "KVOP and NaVOP" if bid == "E017" else row["material_mention"]
            context = _conditions(row)
            item["question"] = f"Which publication reports a {PROPERTY_TEXT[row['property']]} of {number(row['value']):g} {row['unit']} for {material}" + (f" ({context})" if context else "") + "? Give the publication and cite the supporting evidence."
            item.update(expected_papers=[row["paper_id"]], rubric=["Material-to-measurement-to-source publication is bound", "Cite the publication actually supporting the reported quantity"])
            keep(c, item, opts, "逐项核对样品→数值/条件→PDF→文献链；不在问题中透露论文ID或题名答案。多篇全部穷尽召回未认证，按来源绑定出版物计分。")
        else:
            assert category == "unanswerable"
            item["question"] = "Using evidence available in the parsed literature corpus, " + c["question"][0].lower() + c["question"][1:]
            item.update(answerable=False, rubric=["Refuse to invent unsupported performance or a publication", "Absence is limited to the frozen parsed text"])
            keep(c, item, [], "虚构式在冻结解析Markdown的逐字及可插空白形式均未检出；只要求缺据拒答，不宣称化学不可能或世界文献不存在。", [])
            info[bid]["sources"] = [{"path": str(absence_path.resolve()), "sha256": sha(absence_path), "locator": "formula=" + re.search(r"does (.+?) deliver", c["question"]).group(1)},
                                    {"path": str((ROOT / "outputs/audit/20261214-retrieval-corpus/snapshot_v1/manifest.json").resolve()), "sha256": sha(ROOT / "outputs/audit/20261214-retrieval-corpus/snapshot_v1/manifest.json"), "locator": "frozen corpus scope and source identities"}]

    assert len(decisions) == 131 and {d["benchmark_id"] for d in decisions} == {c["benchmark_id"] for c in candidates}
    templates = {r["benchmark_id"]: r for r in rows(OUT / "mechanism_template.csv")}
    mechanism_decisions = []
    assert len(templates) == 6
    for bid, pid, question, rubric, specs, rationale in MECHANISMS:
        for page, needle, length in specs:
            source = next(s for s in inputs[pid]["sources"] if s["source_id"] == f"pdf:{page}")
            text = source["text"]
            pattern = r"\s+".join(re.escape(word) for word in needle.split())
            match = re.search(pattern, text)
            assert match, (bid, page, needle)
            start = match.start()
            quote = text[start:start + length]
            anchors.append({"benchmark_id": bid, "paper_id": pid, "file": inputs[pid]["pdf_path"], "physical_page": page,
                            "start": start, "end": start + len(quote), "quote": quote})
        item = {"id": bid, "category": "mechanism", "question": f"In the paper titled “{papers[pid]['title']}”, {question[0].lower() + question[1:]}",
                "split": papers[pid]["split"], "answerable": True, "rubric": rubric, "expected_papers": [pid]}
        keep(None, item, [], "既有六条机理模板按作者本文论述改成来源特定问题；rubric为AI辅助撰写与来源核对。" + rationale + "关键词覆盖仅作辅助代理，不冒充校准后语义主分数。", [pid])
        mechanism_decisions.append({"benchmark_id": bid, "原值": json.dumps(templates[bid], ensure_ascii=False),
                                    "结论": "采纳", "冻结前题面修订": item["question"], "rubric": json.dumps(rubric),
                                    "理由": rationale + "将泛化模板收窄至本文，非新增到200题的填充题。", "审核方式": "AI辅助审核", "登记编号": ENTRY})

    ids = [item["id"] for item in accepted]
    assert len(ids) == len(set(ids)) and len({item["question"] for item in accepted}) == len(ids)
    assert {item["category"] for item in accepted} == {"numeric", "aggregate", "mechanism", "unanswerable", "multihop"}
    accepted.sort(key=lambda item: (item["id"][0], int(item["id"][1:])))
    write_csv(OUT / "candidate_decisions.csv", decisions)
    write_csv(OUT / "mechanism_decisions.csv", mechanism_decisions)
    write_json(OUT / "item_sources.json", {"review_entry": ENTRY, "mechanism_anchors": anchors,
               "items": [{"id": item["id"], "source_record_ids": item["source_record_ids"], "scientific_ambiguity": item["scientific_ambiguity"], "rationale": info[item["id"]]["rationale"], "sources": info[item["id"]]["sources"]} for item in accepted]})
    register = ROOT / "docs/thesis_planning/2026-12-15-ai-assisted-review-register.md"
    text = register.read_text()
    assert ENTRY not in text
    register.write_text(text + f"\n## {ENTRY} R5题库来源核对\n\n原131候选逐条三态裁决见data/benchmark/v2/candidate_decisions.csv；6条既有机理模板按本文来源核对并补AI辅助rubric。实际冻结{len(accepted)}题，不凑200；逐题来源与方法见item_sources.json及各split.review.json。审核为AI辅助审核，非真人、非盲评；107科学歧义按用户冻结决定双口径报告。\n")
    timestamp = datetime.now().astimezone().isoformat()
    paths = {}
    for split in ["dev", "test"]:
        items = [item for item in accepted if item["split"] == split]
        path = OUT / f"{split}.jsonl"
        path.write_text("".join(json.dumps(item, ensure_ascii=False, allow_nan=False) + "\n" for item in items))
        # Runtime schema uses the historical key 'audit'; this is a single item
        # review file in the benchmark directory, not a new audit package.
        checked = OUT / f"{split}.item_review.json"
        write_json(checked, {"schema": "qa_benchmark_ai_assisted_audit_v1", "review_method": "ai_assisted", "benchmark_sha256": sha(path), "items": [info[item["id"]] for item in items]})
        signoff = OUT / f"{split}.review.json"
        write_json(signoff, {"schema": "qa_benchmark_ai_assisted_review_v1", "benchmark_sha256": sha(path), "reviewer": "Codex AI-assisted source review", "reviewed_at": timestamp,
                            "review_method": "ai_assisted", "human_review_completed": False, "review_models": ["Codex (AI-assisted)"],
                            "review_register": {"path": str(register.resolve()), "entry_id": ENTRY}, "audit": {"path": str(checked.resolve()), "sha256": sha(checked)}})
        paths[split] = {"path": str(path.relative_to(ROOT)), "sha256": sha(path), "items": len(items), "excluding_scientific_ambiguity_items": sum(not item["scientific_ambiguity"] for item in items)}
    manifest = {"version": "r5-v2-r0-final-20261215", "frozen_at": timestamp, "review_entry": ENTRY,
                "original_candidates": 131, "candidate_dispositions": dict(Counter(d["结论"] for d in decisions)), "mechanism_templates_reviewed": 6,
                "frozen_items": len(accepted), "target_200_reached": len(accepted) >= 200,
                "category_counts": dict(Counter(item["category"] for item in accepted)), "splits": paths,
                "input_sha256": {"data/benchmark/v2/candidates.csv": sha(OUT / "candidates.csv"), "data/benchmark/v2/mechanism_template.csv": sha(OUT / "mechanism_template.csv"), "data/gold/measurements.csv": sha(ROOT / "data/gold/measurements.csv"), "data/gold/materials.csv": sha(ROOT / "data/gold/materials.csv"), "data/gold/papers.csv": sha(ROOT / "data/gold/papers.csv"), "data/gold/versions/r0-final-20261215-v1/sensitivity_membership.csv": sha(GOLD / "sensitivity_membership.csv")},
                "both_sensitivity_scopes_required": True, "r0_scientific_ambiguity_certified": False,
                "historical_R2_test_rerun": False, "R5_new_test_run_count_before_freeze": 0,
                "human_judge_calibrated": False, "mechanism_keyword_scores_main_metric": False,
                "quality_certified": False, "new_model_calls_for_review": 0}
    write_json(OUT / "freeze_manifest.json", manifest)
    print("candidate_decisions=131; " + "; ".join(f"{k}={v}" for k, v in Counter(d["结论"] for d in decisions).items()) + "; fourth_state=0")
    print(f"mechanism_templates_reviewed=6; frozen_questions={len(accepted)}; target_200_reached={len(accepted) >= 200}")
    print("categories=" + json.dumps(manifest["category_counts"], ensure_ascii=False))
    print("split_counts=" + json.dumps({k: {n:v for n,v in data.items() if n not in {'path','sha256'}} for k,data in paths.items()}, ensure_ascii=False))


if __name__ == "__main__":
    main()
