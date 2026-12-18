"""Write only authorized AI-R6-003 documentation and append-only ledger entries."""
import csv
import difflib
import hashlib
import io
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "outputs/eval/r6-20261218"

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def write_json(name, value):
    path = OUT / name
    with path.open("x") as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")

def main():
    guard = json.loads((OUT / "step3_guard.json").read_text())
    status = json.loads((OUT / "clean_env_status_step3.json").read_text())
    assert status["clean_environment_acceptance"] == "pass"
    assert not (OUT / "document_updates_step3.json").exists()
    test_log = (OUT / "clean_env_test_step3.log").read_text()
    stats = re.findall(r"^3143 passed, 6 skipped[^\n]*", test_log, re.M)
    assert len(stats) == 1
    statistics = stats[0]
    versions = (OUT / "clean_env_versions_step3.txt").read_text()
    lxml = re.search(r"^lxml=(.+)$", versions, re.M).group(1)
    changes = {}
    for name in [
        "docs/HANDOFF_CODEX.md",
        "docs/thesis_planning/2026-11-07-system-reinforcement-plan-v2.md",
    ]:
        before = guard["before_text"][name]
        assert (ROOT / name).read_text() == before
        lines = before.splitlines(keepends=True)
        lines[1] = "日期：2026-12-18\n"
        lines[2] = "当前批次：6（第三步）（AI-R6-003 声明lxml依赖与干净环境复测；仅本地提交，不push/CI/tag）\n"
        lines[3] = "剩余待决项数：21（OQ-R6-003按实测结案；完成即停）\n"
        (ROOT / name).write_text("".join(lines))
        changes[name] = {"kind": "top_status_only", "after_sha256": sha(ROOT / name)}

    oq = "docs/thesis_planning/OPEN_QUESTIONS.md"
    addition = f"""
处理结果追加（2026-12-18，AI-R6-003）：采纳。用户授权将lxml>=6.1,<7写入pyproject.toml正式dependencies并同步requirements.txt；干净环境sib-rag-clean-20261218按原pip命令复装rc=0，实际lxml={lxml}（满足约束，未钉死旧环境6.1.3），make lint rc=0，全量软件pytest rc=0，原始统计“{statistics}”。原GraphML CR往返测试通过；生产代码、测试与证据原文未改，未改旧环境。OQ-R6-003按声明依赖方案结案，待决22→21；原失败与诊断证据保留。复现沿用AI-R6-002副本rc=0/非preview/9阶段证据，本步未重跑reproduce、R2/R5 test或任何模型。API=0、GPU=0、模型费用0。依据：outputs/eval/r6-20261218/clean_env_install_step3.log、clean_env_versions_step3.txt、clean_env_lint_step3.log、clean_env_test_step3.log；本地提交身份与完整性核验见local_commit_status_step3.json和verification_step3.json，未push/远端CI/tag。
"""
    assert (ROOT / oq).read_text() == guard["before_text"][oq]
    (ROOT / oq).write_text(guard["before_text"][oq] + addition)
    changes[oq] = {"kind": "append", "text": addition}

    register = "docs/thesis_planning/2026-12-15-ai-assisted-review-register.md"
    addition = f"""

## AI-R6-003 — 声明GraphML保真依赖、干净环境复测与本地提交（2026-12-18）

结论：采纳。review_method=AI辅助审核，review_entry=AI-R6-003；不是人工标注。仅pyproject.toml正式dependencies在networkx旁增加lxml>=6.1,<7，requirements.txt同步一行；没有修改生产代码、测试、数据、评分、图谱、题面或.env。此前第一/二步82个R6文件冻结不覆盖。
方法与实测：沿用sib-rag-clean-20261218，执行原命令 pip install -e '.[dev,research]'，install rc=0；实际lxml={lxml}，属于授权范围，不宣称与旧环境6.1.3版本完全相同。make lint rc=0；全量软件pytest rc=0，原始统计“{statistics}”，原GraphML标量CR测试通过；未改sib-rag-py311。准确命令见clean_env_status_step3.json。
复现：只引用AI-R6-002的reproduce_isolated_status.json（rc=0、非preview、9/9阶段）；本步未重跑make reproduce、R2/R5 test或任何评测组。R7仍candidate-only，quality_certified=false、training_authorized=false，无GPU/LoRA训练。模型API=0、GPU=0、模型费用0；历史未知供应商账单仍unknown。
登记与限制：OQ-R6-003末尾追加结案结果，待决22→21；HANDOFF/计划仅顶部状态三行更新，README/DATA_CARD/PROMPT_CARD本步不改。numbers.csv不动，numbers_detail.csv仅追加可追溯数字，指针与前后SHA见ledger_provenance_step3.json。只有install/lint/pytest三门全过才提交本步与此前未提交的变更；凭据扫描、提交哈希/统计/本地缓存待推送列表见local_commit_status_step3.json。远端CI=not_run、tag=not_created；未push，完成即停。
产物：outputs/eval/r6-20261218/*step3*；只读复核命令 /opt/anaconda3/envs/sib-rag-clean-20261218/bin/python outputs/eval/r6-20261218/verify_r6_step3.py。证据完整性不等于全部科学质量门认证。
"""
    assert (ROOT / register).read_text() == guard["before_text"][register]
    (ROOT / register).write_text(guard["before_text"][register] + addition)
    changes[register] = {"kind": "append", "text": addition}
    write_json("document_updates_step3.json", changes)

    diff = ""
    for name in ["pyproject.toml", "requirements.txt"]:
        diff += "".join(difflib.unified_diff(
            guard["before_text"][name].splitlines(keepends=True),
            (ROOT / name).read_text().splitlines(keepends=True),
            fromfile="a/" + name, tofile="b/" + name,
        ))
    (OUT / "dependency_diff_step3.patch").write_text(diff)
    print(diff, end="")

    previous = json.loads((OUT / "quality_gates_step2.json").read_text())
    quality = {"review_entry": "AI-R6-003", "date": "2026-12-18",
               "clean_environment_acceptance": "pass", "reproduce_acceptance": "pass",
               "quality_certified": False, "API_calls": 0, "GPU": 0, "cost_CNY": 0,
               "lxml_version": lxml, "gates": {}}
    for name, source in [("clean_environment_installation", "install"), ("local_lint", "lint"), ("local_pytest", "test")]:
        quality["gates"][name] = {"status": "pass", **status["checks"][source]}
    quality["gates"]["local_pytest"]["statistics"] = statistics
    for name in ["local_reproduce", "remote_CI", "v1.0-thesis_tag", "R7_data_preparation"]:
        quality["gates"][name] = previous["gates"][name]
    quality["gates"]["local_reproduce"]["evidence_policy"] = "carried forward unchanged from AI-R6-002; not rerun this step"
    quality["gates"]["local_commit"] = {"status": "not_run", "reason": "clean gate passed; commit after protected-input and credential checks"}
    write_json("quality_gates_step3.json", quality)

    ledger = ROOT / "outputs/thesis/numbers_detail.csv"
    before = ledger.read_bytes()
    assert sha(ledger) == guard["ledger_before_sha256"]
    reader = csv.DictReader(io.StringIO(before.decode("utf-8-sig")))
    fields = reader.fieldnames
    old_rows = list(reader)
    rows, provenance = [], []
    metrics = [
        ("r6_step3_install_rc", 0, "code", "/checks/install/returncode"),
        ("r6_step3_lint_rc", 0, "code", "/checks/lint/returncode"),
        ("r6_step3_pytest_rc", 0, "code", "/checks/test/returncode"),
        ("r6_step3_install_seconds", status["checks"]["install"]["elapsed_seconds"], "seconds", "/checks/install/elapsed_seconds"),
        ("r6_step3_model_api_calls", 0, "calls", "/API_calls"),
        ("r6_step3_GPU", 0, "count", "/GPU"),
        ("r6_step3_model_cost_CNY", 0, "CNY", "/cost_CNY"),
    ]
    source = "outputs/eval/r6-20261218/clean_env_status_step3.json"
    for metric, value, unit, pointer in metrics:
        row = dict.fromkeys(fields, "")
        row.update(metric=metric, value=value, unit=unit,
                   source_command="outputs/eval/r6-20261218/run_clean_checks_step3.py",
                   source_file=source, date="2026-12-18",
                   used_in="R6 clean environment acceptance; AI-R6-003",
                   status="observed-local-only;remote_CI=not_run;quality_certified=false")
        rows.append(row)
        provenance.append({"metric": metric, "value": value, "source_file": source,
                           "source_sha256": sha(ROOT / source), "source_pointer": pointer})
    buffer = io.StringIO(newline="")
    csv.DictWriter(buffer, fieldnames=fields, lineterminator="\n").writerows(rows)
    with ledger.open("ab") as stream:
        stream.write(buffer.getvalue().encode())
    write_json("ledger_provenance_step3.json", {
        "review_entry": "AI-R6-003", "before_sha256": guard["ledger_before_sha256"],
        "before_bytes": len(before), "before_rows": len(old_rows), "added_rows": len(rows),
        "after_sha256": sha(ledger), "rows": provenance,
    })
    print(f"STEP3_DOCUMENTS_UPDATED=4; remaining_open_questions=21; ledger_added_rows={len(rows)}; numbers_main_changed=0")

if __name__ == "__main__":
    main()
