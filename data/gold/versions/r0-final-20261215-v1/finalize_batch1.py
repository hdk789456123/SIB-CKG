"""Apply the user's batch-1 decisions; existing audit packages remain read-only."""

import copy
import csv
import hashlib
import io
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT))
from scripts.validate_gold_drafts import check_row  # noqa: E402

PRIOR = ROOT / "data/gold/versions/ai-assisted-20261215-working-v1"
REVIEW = ROOT / "outputs/audit/20261215-r0-full-source-review"
MATERIAL = ROOT / "outputs/audit/20261215-r0-material-source-followup"
ENTRY = "AI-R0-008"
DECISION_FIELDS = ["record_id", "原值", "结论", "依据类型(PDF原文/规范/无据)", "依据位置", "审核方式"]
ADOPT = {
    "P0114-G0008": "PDF物理页4直接报告倍率实验163.5 mAh/g@0.2C；页3的163.1是另一充放电描述。记录本条倍率结果，不把它认证为唯一首圈容量，不用另一数值替换。",
    "P053-G0259": "PDF物理页11直接报告26.4%/200圈/0.1 A/g；没有另一显式百分比与之冲突。6.6与24.6是容量，不以除法改写作者百分比，也不声称已经证明其算术自洽。",
    "P064-G0348": "PDF物理页6完整句与页9结论直接报告85%/500圈/1C。采纳作者报告保持率；不由83或123反算、不把形成循环与长循环基准强行合并，不认证两者算术关系。",
    "P083-G0470": "PDF物理页7直接报告该材料约120 mAh/g初始容量@5C。只记录一次作者约数，温度未唯一给出而留空，不复制成45和60摄氏度两条测量。",
    "P083-G0473": "PDF物理页7明确CoHCF约110 mAh/g；以首圈比较上下文按§6.11记录，温度不唯一则留空，前句5C不跨句填入，不为45和60摄氏度各造一条。",
    "P093-G0530": "PDF物理页5直接报告S1平均108±3 mAh/g@70mA/g；106位于该范围，不构成绝对数值矛盾。本条保留作者均值与误差；Methods的总电极质量口径明确披露，不归一化成活性物质质量，不新增代表曲线复述。",
    "P096-G0537": "PDF物理页4直接报告85.5 mAh/g@20C，但10000圈同时修饰保持率而未唯一限定该容量。按条件规则清空容量圈数，保留已明确数值/倍率，不推成首圈或10000圈终点。",
}
ADOPT_NOTES = {
    "P0114-G0008": "inherited from ¶32/PDF p3:1.5–4.4V; formula为作者名义式；倍率测试不补首圈。",
    "P053-G0259": "inherited from ¶26/PDF p4:1.4–4.3V;0.1A/g仅换单位为100mA/g；保持率使用作者原报百分数。",
    "P064-G0348": "full cell; inherited from ¶47/PDF p6:2.8–4.2V;作者直接报告85%；83/123及形成循环基准不作算术认证；Results的EC/DMC与Methods的PC+FEC写法差异保留。",
    "P083-G0470": "approx;名义无水骨架式，不补水合计量；温度不唯一、GCD全局窗口未给；不从CV/GITT或图注借窗口。",
    "P083-G0473": "approx;名义无水骨架式，不补水合计量；cycle1按§6.11首圈比较上下文；温度不唯一；5C仅在前句不继承。",
    "P093-G0530": "108±3为作者均值/误差；inherited from Methods/PDF p3:2.8–3.8V,20±2°C，温度记录设定中心20；容量按Methods总电极质量（不含集流体），不换算活性质量；106在108±3内。",
    "P096-G0537": "capacity cycle_number未唯一给出，保持空白；20C同句；inherited from ¶55/PDF p8:25±1°C，记录中心25；不补材料式、窗口或首圈。",
}


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def csv_bytes(records, fields):
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)
    return out.getvalue().encode("utf-8-sig")


