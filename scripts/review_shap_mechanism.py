"""Audit existing SHAP values and record AI-assisted interpretation decisions.

Only reads the fitted-model artifacts. Does not load/refit a model, resample the
explanations, recompute SHAP, or remove a model feature. A judgment of exclusion
excludes a scientific interpretation, not a column in the frozen model.
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.eval_batch4_offline import (
    ML,
    R3,
    TASKS,
    csv_rows,
    jsonl,
    number,
    write_csv,
    write_json,
)

# Explicit judgments established from code, source passages, and input semantics.
# Existing importances/ranks are filled from the original table, never hand edited.
INTERPRETATIONS = {
    "c_rate": (True, "测试条件机理合理；不是材料属性", "保留原值并写理由", "高倍率影响极化和可用容量；保留条件预测意义，不能把SHAP当材料性能或掺杂改善；缺失也可能编码报道偏好。"),
    "log_current_density": (True, "测试条件机理合理；不可与C率直接混用", "保留原值并写理由", "电流密度影响传输限制，1C定义随材料变；与c_rate共线且缺失多，不得跨材料直接折算。"),
    "log_cycle_number": (True, "退化/活化条件合理；非独立材料原因", "保留原值并写理由", "循环数定义测量时点并影响容量或保持率；材料间报道终点不同可产生选择偏差，不能解释为材料组成因果。"),
    "voltage_high_V": (True, "截止电压机理部分一致；方向未被证明", "保留原值并写理由", "扩大上限可增加可用氧化还原同时促结构退化；P0141高压案例不是跨体系单调规律，缺失电压与发表选择可混杂。"),
    "voltage_low_V": (True, "截止电压影响容量范围；非材料固有量", "保留原值并写理由", "下限改变积分容量与可逆区间；上下限和半/全电池参考不同，单独SHAP不能解释稳定化。"),
    "temperature_C": (True, "传输/副反应机理合理但现编码被污染", "排除并写理由", "表中900/950摄氏度回查为煅烧温度，混入测试温度（P0463、P0537）；排除当前列的材料学因果解释，原值不改。"),
    "n_dopants": (True, "无可识别的掺杂数因果效应", "排除并写理由", "由MaterialRecord.dopants字符串计数而非位点浓度，可能代理改性报道与标注详略；多个元素非独立干预，重要性不证明多掺杂更好。"),
    "has_composite": (True, "复合可能影响界面；此编码未证实该机理", "排除并写理由", "来自公式后缀而非显微结构，O3@P2也可被解析为复合；仅约少量样本为1，无法把字符串记法等同包覆效应。"),
    "struct_O3": (True, "P2/O3差异有机理基础；非隔离证据", "保留原值并写理由", "O3结构与钠含量/相变相联，但字段为结构字符串子串；P2/O3双相可同时为1，不能将SHAP归因单相优势。"),
    "struct_P2": (True, "P2通道和层滑移差异合理；方向不确定", "保留原值并写理由", "P2与O3在钠位点和相变上不同，字符串标志不能控制组成或电压；双相不是互斥标签（P0440）。"),
    "struct_P3": (True, "堆垛变化合理；证据稀疏", "保留原值并写理由", "可能描述循环中间相而非初始结构，且非零极少；不得把低重要性当P3无效。"),
    "struct_NASICON": (True, "三维迁移骨架合理；家族代理", "保留原值并写理由", "NASICON骨架可能关联传输，但与多阴离子族/元素共线；零或小SHAP不否定传输机理。"),
    "struct_tunnel": (True, "通道结构合理；少样本代理", "保留原值并写理由", "隧道拓扑影响离子迁移，但仅为关键词字段且极稀疏，不能推断排序或因果效应。"),
    "el_Na": (True, "钠化学计量机理合理；当前值含解析伪信号", "排除并写理由", "Na0.95/Na1被当完整式，出现Na摩尔分数1；全表并非近常数，不能据该SHAP量证明钠含量调控。"),
    "el_O": (True, "氧氧化还原合理；当前值含解析伪信号", "排除并写理由", "O3@P2相名被解析为纯O3并给O分数1；全表并非近常数，原子分数也不代表氧空位或氧价态。"),
    "el_Li": (True, "局部文献部分一致；不同体系混杂", "保留原值并写理由", "P0141描述Li诱导氧反应并可能高压迁移；元素分数不区分位点和相，不能将Li/Na混合体系或纯Li误式解释为有益掺杂。"),
    "el_K": (True, "可能影响层间距；稀疏与跨电池体系风险", "排除并写理由", "多数为0，K既可能是掺杂也可能是钾盐/含钾基体；无位点与Na电池限定就不能据SHAP认证K掺杂机理。"),
    "el_Ti": (True, "与Ti—O稳定结构报道部分一致", "保留原值并写理由", "P0141讨论Ti—O刚性，但Ti分数混合母相、浓度、共掺杂；低SHAP或符号不证明促进/抑制。"),
    "el_Mg": (True, "与Mg替位调节结构/红氧报道部分一致", "保留原值并写理由", "P0114含Mg层状母相，Mg可改变氧反应与活性位稀释；分数含1的解析异常，未控制位点不能认定Mg因果增益。"),
    "el_Cu": (True, "与Cu—O及Mn价态调节报道部分一致", "保留原值并写理由", "P0114有Cu稳定化解释，但Cu1@NNFM被解析为Cu分数1（P1752）；当前贡献混合机制与公式误解析，不能直接迁移推荐。"),
    "el_Mn": (True, "Mn氧化还原和Jahn–Teller机制合理", "保留原值并写理由", "原子分数没有价态/配位信息且与Ni/Fe封闭和为1；贡献可代理家族，不能证明增Mn的独立效应。"),
    "el_Ni": (True, "Ni氧化还原机制合理；体系依赖", "保留原值并写理由", "Ni在不同正极族可活性不同，归一分数没有位点/价态且极值异常；不得跨层状与PBA解释单向趋势。"),
    "el_Fe": (True, "Fe氧化还原机制合理；族别混杂", "保留原值并写理由", "Fe关联多阴离子和PBA骨架；价态与晶格不在该列，重要性不区分真实红氧与族别识别。"),
    "el_V": (True, "V多价态机制合理；多阴离子族代理", "保留原值并写理由", "NVP含V红氧中心，但V分数与NASICON/氟磷酸盐、电压窗共变，不能据贡献独立解释倍率改善。"),
    "el_P": (True, "磷酸根骨架机理合理；非掺杂因果", "保留原值并写理由", "P常标识多阴离子骨架，归一含量与O/V强耦合；SHAP不可解释为增加P剂量改善。"),
    "family_polyanion": (True, "家族骨架差异合理；聚合标签", "保留原值并写理由", "由组成解析给族别，与P/V/O共线且组间测试不同；只能保留族群关联不能隔离键合机理。"),
    "family_layered_oxide": (True, "家族差异合理；聚合标签", "保留原值并写理由", "层状标签由元素组成生成，未测定局部结构或相纯度；与元素和测试设计共变，不能当独立干预。"),
}


def main():
    reviewed, statistics, sources = [], {}, {}
    raw = jsonl(ROOT / "outputs/overnight/20261213-130205/selected_run/predictions.jsonl")
    registry = {r["paper_id"]: r for r in jsonl(ROOT / "data/processed/corpus_registry.jsonl")}
    for paper in ["P0141", "P0114", "P0440", "P0463", "P0537", "P1752"]:
        p = Path(registry[paper]["md_path"])
        sources[str(p.relative_to(ROOT))] = hashlib.sha256(p.read_bytes()).hexdigest()
    for task in TASKS:
        folder = ML / task / "grounded"
        importance = csv_rows(folder / "importance.csv")
        attribution = csv_rows(folder / "shap_values.csv")
        table = csv_rows(folder / "modelling_table.csv")
        meta = json.loads((folder / "explanation_metadata.json").read_text())
        positions = [int(r["training_row_position"]) for r in attribution]
        assert positions == meta["sample_positions"] and len(positions) == meta["sample_rows"] == 200
        assert len(table) == meta["population_rows"]
        expected = np.sort(np.random.default_rng(meta["seed"]).choice(len(table), 200, replace=False)).tolist()
        assert positions == expected
        features = meta["features"]
        additivity_error = max(abs(float(r["base_value"]) + sum(float(r[f]) for f in features)
                                   - float(r["model_prediction"])) for r in attribution)
        assert additivity_error < 1e-6
        mean_error = max(abs(sum(abs(float(r[x["feature"]])) for r in attribution) / 200
                             - float(x["importance"])) for x in importance)
        assert mean_error < 1e-8
        wanted = {x["feature"] for x in importance[:15]} | set(INTERPRETATIONS)
        wanted &= {x["feature"] for x in importance}
        details = {}
        for rank, item in enumerate(importance, 1):
            feature = item["feature"]
            if feature not in wanted:
                continue
            suspicious, agreement, judgment, reason = INTERPRETATIONS[feature]
            values = [number(row["feature:" + feature]) for row in table]
            observed = [v for v in values if v is not None]
            counts = Counter(observed)
            distribution = {"observed": len(observed), "missing": len(values) - len(observed),
                            "unique": len(counts), "min": min(observed), "max": max(observed),
                            "mode_fraction": max(counts.values()) / len(observed)}
            detail = dict(distribution)
            detail["sample_nonzero_SHAP"] = sum(float(r[feature]) != 0 for r in attribution)
            detail["mean_abs_SHAP_recomputed"] = sum(abs(float(r[feature])) for r in attribution) / 200
            details[feature] = detail
            reviewed.append({"task": task, "feature": feature, "importance": item["importance"], "rank": rank,
                             "suspicious": str(suspicious).lower(), "known_mechanism_agreement": agreement,
                             "judgment": judgment, "reason": reason + f" 观测{len(observed)}/{len(table)}，众数占比{distribution['mode_fraction']:.4f}。",
                             "review_method": "AI辅助审核", "review_entry": "AI-R3B-001"})
        extremes = []
        for row in table:
            flags = []
            if number(row["feature:temperature_C"]) is not None and float(row["feature:temperature_C"]) > 150:
                flags.append("temperature_gt150_source_may_be_calcination")
            for el in ["Na", "O", "Cu", "Mg", "Li"]:
                if float(row.get("feature:el_" + el, 0)) == 1:
                    flags.append("single_element_formula_" + el)
            if flags:
                original = raw[int(row["source_prediction_row"])]
                extremes.append({"training_row_position": int(row["training_row_position"]),
                                 "paper_id": row["paper_id"], "formula": row["formula"], "flags": flags,
                                 "source_prediction_row": int(row["source_prediction_row"]),
                                 "source_quote": original["evidence_quote"]})
        statistics[task] = {"population_rows": len(table), "sample_rows": 200, "actual_seed": meta["seed"],
                            "requested_seed_in_description": 20261212,
                            "seed_handling": "原文件实际seed=0，按0复现位置；不重采样，不改原元数据",
                            "sample_positions_verified": True, "max_additivity_error": additivity_error,
                            "max_mean_abs_importance_error": mean_error, "feature_statistics": details,
                            "flagged_input_rows": extremes, "reviewed_features": len(details),
                            "scope": "final fitted model training sample, not causal or held-out evidence"}
    fields = ["task", "feature", "importance", "rank", "suspicious", "known_mechanism_agreement", "judgment", "reason", "review_method", "review_entry"]
    write_csv(R3 / "shap_mechanism_review.csv", reviewed, fields)
    write_json(R3 / "shap_mechanism_checks.json", {
        "quality_certified": False, "review_method": "AI辅助审核", "review_entry": "AI-R3B-001",
        "judgment_scope": "仅解释采纳/保留/排除；不是改模型、改数据或改SHAP值",
        "tasks": statistics, "local_source_sha256": sources,
        "code_sources": ["backend/infrastructure/ml/features.py", "backend/infrastructure/ml/dataset.py"],
    })
    lines = ["# SHAP机理解释复核（AI辅助审核 / AI-R3B-001）", "",
             "判断仅限定能否采纳科学解释；所有模型、数据、特征和SHAP原值不动。quality_certified=false。",
             "两份原元数据实际seed=0（不是指令背景中的20261212），各200位置按0独立复现成功；不改seed、不重采样。",
             "mean|SHAP|没有方向，不能单凭重要性称促进或抑制；本复核为训练样本解释，不是留出验证、因果识别或材料认证。", "",
             "本地机理参照：P0141 full.md:56,167（Li/Ti/Cu）；P0114 full.md:15,21,69（Mg母相/Cu稳定化）；P0440 full.md:27,35（P2/O3异质结构）。",
             "这些是个别文献的机理说明，不足以为全语料单特征贡献建立普遍因果。", "",
             "数据伪信号：P0463 full.md:41,268,284,310和P0537 full.md:50,52明确900/950摄氏度为煅烧温度，当前temperature_C混入合成条件。",
             "O3@P2被解析为O摩尔分数1，Na0.95/Na1被当完整式，Cu1@NNFM成为Cu分数1；P1752 full.md:67明确Cu1是掺杂量命名。",
             "因此全语料el_Na/el_O并非近常数：除组成差异，还含公式解析异常；不据此认定Na/O单独机制。", ""]
    for task in TASKS:
        rows = [r for r in reviewed if r["task"] == task]
        s = statistics[task]
        lines += [f"## {task}", "", f"复核{len(rows)}列（含全部top15）。加和最大误差{s['max_additivity_error']:.3g}；mean|SHAP|最大误差{s['max_mean_abs_importance_error']:.3g}。",
                  "", "|rank|feature|原importance|机制判断|结论|理由|", "|---:|---|---:|---|---|---|"]
        for r in rows:
            lines.append(f"|{r['rank']}|{r['feature']}|{r['importance']}|{r['known_mechanism_agreement']}|{r['judgment']}|{r['reason']}|")
        lines.append("")
    (R3 / "shap_mechanism_review.md").write_text("\n".join(lines), encoding="utf-8")
    print("SHAP reviewed_features=" + "/".join(str(statistics[t]["reviewed_features"]) for t in TASKS)
          + "; sample_rows=200/200; actual_seed=0/0; top15_covered=True; original_values_changed=0")
    print("SHAP judgments=" + json.dumps(dict(Counter(r["judgment"] for r in reviewed)), ensure_ascii=False))


if __name__ == "__main__":
    main()
