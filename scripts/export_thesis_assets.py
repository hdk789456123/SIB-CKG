"""Copy existing research results into a traceable, non-final thesis asset snapshot.

No model calls, extraction, scoring, or source-result edits are performed. Only the
explicit result-file whitelist below is exported; .env, caches, predictions, PDFs,
training data and model binaries are never collected.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TABLE_NAMES = {
    "ablation.csv", "per_property.csv", "per_family.csv", "error_categories.csv",
    "error_samples.csv", "errors.csv", "prefill_vs_draft.csv",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def safe_source(path: Path, root: Path) -> bool:
    """Reject symlinks and every path outside the allowed result directories."""
    try:
        relative = path.relative_to(root)
        if ".." in relative.parts:
            return False
        if any(parent.is_symlink() for parent in (path, *path.parents)):
            return False
        relative = path.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    if relative.parts[0] not in {"outputs", "data"}:
        return False
    if relative.parts[0] == "data" and relative.parts[1:2] != ("kg",):
        return False
    current = root
    for part in relative.parts:
        current /= part
        if current.is_symlink():
            return False
    return path.is_file()


def _read_json(path: Path) -> dict:
    try:
        result = json.loads(path.read_text(encoding="utf-8"))
        return result if isinstance(result, dict) else {}
    except (OSError, UnicodeError, json.JSONDecodeError):
        return {}


def _latest(paths) -> Path | None:
    candidates = list(paths)
    return max(candidates, key=lambda p: (p.stat().st_mtime_ns, str(p))) if candidates else None


def collect_sources(root: Path) -> list[tuple[Path, str, str]]:
    """Return (source, asset type, interpretation) from existing result files only."""
    sources: dict[Path, tuple[str, str]] = {}

    def add(path: Path, kind: str, interpretation: str) -> None:
        if safe_source(path, root):
            sources[path] = (kind, interpretation)

    add(root / "outputs/thesis/numbers.csv", "numbers_ledger",
        "Original mixed-status ledger; retain each row's status. Historical and unresolved rows are not final claims.")
    for path in sorted((root / "outputs/eval").rglob("*")):
        if (path.name in TABLE_NAMES and path.suffix == ".csv") or path.name == "metrics.json":
            relative = path.relative_to(root).parts
            old_test = "r2" in relative or "test" in relative
            add(path, "eval_table" if path.suffix == ".csv" else "eval_metrics",
                "Historical test extraction before signed-gold corrections; not rescored or a current-gold final result."
                if old_test else "Existing evaluation snapshot; gold/benchmark provenance and row statuses must be checked before final claims.")
    for path in sorted((root / "outputs/qa").rglob("*.json")):
        if path.name.endswith("_summary.json") or path.name == "comparison.json":
            add(path, "qa_summary", "Existing QA evaluation; benchmark approval and split provenance are not certified by this export.")

    stats = _latest(path for path in (root / "data/kg").glob("*/kg_stats.json") if safe_source(path, root))
    if stats:
        record = _read_json(stats)
        selection = record.get("source_selection") or {}
        coverage = "full current extraction coverage" if selection.get("corpus_complete") else "partial or unverified extraction coverage"
        add(stats, "kg_statistics", f"{coverage}; graph quality is pending human triple audit and is not final.")
        summary_path = root / "outputs/figures/kg" / stats.parent.name / "analysis_summary.json"
        add(summary_path, "kg_analysis_summary", "Associational analysis of the selected graph snapshot; actual figure count may be below eight.")
        tables = [summary_path.parent / "doping_retention_strata.csv",
                  *sorted(summary_path.parent.glob("fig[0-9]*_dispersion_points.csv"))]
        for table in tables:
            add(table, "kg_analysis_table", "Underlying selected-snapshot points/condition strata; retain the graph's partial-coverage and quality limitations.")
        for item in _read_json(summary_path).get("figures", []):
            path = Path(item)
            path = path if path.is_absolute() else root / path
            if path.suffix.lower() == ".png" and path.parent == summary_path.parent:
                add(path, "kg_figure", "Descriptive graph analysis; no causal claim or human quality certification.")

    model_roots = [root / "outputs/ml"]
    latest = _read_json(root / "outputs/overnight/latest.json")
    latest_dir = root / str(latest.get("run_dir", ""))
    try:
        if ".." in latest_dir.parts:
            raise ValueError("parent traversal in latest run")
        if any(path.is_symlink() for path in (latest_dir, *latest_dir.parents)):
            raise ValueError("symlink in latest run")
        latest_root = (root / "outputs/overnight").resolve()
        latest_dir = latest_dir.resolve()
        if latest_dir == latest_root:
            raise ValueError("latest run must be strictly below outputs/overnight")
        latest_dir.relative_to(latest_root)
    except ValueError:
        pass
    else:
        model_roots.append(latest_dir / "ml")
        add(latest_dir / "lora_source_audit/audit.json", "r7_source_audit",
            "Deterministic candidate source/split integrity only; material/condition semantics not assessed, quality not certified, training unauthorized.")
        for name in ("data_summary.json", "split_manifest.json", "file_manifest.json"):
            add(latest_dir / "lora_data" / name, "r7_candidate_manifest",
                "Unapproved R7 candidate metadata and hashes; excludes training examples. Retain candidate-only status and all open quality/training gates.")
        add(latest_dir / "audit_final/audit.json", "night_output_audit",
            "Structural/source/recorded-metric audit only; human quality gates and actual acceptance flags remain explicit.")
    cards: dict[tuple[str, str], Path] = {}
    for directory in model_roots:
        for path in sorted(directory.rglob("model_card.json")):
            if not safe_source(path, root):
                continue
            card = _read_json(path)
            task = card.get("task") or {}
            key = (str(task.get("property", path.parent.name)), str(card.get("data_filter", "unspecified")))
            cards[key] = _latest([cards[key], path]) if key in cards else path
    for path in cards.values():
        card = _read_json(path)
        training_sources = card.get("sources") or []
        coverage = "full recorded extraction coverage" if training_sources and all(s.get("corpus_complete") is True for s in training_sources) else "partial or unverified extraction coverage"
        add(path, "property_model_card", f"{coverage}; paper-grouped CV on the recorded dataset. SHAP explains fitted-model associations, not causal mechanisms.")
        for name in ("cv_results.json", "importance.csv", "explanation_metadata.json"):
            add(path.parent / name, "property_model_summary", "Interpret with model_card.json; source data may still be a partial graph snapshot.")
        for name in ("interval_validation.json", "interval_paper_metrics.csv"):
            add(path.parent / name, "property_interval_validation",
                "Empirical paper-held-out coverage and width of uncalibrated quantile bounds; nominal 80% is not a coverage guarantee.")
        explanation = _read_json(path).get("explanation") or {}
        for item in explanation.get("figures", []):
            figure = Path(item)
            figure = figure if figure.is_absolute() else root / figure
            if figure.suffix.lower() == ".png" and figure.parent == path.parent / "figures":
                add(figure, "property_model_figure", f"Recorded explanation method: {explanation.get('method', 'unknown')}; not evidence of causality.")
    return [(path, kind, interpretation) for path, (kind, interpretation) in sorted(sources.items())]


def export_assets(root: Path, out_dir: Path) -> dict:
    sources = collect_sources(root)
    if out_dir.exists():
        raise FileExistsError(f"refusing to overwrite an existing asset snapshot: {out_dir}")
    if not sources:
        raise ValueError("no existing whitelisted result assets were found")
    out_dir.mkdir(parents=True)
    entries = []
    for path, kind, interpretation in sources:
        relative = path.relative_to(root)
        destination = out_dir / "files" / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        original_hash = sha256(path)
        shutil.copyfile(path, destination)
        copied_hash = sha256(destination)
        if copied_hash != original_hash:
            raise RuntimeError(f"source changed during asset copy: {relative}")
        entries.append({"source": str(relative), "exported_path": str(destination.relative_to(out_dir)),
                        "kind": kind, "bytes": destination.stat().st_size, "sha256": copied_hash,
                        "interpretation": interpretation, "final": False})
    gold_path = root / "data/gold/measurements.csv"
    ledger_statuses: dict[str, int] = {}
    ledger = root / "outputs/thesis/numbers.csv"
    if ledger.exists():
        with ledger.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                status = row.get("status") or "unspecified"
                ledger_statuses[status] = ledger_statuses.get(status, 0) + 1
    manifest = {
        "created_at": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
        "exporter": "scripts/export_thesis_assets.py", "exporter_sha256": sha256(Path(__file__)),
        "status": "research_snapshot_not_final", "final": False,
        "scope": "Copy of existing whitelist results only; no API calls, scoring, reruns, or source mutations.",
        "gold_measurements_sha256_at_export": sha256(gold_path) if gold_path.is_file() and not gold_path.is_symlink() else None,
        "gold_freeze_certified": False, "triple_quality_certified": False,
        "historical_test_policy": "R2/test assets predate signed-gold corrections. Preserve as historical; do not describe them as current-gold final scores.",
        "human_gates": ["gold condition adjudication", "screening spot-check", "human triple audit", "QA benchmark approval"],
        "numbers_ledger_status_counts": ledger_statuses,
        "available_components": {
            "numbers_ledger": any(row["kind"] == "numbers_ledger" for row in entries),
            "evaluation_results": any(row["kind"] in {"eval_table", "eval_metrics", "qa_summary"} for row in entries),
            "knowledge_graph": any(row["kind"] == "kg_statistics" for row in entries),
            "graph_analysis": any(row["kind"] == "kg_analysis_summary" for row in entries),
            "property_models": any(row["kind"] == "property_model_card" for row in entries),
            "r7_source_audit": any(row["kind"] == "r7_source_audit" for row in entries),
        },
        "asset_count": len(entries), "assets": entries,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "README.md").write_text(
        "# 论文结果快照\n\n所有文件保持来源原样，来源和SHA256见manifest.json。本快照不认证最终实验完成。\n\n"
        "R2/test为人工签字修订金标准之前的历史结果，未重新评分；numbers.csv保留原行status。\n"
        "图谱覆盖可能不完整，三元组尚需人工抽检；SHAP仅解释已拟合模型关联。\n"
        "不包含.env、API缓存、预测明细、训练数据、模型二进制或原始论文。\n", encoding="utf-8"
    )
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path)
    args = parser.parse_args(argv)
    stamp = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d-%H%M%S-%f")
    out_dir = args.out_dir or PROJECT_ROOT / "outputs/thesis/assets" / stamp
    manifest = export_assets(PROJECT_ROOT, out_dir)
    print(f"exported {manifest['asset_count']} existing assets -> {out_dir}; status=research_snapshot_not_final")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
