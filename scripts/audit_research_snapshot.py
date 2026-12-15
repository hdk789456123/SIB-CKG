"""Audit an existing night run after its jobs and asset finalizer finish.

Read-only with respect to research inputs: no extraction, model API, training, gold
changes, or automated human judgements. Write an explicit completion/quality report
and append its factual summary to project notes once. --wait supports the already
authorized finite background run, not recurring scheduling.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.eval.ledger import append_numbers  # noqa: E402
from backend.infrastructure.ingestion.llm_extraction.runner import POSTPROCESS_VERSION  # noqa: E402
from backend.infrastructure.ingestion.llm_extraction.schemas import CONDITION_FIELDS  # noqa: E402


def read_json(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected object: {path}")
    return value


def read_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ready(state: dict) -> bool:
    if state.get("status") in {"running", "finalizing_assets", "stopped"}:
        return False
    return bool(state.get("finished_at") and state.get("assets", {}).get("finalized_at")) and not any(
        stage.get("status") == "running" for stage in state.get("stages", [])
    )



def audit_r7_source(run_dir: Path, root: Path, state: dict) -> dict:
    """Recheck live candidate bytes/cache; saved success alone never satisfies R7."""
    from scripts.audit_lora_data import POLICY, audit_sft, read_objects, strict_object

    result = {"source_audit_passed": False, "artifact_status": "candidate_only",
              "quality_certified": False, "training_authorized": False, "checks": {}, "issues": []}
    checks = result["checks"]

    def check(name: str, condition: bool) -> None:
        checks[name] = bool(condition)

    def local(value: str) -> Path:
        path = Path(value)
        return path if path.is_absolute() else root / path

    def artifact(path: Path) -> None:
        path.relative_to(run_dir)
        if any(parent.is_symlink() for parent in (path, *path.parents)) or not path.is_file():
            raise ValueError(f"missing or linked R7 artifact: {path}")

    try:
        gate = state.get("r7", {})
        check("state_candidate_only", gate.get("artifact_status") == "candidate_only"
              and gate.get("quality_certified") is False and gate.get("training_authorized") is False)
        check("state_source_pass", gate.get("source_audit_passed") is True
              and gate.get("technical_checks_passed") is True)
        for name in ("lora_data", "lora_source_audit"):
            stages = [stage for stage in state.get("stages", []) if stage.get("name") == name]
            check(name + "_stage", len(stages) == 1 and stages[0].get("status") == "completed"
                  and type(stages[0].get("returncode")) is int and stages[0]["returncode"] == 0)
        data = run_dir / "lora_data"
        manifest_path, audit_path = data / "file_manifest.json", run_dir / "lora_source_audit/audit.json"
        for path in (manifest_path, audit_path, *data.iterdir()):
            artifact(path)
        for label, path in (("file_manifest", manifest_path), ("audit", audit_path)):
            check(label + "_binding", local(gate[label + "_path"]).resolve() == path.resolve()
                  and gate[label + "_sha256"] == sha256(path))
        snapshot = local(gate["input_snapshot"])
        snapshot_digest = sha256(snapshot)
        check("snapshot_binding", snapshot_digest == gate["input_snapshot_sha256"]
              == sha256(data / "input_snapshot.jsonl"))
        manifest = strict_object(manifest_path.read_text(encoding="utf-8"))
        config = manifest["source_config"]
        check("config_binding", config["model"] == gate["model"]
              and config["prompt_version"] == gate["prompt_version"]
              and config["input_snapshot_sha256"] == snapshot_digest)
        check("source_snapshot_path", local(manifest["source_inputs"]["input_snapshot"]["path"]).resolve()
              == snapshot.resolve())
        # The graph and SFT must select the same original extraction manifests.
        selected_path = run_dir / "selected_run/manifest.json"
        selected_raw = selected_path.read_bytes()
        selected = strict_object(selected_raw.decode("utf-8"))
        selected_sha = hashlib.sha256(selected_raw).hexdigest()
        if "selected_manifest_sha256" in gate or "selected_manifest_path" in gate:
            check("selected_manifest_state_binding", gate.get("selected_manifest_sha256") == selected_sha
                  and local(gate["selected_manifest_path"]).resolve() == selected_path.resolve())
        rows = read_objects(data / "input_snapshot.jsonl")
        origins = {row["paper_id"]: local(row["source_manifest"]).resolve() for row in rows}
        sources = selected["paper_sources"]
        check("selected_source_alignment", bool(sources) and set(sources) == set(selected["paper_ids"])
              and set(sources) == set(origins) and all(
                  origins[pid] == (local(source) / "manifest.json").resolve() for pid, source in sources.items()))
        check("selected_teacher_alignment", selected.get("model", config["model"]) == config["model"]
              and selected.get("prompt_version", config["prompt_version"]) == config["prompt_version"])
        stored = strict_object(audit_path.read_text(encoding="utf-8"))
        check("saved_report_status", stored.get("policy_version") == POLICY
              and stored.get("technical_pass") is True
              and stored.get("technical_checks_passed", True) is True
              and type(stored.get("errors_n")) is int and stored["errors_n"] == 0
              and type(stored.get("checks")) is int and stored["checks"] > 0
              and stored.get("artifact_status") == "candidate_only"
              and stored.get("quality_certified") is False and stored.get("training_authorized") is False
              and stored.get("material_condition_claim_support") == "not_assessed"
              and type(stored.get("api_calls")) is int and stored["api_calls"] == 0
              and stored.get("gpu_training") is False
              and local(stored["data_dir"]).resolve() == data.resolve())
        cache = local(config["cache_path"])
        live = audit_sft(data, cache, root / "data/processed/corpus_registry.jsonl", root / "data/gold/papers.csv")
        check("live_source_audit", live.get("technical_pass") is True and live.get("errors_n") == 0)
        check("saved_report_matches_live", all(stored.get(key) == live.get(key)
              for key in ("policy_version", "counts", "checks", "errors_n", "issues", "technical_pass")))
        # Reject mutation during the independent replay as well as before it.
        check("bindings_still_current", sha256(snapshot) == snapshot_digest
              and sha256(manifest_path) == gate["file_manifest_sha256"]
              and sha256(audit_path) == gate["audit_sha256"]
              and sha256(selected_path) == selected_sha)
        result.update(input_snapshot_sha256=snapshot_digest, audit_sha256=sha256(audit_path),
                      file_manifest_sha256=sha256(manifest_path), selected_manifest_sha256=selected_sha, live_audit=live)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError) as error:
        check("source_inputs_readable", False)
        result["issues"].append(f"{type(error).__name__}: {str(error)[:250]}")
    result["source_audit_passed"] = bool(checks) and all(checks.values())
    return result

def audit_snapshot(run_dir: Path, root: Path = PROJECT_ROOT) -> dict:
    state = read_json(run_dir / "status.json")
    selected = run_dir / "selected_run"
    report: dict = {
        "checked_at": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(timespec="seconds"),
        "run_dir": str(run_dir), "run_status": state.get("status"),
        "stages": [{key: stage.get(key) for key in ("name", "status", "returncode")}
                   for stage in state.get("stages", [])],
        "schema_version": "research_snapshot_audit_v2",
        "checks": {}, "input_sha256": {}, "quality_certified": False,
        "human_gates": ["gold condition adjudication", "screening spot-check", "figure labels",
                        "200 triple judgements", "benchmark approval and mechanism rubrics"],
    }
    checks = report["checks"]
    report["r7"] = audit_r7_source(run_dir, root, state)
    checks["r7_source_audit_passed"] = report["r7"]["source_audit_passed"]

    def check(name: str, condition: bool) -> None:
        checks[name] = bool(condition)

    check("pipeline_jobs_succeeded", not state.get("failed_stages") and all(
        stage.get("status") in {"completed", "preserved_existing"} for stage in state.get("stages", [])
    ))
    required = [selected / name for name in ("manifest.json", "materials.jsonl", "predictions.jsonl", "predictions_grounded.jsonl")]
    check("selected_outputs_present", all(path.is_file() for path in required))
    if not checks["selected_outputs_present"]:
        report["technical_checks_passed"] = False
        return report
    manifest = read_json(selected / "manifest.json")
    registry = {row["paper_id"]: row for row in read_rows(root / "data/processed/corpus_registry.jsonl")}
    eligible = {pid for pid, row in registry.items() if not row.get("duplicate_of")
                and row.get("parse_status") == "done" and row.get("screen_label") == "cathode_research"}
    paper_ids = manifest.get("paper_ids", [])
    check("current_postprocessing", manifest.get("postprocess_version") == POSTPROCESS_VERSION)
    check("unique_eligible_papers", len(paper_ids) == len(set(paper_ids)) and set(paper_ids) <= eligible)
    check("one_source_per_paper", set(manifest.get("paper_sources", {})) == set(paper_ids))
    check("complete_corpus", bool(manifest.get("corpus_complete")) and set(paper_ids) == eligible)
    raw, grounded = read_rows(required[2]), read_rows(required[3])
    check("record_paper_membership", all(row.get("paper_id") in set(paper_ids) for row in raw))
    check("selected_record_counts", len(raw) == manifest.get("measurements_kept")
          and len(grounded) == manifest.get("measurements_grounded"))
    check("grounded_records_valid", all(row.get("grounding_status") == "pass" and not row.get("plausibility")
          and isinstance(row.get("value"), (int, float)) and math.isfinite(row["value"]) for row in grounded))
    report["extraction"] = {
        "eligible_papers": len(eligible), "selected_papers": len(paper_ids),
        "missing_paper_ids": sorted(eligible - set(paper_ids)), "raw_records": len(raw),
        "grounded_records": len(grounded),
        "with_any_condition": sum(any(row.get(field) is not None for field in CONDITION_FIELDS) for row in grounded),
        "by_property": dict(Counter(row.get("property") for row in grounded)),
        "condition_counts": {field: sum(row.get(field) is not None for row in grounded) for field in CONDITION_FIELDS},
    }
    for path in required:
        report["input_sha256"][str(path)] = sha256(path)

    graph_dir = root / "data/kg" / str(state.get("graph_version", ""))
    graph_paths = [graph_dir / name for name in ("nodes.jsonl", "edges.jsonl", "kg_stats.json")]
    check("graph_files_present", all(path.is_file() for path in graph_paths))
    if checks["graph_files_present"]:
        nodes = {row["id"]: row for row in read_rows(graph_paths[0])}
        edges = read_rows(graph_paths[1])
        outgoing: dict = defaultdict(list)
        incoming: dict = defaultdict(list)
        for edge in edges:
            outgoing[edge["source"]].append(edge)
            incoming[edge["target"]].append(edge)
        check("graph_edge_endpoints", all(edge["source"] in nodes and edge["target"] in nodes for edge in edges))
        bad_chains = []
        for node_id, node in nodes.items():
            if node.get("_label") != "Measurement":
                continue
            materials = [e["source"] for e in incoming[node_id] if e["relation"] == "HAS_MEASUREMENT"
                         and nodes.get(e["source"], {}).get("_label") == "Material"]
            supports = [edge for edge in outgoing[node_id] if edge["relation"] == "SUPPORTED_BY"]
            valid_support = False
            for edge in supports:
                evidence = nodes.get(edge["target"], {})
                publications = [nodes.get(e["target"], {}) for e in outgoing[edge["target"]] if e["relation"] == "FROM"]
                quote = edge.get("quote") or evidence.get("quote")
                if (evidence.get("_label") == "Evidence" and quote and any(
                    p.get("_label") == "Publication" and p.get("_key") == node.get("paper_id") for p in publications
                )):
                    valid_support = True
            if not materials or not valid_support:
                bad_chains.append(node_id)
        check("measurement_source_chains", not bad_chains)
        materials = [node for node in nodes.values() if node.get("_label") == "Material"]
        aligned = sum(bool(node.get("canonical")) for node in materials)
        graph_stats = read_json(graph_paths[2])
        report["graph"] = {"directory": str(graph_dir), "nodes": len(nodes), "edges": len(edges),
                           "by_label": dict(Counter(node.get("_label") for node in nodes.values())),
                           "materials_with_composition": aligned, "materials": len(materials),
                           "composition_ratio": aligned / len(materials) if materials else 0,
                           "bad_source_chain_ids": bad_chains[:100]}
        check("graph_counts_match", graph_stats.get("statistics", {}).get("nodes") == len(nodes)
              and graph_stats.get("statistics", {}).get("edges") == len(edges))
        for path in graph_paths:
            report["input_sha256"][str(path)] = sha256(path)

    sample = root / "outputs/kg_quality" / str(state.get("graph_version", "")) / "sample.csv"
    if sample.is_file():
        with sample.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
        report["human_triple_sample"] = {"rows": len(rows), "judged": sum(row.get("correct") in {"0", "1"} for row in rows)}
    report["models"] = {}
    model_cards = sorted((run_dir / "ml").rglob("model_card.json"))
    expected_models = [stage for stage in state.get("stages", []) if str(stage.get("name", "")).startswith("ml_")]
    check("model_outputs_present", len(model_cards) == len(expected_models))
    for card_path in model_cards:
        card = read_json(card_path)
        relative = str(card_path.parent.relative_to(run_dir))
        validation = card.get("validation", {})
        folds = validation.get("folds", [])
        check(relative + ":paper_disjoint", bool(folds) and all(
            not set(fold["train_papers"]) & set(fold["test_papers"]) for fold in folds
        ))
        check(relative + ":source_hashes", bool(card.get("sources")) and all(
            bool(source.get("sha256")) and all(
                (Path(source["run_dir"]) / name).is_file()
                and sha256(Path(source["run_dir"]) / name) == digest
                for name, digest in source.get("sha256", {}).items()
            ) for source in card.get("sources", [])
        ))
        intervals = validation.get("intervals", {}).get("summary", {})
        report["models"][relative] = {"rows": card.get("rows"), "papers": card.get("papers"),
                                     "unit": card.get("task", {}).get("unit"),
                                     "scores": validation.get("scores"), "intervals": intervals,
                                     "shap_figure_count": card.get("explanation", {}).get("figure_count")}
    report["technical_checks_passed"] = bool(checks) and all(checks.values())
    report["acceptance"] = {
        "r2_full_corpus": checks.get("complete_corpus", False),
        "r2_at_least_10000_conditioned_records": report["extraction"]["with_any_condition"] >= 10000,
        "r3_85_percent_composition": report.get("graph", {}).get("composition_ratio", 0) >= 0.85,
        "r3_human_precision": "pending human judgements",
        "r5_formal_benchmark": "pending approved benchmark",
        "r7_source_audit_passed": checks["r7_source_audit_passed"],
        "r7_candidate_quality_certified": False,
        "r7_gpu_training": "not run",
    }
    return report


def write_report(report: dict, out_dir: Path, root: Path, *, update_docs: bool) -> None:
    out_dir.mkdir(parents=True, exist_ok=False)
    (out_dir / "audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    extraction, graph = report.get("extraction", {}), report.get("graph", {})
    text = (f"# 夜间产物验收记录\n\n核查时间：{report['checked_at']}。\n"
            f"任务状态：`{report['run_status']}`；技术检查全部通过：{report['technical_checks_passed']}。\n\n"
            f"当前版本已选{extraction.get('selected_papers', 0)}/{extraction.get('eligible_papers', 0)}篇；"
            f"grounded记录{extraction.get('grounded_records', 0)}条，带任一条件{extraction.get('with_any_condition', 0)}条。\n"
            f"图谱{graph.get('nodes', 0)}节点/{graph.get('edges', 0)}关系；"
            f"组成覆盖率{graph.get('composition_ratio', 0):.2%}。\n\n"
            f"R7来源审计通过：{report.get('r7', {}).get('source_audit_passed', False)}；候选未认证、训练未授权。\n\n"
            "本报告核查文件、来源链、训练分组与已记录指标，不替代金标裁决、三元组人工正确率、"
            "benchmark人工审核或正式系统实验。完整指标、未通过项与SHA见audit.json。\n")
    (out_dir / "README.md").write_text(text, encoding="utf-8")
    if update_docs:
        numbers = [
            {"metric": f"night_{out_dir.parent.name}_{name}", "value": value, "unit": "count"}
            for name, value in extraction.items()
            if name in {"selected_papers", "eligible_papers", "raw_records", "grounded_records", "with_any_condition"}
        ]
        for task, model in report.get("models", {}).items():
            task_key = task.replace("/", "_")
            for name in ("coverage", "paper_balanced_coverage", "mean_width", "median_width"):
                if model.get("intervals", {}).get(name) is not None:
                    numbers.append({"metric": f"night_{out_dir.parent.name}_{task_key}_{name}",
                                    "value": model["intervals"][name],
                                    "unit": "ratio" if "coverage" in name else ";".join(model.get("unit") or ["unspecified"])})
        append_numbers(root / "outputs/thesis/numbers.csv", numbers,
                       source_command=f"audit_research_snapshot.py --run-dir {out_dir.parent}",
                       source_file=str(out_dir / "audit.json"), used_in="夜间产物核查；未经人工质量认证",
                       status="full-corpus-unvalidated" if report["checks"].get("complete_corpus") else "partial-preview-not-final")
        summary = f"\n\n{report['checked_at']}夜间自动验收：\n\n" + text.split("\n\n", 2)[-1]
        summary += f"\n详细报告：{out_dir.relative_to(root)}/audit.json。\n"
        for name in ("docs/HANDOFF_CODEX.md", "docs/thesis_planning/2026-11-07-system-reinforcement-plan-v2.md",
                     "docs/thesis_planning/2026-12-13-night-continuation.md", "outputs/thesis/experiment_log.md"):
            with (root / name).open("a", encoding="utf-8") as handle:
                handle.write(summary)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--wait-seconds", type=float, default=0)
    parser.add_argument("--poll-seconds", type=float, default=30)
    parser.add_argument("--update-docs", action="store_true")
    parser.add_argument("--out-dir", type=Path, help="new audit directory under outputs; preserves historical audit_final")
    args = parser.parse_args(argv)
    if not math.isfinite(args.wait_seconds) or args.wait_seconds < 0 or not 0 < args.poll_seconds <= 60:
        parser.error("wait must be finite/nonnegative and poll interval within (0,60]")
    run_dir = args.run_dir.resolve()
    run_dir.relative_to((PROJECT_ROOT / "outputs/overnight").resolve())
    deadline = time.monotonic() + args.wait_seconds
    print(f"Waiting for original run and finalizer: {run_dir}", flush=True)
    while True:
        state = read_json(run_dir / "status.json")
        if state.get("status") == "stopped" or (PROJECT_ROOT / "outputs/runs/STOP_FULL_EXTRACTION").exists():
            print("Stopped; no following audit or jobs started.")
            return 5
        if ready(state):
            break
        if time.monotonic() >= deadline:
            print("Existing pipeline/finalizer has not completed; audit not run.")
            return 3
        time.sleep(min(args.poll_seconds, max(0, deadline - time.monotonic())))
    out = (args.out_dir.absolute() if args.out_dir else run_dir / "audit_final")
    try:
        if any(path.is_symlink() for path in (out, *out.parents)):
            raise ValueError("audit output must not use symlinks")
        out = out.resolve()
        out.relative_to((PROJECT_ROOT / "outputs").resolve())
        if out in {run_dir, PROJECT_ROOT / "outputs"}:
            raise ValueError("audit output must be an independent directory without symlinks")
        for source_dir in (run_dir / "selected_run", run_dir / "ml", run_dir / "lora_data", run_dir / "lora_source_audit"):
            if out.is_relative_to(source_dir) or source_dir.is_relative_to(out):
                raise ValueError("audit output overlaps source artifacts")
    except ValueError as error:
        parser.error(str(error))
    if (out / "audit.json").is_file():
        print(f"Existing audit preserved: {out}")
        previous = read_json(out / "audit.json")
        if previous.get("schema_version") != "research_snapshot_audit_v2":
            return 2
        current = audit_snapshot(run_dir, PROJECT_ROOT)
        stable_previous = {key: value for key, value in previous.items() if key != "checked_at"}
        stable_current = {key: value for key, value in current.items() if key != "checked_at"}
        return 0 if current["technical_checks_passed"] and stable_previous == stable_current else 2
    report = audit_snapshot(run_dir, PROJECT_ROOT)
    write_report(report, out, PROJECT_ROOT, update_docs=args.update_docs)
    if args.update_docs:
        # The first finalizer snapshot predates this audit's new ledger entries.
        # Preserve it and capture the audited ledger in a separate result snapshot.
        from scripts.export_thesis_assets import export_assets

        export_assets(PROJECT_ROOT, out / "assets")
    print(f"Audit written: {out}; technical_checks_passed={report['technical_checks_passed']}", flush=True)
    return 0 if report["technical_checks_passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