def save_json(name, value):
    (HERE / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def clean_notes(text):
    text = text.split("; AI辅助审核 AI-R0-007;")[0]
    for phrase in ["历史提案，现仅整合至审核工作版", "二审提案未应用", "提案尚未回写", "提案未应用"]:
        text = text.replace(phrase, "历史来源审核")
    return text


def main():
    assert not (HERE / "manifest.json").exists(), "Do not overwrite this version"
    assert not (ROOT / "docs/thesis_planning/OPEN_QUESTIONS.md").exists()
    gold = ROOT / "data/gold/measurements.csv"
    material_path = ROOT / "data/gold/materials.csv"
    base_bytes, old_material_bytes = gold.read_bytes(), material_path.read_bytes()
    assert hashlib.sha256(base_bytes).hexdigest() == "5d5b3272de95f5d3eef6a45141f07f0d0f3a72cac8217c628e538edec41024be"
    base = rows(gold)
    assert len(base) == 572
    fields = list(base[0])
    papers = rows(ROOT / "data/gold/papers.csv")
    split_of = {p["paper_id"]: p["split"] for p in papers}
    reviews = {r["record_id"]: r for p in sorted((REVIEW / "reviews").glob("*.json")) for r in read(p)["records"]}
    inputs = {p.stem: read(p) for p in (REVIEW / "inputs").glob("*.json")}
    cases = {r["candidate_id"]: r for r in read(REVIEW / "candidate_adjudication_v1/decisions.json")["cases"]}
    old_exclusions = {d["record_id"]: d for d in read(PRIOR / "exclusion_decisions.json")["decisions"]}
    target_existing = {k for k, r in reviews.items() if r["decision"].startswith("unresolved")}
    target_candidates = {k for k, r in cases.items() if r["decision"].startswith("unresolved")}
    assert len(target_existing) == 100 and len(old_exclusions) == 19 and len(target_candidates) == 14
    assert set(ADOPT) <= target_existing
    lineage = [json.loads(line) for line in (PRIOR / "measurement_lineage.jsonl").read_text().splitlines()]
    bindings = {}

    def bind(path):
        bindings[str(path.relative_to(ROOT))] = sha(path)

    for path in [PRIOR / "artifact_sha256.json", PRIOR / "measurement_lineage.jsonl", PRIOR / "exclusion_decisions.json",
                 MATERIAL / "effective_inventory.json", MATERIAL / "issue_decisions.json",
                 ROOT / "data/gold/papers.csv", ROOT / "data/gold/annotation_guideline.md",
                 REVIEW / "candidate_adjudication_v1/decisions.json"]:
        bind(path)
    # Read source files, never execute or extend any old audit package.
    for pid, inp in inputs.items():
        pdf = ROOT / inp["pdf_path"]
        assert sha(pdf) == inp["pdf_sha256"]
        bind(pdf)
        bind(REVIEW / "inputs" / f"{pid}.json")
        bind(REVIEW / "reviews" / f"{pid}.json")
    for rid, r in reviews.items():
        assert base[r["gold_record_index"] - 1] == next(x["record"] for x in inputs[r["proposed_record"]["paper_id"]]["records"] if x["record_id"] == rid)
        sources = {s["source_id"]: s for s in inputs[r["proposed_record"]["paper_id"]]["sources"]}
        for ref in r["sources"]:
            source = sources[ref["source_id"]]
            assert source["text_sha256"] == ref["source_text_sha256"]
            assert source["text"][ref["start"]:ref["end"]] == ref["quote"]

    questions, decisions, decision_info = [], [], {}

    def location(r, pid):
        pages = sorted({int(s["source_id"].split(":")[1]) for s in r["sources"] if s["source_id"].startswith("pdf:")})
        return f"{inputs[pid]['pdf_path']}；物理页{','.join(map(str, pages))}；来源锚点见原审核JSON的本记录sources"

    def question(rid, category, action, reason, evidence):
        qid = f"OQ-R0-{len(questions) + 1:03d}"
        questions.append({"编号": qid, "记录": rid, "类别": category, "结论": action,
                          "理由": reason, "依据": evidence,
                          "需用户或来源作者确定": "若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。"})
        return qid

    def decide(rid, before, action, basis, evidence, reason, qid=""):
        decisions.append({"record_id": rid, "原值": json.dumps(before, ensure_ascii=False, separators=(",", ":")),
                          "结论": action, "依据类型(PDF原文/规范/无据)": basis,
                          "依据位置": evidence + "；理由：" + reason + ("；" + qid if qid else ""), "审核方式": "AI辅助"})
        decision_info[rid] = {"结论": action, "理由": reason, "问题编号": qid, "依据位置": evidence}

    for rid in sorted(target_existing | old_exclusions.keys(), key=lambda k: reviews[k]["gold_record_index"]):
        r = reviews[rid]
        before = base[r["gold_record_index"] - 1]
        evidence = location(r, before["paper_id"])
        if rid in old_exclusions:
            d = old_exclusions[rid]
            reason = d["rationale_zh"]
            if d["replacement_candidate_ids"]:
                reason += "替换记录：" + ",".join(d["replacement_candidate_ids"])
            if d["merge_target"]:
                reason += "归并目标：" + d["merge_target"]
            decide(rid, before, "排除", "规范", evidence, reason)
        elif rid in ADOPT:
            decide(rid, before, "采纳", "PDF原文", evidence, ADOPT[rid])
        elif rid == "P082-G0451":
            reason = "§6.3要求单一样品。as-prepared samples仅给共同下界而未明确GITT全体样品，不能当唯一材料，也不猜造四样品替代行；原记录完整归档。"
            qid = question(rid, "样品归属", "排除", reason, evidence)
            decide(rid, before, "排除", "规范", evidence, reason, qid)
        else:
            category = "样品归属" if r["decision"] == "unresolved_sample_order" else "来源/条件口径"
            reason = ("§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；" if category == "样品归属" else
                      "作者来源存在不能唯一裁定的数值或条件/统计口径差异，不以算术、曲线目测或多数表决替代作者结论；")
            reason += f"保留冻结572表中{before['material_mention']}的{before['property']}={before['value']}{before['unit']}及原有字段，不认证其科学唯一性。具体来源判断：{r['rationale_zh']}"
            for old, new in [("保留未定", "保留原值"), ("保留样品归属未定", "保留原值并登记配对问题"), ("待定", "来源问题已登记")]:
                reason = reason.replace(old, new)
            qid = question(rid, category, "保留原值", reason, evidence)
            decide(rid, before, "保留原值", "规范" if category == "样品归属" else "PDF原文", evidence, reason, qid)

    for rid in sorted(target_candidates):
        c = cases[rid]
        evidence = location(c, c["paper_id"])
        category = "样品归属" if c["decision"] == "unresolved_sample_order" else "来源/条件口径"
        reason = "不加入正式测量表；原候选数值与全部字段保留于本裁决CSV，不把配对、属性或去重缺据变成新金标。" + c["rationale_zh"]
        qid = question(rid, category, "排除", reason, evidence)
        decide(rid, c["proposed_record"], "排除", "规范", evidence, reason, qid)
    assert len(decisions) == 133 and len({d["record_id"] for d in decisions}) == 133
    assert Counter(d["结论"] for d in decisions) == {"采纳": 7, "保留原值": 92, "排除": 34}

    records, provenance, differences = [], [], []
    for item in lineage:
        rid = item["record_id"]
        if rid == "P082-G0451":
            continue
        row = copy.deepcopy(item["integrated_record"])
        action, reason, qid = "采纳", "采纳既有逐字段来源审核及候选二审；不改变作者数值。", ""
        if rid in target_existing:
            info = decision_info[rid]
            action, reason, qid = info["结论"], info["理由"], info["问题编号"]
            if action == "保留原值":
                row = copy.deepcopy(base[reviews[rid]["gold_record_index"] - 1])
            else:
                row = copy.deepcopy(reviews[rid]["proposed_record"])
                row["notes"] = ADOPT_NOTES[rid]
        row["notes"] = clean_notes(row["notes"]) + f"；AI辅助审核 {ENTRY}；结论={action}；理由={reason}" + (f"；科学问题={qid}" if qid else "")
        quote_paths = item["quote_source_paths"]
        if action == "保留原值":
            quote_paths = [f"data/gold/sheets_v2/{row['paper_id']}.md"]
        for path in quote_paths:
            bind(ROOT / path)
        text = "\n".join((ROOT / p).read_text() for p in quote_paths)
        assert not check_row(row, text), (rid, check_row(row, text))
        records.append(row)
        provenance.append({"record_id": rid, "data_record_index_1_based": len(records), "结论": action,
                           "问题编号": qid, "split": split_of[row["paper_id"]], "quote_source_paths": quote_paths,
                           "source_version": str(PRIOR.relative_to(ROOT)), "source_review_status_historical": item["source_review_status"],
                           "审核方式": "AI辅助", "登记编号": ENTRY})
    index = {p["record_id"]: i for i, p in enumerate(provenance)}
    for rid, r in sorted(reviews.items(), key=lambda t: t[1]["gold_record_index"]):
        before = base[r["gold_record_index"] - 1]
        if rid not in index:
            differences.append({"record_id": rid, "旧记录序号": r["gold_record_index"], "新记录序号": "", "结论": "排除", "变更字段": "整行排除", "理由": decision_info[rid]["理由"], "问题编号": decision_info[rid]["问题编号"]})
        else:
            pos = index[rid]
            changed = [f for f in fields if before[f] != records[pos][f]]
            info = decision_info.get(rid, {"理由": "采纳原来源审核提案", "问题编号": ""})
            differences.append({"record_id": rid, "旧记录序号": r["gold_record_index"], "新记录序号": pos + 1,
                                "结论": provenance[pos]["结论"], "变更字段": ";".join(changed), "理由": info["理由"], "问题编号": info["问题编号"]})
    for p in provenance:
        if p["record_id"] not in reviews:
            differences.append({"record_id": p["record_id"], "旧记录序号": "", "新记录序号": p["data_record_index_1_based"], "结论": "采纳", "变更字段": "新增", "理由": "采纳既有来源二审；18逐样品替代行包含在64新增中，不重复计数。", "问题编号": ""})

    inventory = read(MATERIAL / "effective_inventory.json")["inventory"]
    materials, series, missing = [], [], Counter()
    for item in inventory:
        row = copy.deepcopy(item["record"])
        for field, value in row.items():
            if not value.strip():
                row[field] = "来源未给出"
                if item["decision"] != "series_group_pending_enumeration":
                    missing[field] += 1
        action = "保留原值" if item["decision"] == "series_group_pending_enumeration" else "采纳"
        row["notes"] = clean_notes(row["notes"]) + f"；AI辅助审核 {ENTRY}；结论={action}；缺项按用户指令写来源未给出，非推算值。"
        if item["decision"] == "series_group_pending_enumeration":
            series.append({"material_id": item["material_id"], **row, "结论": "保留原值", "理由": "原文为未逐项列举的系列组，保留组，不冒充具体样品。"})
        else:
            materials.append(row)
    for issue in read(MATERIAL / "issue_decisions.json")["issues"]:
        if issue["current_status"] not in {"open_source_needed", "partially_resolved"}:
            continue
        evidence = f"{MATERIAL.relative_to(ROOT)}/issue_decisions.json#{issue['issue_id']}；原论文{issue['paper_id']}"
        question(issue["issue_id"], "材料来源/组成", "保留原值", "保留来源明示的材料身份；具体缺项写来源未给出，不猜式、配比、路线或系列成员。原问题：" + issue["issue"], evidence)

    counts = Counter(p["split"] for p in provenance)
    unresolved = Counter(q["类别"] for q in questions)
    existing_changed = [d for d in differences if d["旧记录序号"] and d["新记录序号"]]
    substantive = sum(any(f != "notes" for f in d["变更字段"].split(";") if f) for d in existing_changed)
    assert len(records) == 616 and len(materials) == 112 and len(series) == 2
    assert len(questions) == 119 and unresolved == {"样品归属": 93, "来源/条件口径": 14, "材料来源/组成": 12}
    assert all(p["结论"] in {"采纳", "保留原值"} for p in provenance)
    assert all(all(str(v).strip() for v in row.values()) for row in materials)
    assert len(differences) == 636
    for rid in target_existing - ADOPT.keys() - {"P082-G0451"}:
        before = base[reviews[rid]["gold_record_index"] - 1]
        assert all(records[index[rid]][f] == before[f] for f in fields if f != "notes")
    measurement_bytes = csv_bytes(records, fields)
    material_bytes = csv_bytes(materials, list(materials[0]))
    (HERE / "base_measurements.csv").write_bytes(base_bytes)
    (HERE / "base_materials.csv").write_bytes(old_material_bytes)
    (HERE / "decisions.csv").write_bytes(csv_bytes(decisions, DECISION_FIELDS))
    (HERE / "row_diff.csv").write_bytes(csv_bytes(differences, list(differences[0])))
    (HERE / "material_series_groups.csv").write_bytes(csv_bytes(series, list(series[0])))
    (HERE / "measurements.csv").write_bytes(measurement_bytes)
    (HERE / "materials.csv").write_bytes(material_bytes)
    (HERE / "measurement_provenance.jsonl").write_text("".join(json.dumps(p, ensure_ascii=False) + "\n" for p in provenance))
    save_json("input_bindings.json", bindings)
    (HERE / "AI_REVIEW_REGISTER.md").write_text(f"登记编号：{ENTRY}\n审核方式：AI辅助审核；非真人标注或独立盲评。\n裁决位置：decisions.csv（133条）；采纳/保留/排除逐行见row_diff.csv；materials.csv为112条，系列组另存；科学问题见docs/thesis_planning/OPEN_QUESTIONS.md。\n")
    qlines = [f"# R0科学问题（{ENTRY}）", "", "本文件不设第四种操作状态；每条均已采纳、保留原值或排除。以下119项是来源作者/用户才可确定的科学问题，不阻塞本批交付，不据此认证正式报告。", ""]
    for q in questions:
        qlines += [f"## {q['编号']} — {q['记录']}", f"类别：{q['类别']}；结论：{q['结论']}。", f"理由：{q['理由']}", f"依据：{q['依据']}", f"需确定：{q['需用户或来源作者确定']}", ""]
    (ROOT / "docs/thesis_planning/OPEN_QUESTIONS.md").write_text("\n".join(qlines))
    freeze = [f"1. 版本号：{HERE.name}；审核登记{ENTRY}，AI辅助审核。",
              f"2. 测量行数及切分：{len(records)}；dev={counts['dev']}，test={counts['test']}；论文仍为原5篇dev/25篇test，不重新分组。",
              f"3. 与旧572逐行差异：保留552、排除20、新增64；保留行完整记录修改552（含审核notes），实质字段修改{substantive}，其余仅notes；逐行ID与字段见row_diff.csv；原19建议已含在20排除中，18替代行已含在64新增中。",
              "4. 仍未定：操作结论0条悬挂；科学来源107条（样品归属93、来源/条件口径14），另材料12项；全部编号OQ-R0-001至OQ-R0-119并保留三态处置，不把保留原值当科学认证。",
              "5. 依赖本版的结论：R2字段F1/P/R、条件准确率、A–D与溯源拦截/误杀统计及R5数值题参考、样品/条件绑定、集合/排序和引用答案均须绑定本版；旧test指标仅历史，按ADR-10未重跑；R5未运行。",
              "6. 能否用于正式报告：no；来源科学问题107条及材料12项未获唯一解释、全篇漏标召回未认证，本版只报告可追溯AI辅助裁决事实，不能冒充已认证科学金标。"]
    (HERE / "R0-FREEZE.md").write_text("\n\n".join(freeze) + "\n")
    save_json("manifest.json", {"version": HERE.name, "date": datetime.now().astimezone().isoformat(), "entry_id": ENTRY,
        "review_method": "AI辅助", "decision_counts": dict(Counter(d["结论"] for d in decisions)),
        "target_decisions": 133, "measurements": len(records), "by_split": dict(counts), "materials": len(materials),
        "series_groups": len(series), "missing_material_cells_marked": dict(missing),
        "old_rows_retained": 552, "old_rows_excluded": 20, "new_rows": 64, "substantively_changed_old_rows": substantive,
        "scientific_open_measurements": 107, "scientific_open_material_issues": 12, "open_questions": 119,
        "formal_report_eligible": False, "human_review_completed": False, "test_split_rerun": False,
        "new_model_calls": 0, "new_network_requests": 0, "new_cost_CNY": None, "historical_vendor_billed_total_CNY": None,
        "gpu_training_authorized": False, "gpu_training_started": False,
        "measurements_sha256": hashlib.sha256(measurement_bytes).hexdigest(), "materials_sha256": hashlib.sha256(material_bytes).hexdigest()})
    # Publish only after every in-memory decision, scope, reference and count check.
    assert gold.read_bytes() == base_bytes and material_path.read_bytes() == old_material_bytes
    gold.write_bytes(measurement_bytes)
    material_path.write_bytes(material_bytes)
    print("decisions=133; 采纳=7; 保留原值=92; 排除=34; fourth_state=0")
    print(f"measurements={len(records)}; dev={counts['dev']}; test={counts['test']}; old_retained=552; old_excluded=20; new=64")
    print(f"materials=112; series_groups=2; empty_material_cells=0; explicit_missing_cells={sum(missing.values())}")
    print("open_questions=119; scientific_measurement_issues=107; scientific_material_issues=12; formal_report=no")
    print(f"substantively_changed_old_rows={substantive}; model_calls=0; test_split_rerun=0; GPU_training=0")


if __name__ == "__main__":
    main()
