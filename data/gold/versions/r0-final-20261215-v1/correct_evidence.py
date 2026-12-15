"""Apply the user's evidence-label correction without reopening frozen science."""

import csv
import hashlib
import io
import json
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
REVIEW = ROOT / "outputs/audit/20261215-r0-full-source-review"
ENTRY = "AI-R0-009"
BASIS = "依据类型(PDF原文/规范/无据)"
SELECT = {
    "P0131-G0052": [(12, "whole weight")],
    "P0180-G0147": [(5, "total mass")],
    "P0217-G0212": [(4, "both NLCR-Ar and NLCR-Air showed")],
    "P0221-G0224": [(8, "midpoint")],
    "P0221-G0225": [(8, "whole battery")],
    "P050-G0238": [(3, "3.4")],
    "P058-G0313": [(4, "110")],
    "P058-G0314": [(4, "3.7")],
    "P058-G0315": [(4, "3.7")],
    "P058-G0317": [(4, "greater than 91")],
    "P061-G0333": [(9, "70:30:5"), (4, "70:30:0")],
    "P073-G0390": [(4, "almost 100")],
    "P073-G0391": [(4, "nearly 100")],
    "P079-G0402": [(7, "average voltage")],
    "P082-G0451": [(6, "based on GITT are all higher")],
    "P084-G0477": [(6, "replacing Na+ by K+"), (6, "215")],
    "P084-G0479": [(5, "98.3")],
    "P084-G0481": [(6, "replacing Na+ by K+"), (6, "97%")],
    "P084-G0482": [(6, "replacing Na+ by K+"), (6, "95.9")],
    "P096-G0539": [(4, "discharge capacities for four")],
    "P073-full-first-reversible-efficiency-unverified": [(6, "93.1")],
    "P093-T2-S1-70": [(5, "Table 2")],
    "P093-initial-S1-109-vs108": [(1, "109"), (8, "108")],
}
SUMMARIES = {
    "P0114-G0008": "倍率段直接报告163.5，区别于另一测试的163.1。",
    "P053-G0259": "结论直接报告26.4%，不以容量除法替换。",
    "P064-G0348": "正文及结论直接报告85%，不反算循环基准。",
    "P083-G0470": "正文约120及5C明确，温度未唯一对应。",
    "P083-G0473": "正文约110明确，不跨句补倍率或温度。",
    "P093-G0530": "正文均值108±3明确，保留原报质量口径。",
    "P096-G0537": "85.5及20C明确，容量对应圈数未明。",
    "P0131-G0052": "145按整个软包质量，不换算正极质量。",
    "P0180-G0147": "151.5按正负极总质量，不作正极质量指标。",
    "P0217-G0212": "两样品共同约110，拆分替代联合样品行。",
    "P0221-G0224": "3.2为中点电压，非已确认整体平均电压。",
    "P0221-G0225": "154明确按整电池质量，不换算。",
    "P050-G0238": "3.4只对应局部斜坡，不能代整体平均。",
    "P058-G0313": "两种组分共同110，拆分为逐样品记录。",
    "P058-G0314": "3.7用于能量讨论，未认证整体实验均压。",
    "P058-G0315": "两种组分共同400，拆分为逐样品记录。",
    "P058-G0317": "两种组分共同容量下界，拆分且保留下界。",
    "P061-G0333": "70:30:5即默认配方，130为重复复述。",
    "P073-G0390": "两样品共同近100%保持率，逐样品替代。",
    "P073-G0391": "两样品共同近100%首效，逐样品替代。",
    "P079-G0402": "两样品共同平均电压3.5，逐样品替代。",
    "P082-G0451": "共同GITT下界未列全受测样品，不猜拆分。",
    "P084-G0477": "215来自K电解液，排除出钠体系。",
    "P084-G0479": "98.3仅标往返效率，未确认首圈库仑效率。",
    "P084-G0481": "97%万圈保持率属于K电解液。",
    "P084-G0482": "95.9为K体系往返效率，非钠首效。",
    "P096-G0539": "四电极共同约120，改为四条逐样品记录。",
    "P0114-G0014": "五个容量对应六个倍率，配对不能唯一确定。",
    "P0180-G0148": "正文与图注倍率不同，保留原值并披露。",
    "P053-G0257": "摘要63.8与结论63.9不同，正文未给百分数。",
    "P089-G0504": "非结果区87.0与87.7冲突，结果段无定值。",
    "P099-G0551": "两样品同报126.9却称高低不同，来源不自洽。",
    "P099-G0553": "两样品同报126.9却称高低不同，来源不自洽。",
    "P099-G0567": "摘要68.5与结论63.5不同，不能反算定夺。",
    "P073-full-first-reversible-efficiency-unverified": "93.1仅称首圈可逆效率，未确认ICE定义。",
    "P093-T2-S1-70": "表中106与108±3相容，独立测量去重未明。",
    "P093-initial-S1-109-vs108": "109与108统计及测试口径未统一，避免重计。",
}


def read(path):
    return json.loads(path.read_text())


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path, records, fields):
    text = io.StringIO(newline="")
    writer = csv.DictWriter(text, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)
    path.write_bytes(text.getvalue().encode("utf-8-sig"))


def main():
    target = HERE / "decisions.csv"
    original_sha = hashlib.sha256(target.read_bytes()).hexdigest()
    decisions = rows(target)
    assert "依据摘要" not in decisions[0], "correction already applied"
    reviews = {r["record_id"]: r for p in (REVIEW / "reviews").glob("*.json") for r in read(p)["records"]}
    cases = {r["candidate_id"]: r for r in read(REVIEW / "candidate_adjudication_v1/decisions.json")["cases"]}
    inputs = {p.stem: read(p) for p in (REVIEW / "inputs").glob("*.json")}
    anchors, relabeled = [], 0
    for d in decisions:
        rid = d["record_id"]
        source = reviews.get(rid, cases.get(rid))
        pdf_refs = [s for s in source["sources"] if s["source_id"].startswith("pdf:")]
        assert pdf_refs
        if d[BASIS] == "规范":
            d[BASIS] = "PDF原文"
            relabeled += 1
        summary = SUMMARIES.get(rid)
        if summary is None:
            if rid.startswith("P0114-NMMO-"):
                summary = "原文五容量配六倍率，新增数值的倍率归属缺据。"
                SELECT[rid] = [(4, "undoped NMMO")]
            elif rid.startswith("P0131-rate-retention"):
                summary = "两个保持率只有顺序对应，缺独立样品交叉证据。"
                SELECT[rid] = [(5, "74.63")]
            elif rid.startswith("P0171-missing-EIS-"):
                summary = "最快比较只锁定一项，其余扩散系数配对缺据。"
                SELECT[rid] = [(6, "diffusion coefficients for NMT")]
            elif rid.startswith("P0171-missing-"):
                summary = "样品下标已恢复，但容量配对仍缺交叉证据。"
                SELECT[rid] = [(3, "while NMT")]
            else:
                assert d["结论"] == "保留原值"
                summary = "并列样品与数值仅有顺序配对，缺独立交叉证据。"
        assert len(summary) <= 40
        d["依据摘要"] = summary
        if d["结论"] != "排除":
            continue
        pid = json.loads(d["原值"])["paper_id"]
        locations = []
        for page, needle in SELECT[rid]:
            refs = [s for s in pdf_refs if s["source_id"] == f"pdf:{page}" and needle.lower() in s["quote"].lower()]
            assert refs, (rid, page, needle)
            ref = refs[0]
            raw = ref["quote"]
            hit = raw.lower().index(needle.lower())
            begin, end = max(0, hit - 115), min(len(raw), hit + len(needle) + 250)
            quote = raw[begin:end]
            assert len(quote) >= 20
            full = next(s for s in inputs[pid]["sources"] if s["source_id"] == ref["source_id"])
            start = ref["start"] + begin
            assert full["text"][start:start + len(quote)] == quote
            anchors.append({"record_id": rid, "file": inputs[pid]["pdf_path"], "physical_page": page,
                            "start": start, "end": start + len(quote), "quote": quote,
                            "source_text_sha256": ref["source_text_sha256"]})
            locations.append(f"文件：{inputs[pid]['pdf_path']}；物理页：{page}；原文片段：『{quote}』")
        reason = d["依据位置"].split("；理由：", 1)[1]
        d["依据位置"] = "；".join(locations) + "；理由：" + reason
    assert len(decisions) == 133 and relabeled == 119
    assert len({a["record_id"] for a in anchors}) == 34
    assert all(d[BASIS] == "PDF原文" for d in decisions)
    provenance = [json.loads(line) for line in (HERE / "measurement_provenance.jsonl").read_text().splitlines()]
    present = {p["record_id"]: p for p in provenance}
    questions = (ROOT / "docs/thesis_planning/OPEN_QUESTIONS.md").read_text()
    qrows = re.findall(r"^## (OQ-R0-\d{3}) — (.+)$\n类别：([^；]+)；结论：([^。]+)。", questions, re.M)
    membership = []
    for qid, rid, category, action in qrows:
        if rid.startswith("MI-"):
            continue
        p = present.get(rid)
        membership.append({"question_id": qid, "record_id": rid, "category": category, "decision": action,
                           "in_frozen_measurements": int(p is not None),
                           "measurement_row_1_based": p["data_record_index_1_based"] if p else "",
                           "split": p["split"] if p else "not_in_frozen_table"})
    assert len(membership) == 107 and sum(r["in_frozen_measurements"] for r in membership) == 92
    write_csv(target, decisions, list(decisions[0]))
    write_csv(HERE / "sensitivity_membership.csv", membership, list(membership[0]))
    (HERE / "exclusion_source_anchors.json").write_text(json.dumps(anchors, ensure_ascii=False, indent=2) + "\n")
    correction = {"entry_id": ENTRY, "review_method": "AI辅助审核", "previous_decisions_sha256": original_sha,
                  "basis_changes": relabeled, "summary_cells_added": 133, "exclusions_with_direct_anchors": 34,
                  "frozen_measurement_edits": 0, "frozen_material_edits": 0,
                  "sensitivity": {"issue_ids": 107, "in_frozen_table": 92, "already_excluded": 15,
                                  "inclusive_rows": 616, "exclusive_rows": 524,
                                  "metric_bias_direction": "不确定"}}
    (HERE / "evidence_correction.json").write_text(json.dumps(correction, ensure_ascii=False, indent=2) + "\n")
    print(f"basis_relabels={relabeled}; exclusion_PDF_original=34; direct_anchor_records=34; summaries=133; summary_max_chars={max(len(d['依据摘要']) for d in decisions)}")
    print("scientific_issue_ids=107; frozen_affected_rows=92; already_excluded=15; inclusive_rows=616; exclusive_rows=524; measurement_edits=0")
    print("sensitivity_distribution=" + json.dumps(dict(Counter(r["category"] for r in membership)), ensure_ascii=False))


if __name__ == "__main__":
    main()
