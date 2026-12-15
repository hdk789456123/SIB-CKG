"""Run the authorized extraction -> graph -> offline analysis jobs without manual gaps.

Human gold adjudication, triple labels, benchmark approval and GPU training are deliberately
left pending. Each finished stage persists its result and updates the project handoff.
This is a finite job, not a scheduler; re-running is explicit and extraction is resumable.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SHANGHAI = ZoneInfo("Asia/Shanghai")
BEGIN = "<!-- research-night-status:start -->"
END = "<!-- research-night-status:end -->"


class StopRequested(RuntimeError):
    """The shared stop file requests no further stages."""


def check_stop() -> None:
    if (PROJECT_ROOT / "outputs/runs/STOP_FULL_EXTRACTION").exists():
        raise StopRequested("STOP_FULL_EXTRACTION exists; no following stage was started")


def cpu_environment(env: dict | None = None) -> dict[str, str]:
    """API extraction and sklearn/data preparation need no local deep-learning runtime."""
    return dict(os.environ if env is None else env, USE_TORCH="0", USE_TF="0", USE_FLAX="0",
                CUDA_VISIBLE_DEVICES="", MPLBACKEND="Agg")


def now() -> str:
    return datetime.now(SHANGHAI).isoformat(timespec="seconds")


def replace_status(path: Path, block: str) -> None:
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    section = f"{BEGIN}\n{block}\n{END}"
    if BEGIN in text and END in text:
        prefix, rest = text.split(BEGIN, 1)
        _, suffix = rest.split(END, 1)
        text = prefix + section + suffix
    else:
        text = text + ("\n" if text.endswith("\n") else "\n\n") + section + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".status.tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def save_state(state: dict, run_dir: Path) -> None:
    state["updated_at"] = now()
    run_dir.mkdir(parents=True, exist_ok=True)
    temporary = run_dir / "status.tmp"
    temporary.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(run_dir / "status.json")
    (PROJECT_ROOT / "outputs/overnight/latest.json").write_text(
        json.dumps({"run_dir": str(run_dir.relative_to(PROJECT_ROOT)), "updated_at": state["updated_at"]}) + "\n",
        encoding="utf-8",
    )
    rows = ["## 夜间任务实时状态", "", f"更新时间：{state['updated_at']}（北京时间）。",
            f"任务状态：`{state['status']}`。",
            f"运行记录：`{run_dir.relative_to(PROJECT_ROOT)}/status.json`。", "",
            "| 阶段 | 状态 | 结果日志 |", "|---|---|---|"]
    for stage in state["stages"]:
        rows.append(f"| {stage['name']} | {stage['status']} | `{stage['log']}` |")
    if "extraction" in state:
        progress = state["extraction"]
        rows += ["", f"当前后处理版本`{progress.get('postprocess_version', 'unknown')}`："
                 f"{progress.get('complete', '?')}/{progress.get('candidates', '?')}篇完整成功，"
                 f"剩余{progress.get('remaining', '?')}篇；隔离失败{len(progress.get('blocked_papers', []))}篇。"]
    if state.get("error"):
        rows += ["", f"阻塞或失败原因：{state['error']}"]
    rows += ["", "人工待办保持开放：金标准51条条件差异、筛选抽检、200条三元组、benchmark题目审核与C类rubric。",
             "三元组抽检仅生成待人工标注表，不自动判定或评分。",
             "未调用QA test或视觉模型，未使用GPU训练LoRA；仅准备CPU蒸馏数据。"
             "旧test抽取结果未覆写，prompt未调整。"]
    block = "\n".join(rows)
    for relative in ("docs/HANDOFF_CODEX.md", "docs/thesis_planning/2026-11-07-system-reinforcement-plan-v2.md",
                     "docs/thesis_planning/2026-12-12-code-and-plan-audit.md", "outputs/thesis/experiment_log.md"):
        replace_status(PROJECT_ROOT / relative, block)


def run_stage(state: dict, run_dir: Path, name: str, command: list[str], *, env: dict | None = None) -> int:
    check_stop()
    log_path = run_dir / f"{len(state['stages']) + 1:02d}_{name}.log"
    stage = {"name": name, "status": "running", "started_at": now(),
             "command": command, "log": str(log_path.relative_to(PROJECT_ROOT))}
    state["stages"].append(stage)
    save_state(state, run_dir)
    with log_path.open("w", encoding="utf-8") as log:
        try:
            result = subprocess.run(command, cwd=PROJECT_ROOT, env=cpu_environment(env), stdout=log,
                                    stderr=subprocess.STDOUT, check=False)
            code = result.returncode
        except OSError as error:
            log.write(f"{type(error).__name__}: {error}\n")
            code = 127
    stage.update(status="completed" if code == 0 else "failed", returncode=code, finished_at=now())
    save_state(state, run_dir)
    check_stop()
    return code


def extraction_status(python: str, *, env: dict | None = None) -> dict:
    check_stop()
    result = subprocess.run([python, "scripts/run_full_extraction.py", "--status-json"],
                            cwd=PROJECT_ROOT, env=cpu_environment(env), capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def validate_progress(progress: dict) -> None:
    if not isinstance(progress, dict):
        raise ValueError("extraction status must be a JSON object")
    for key in ("postprocess_version", "candidates", "complete", "remaining", "blocked_papers", "recorded_cost_cny"):
        if key not in progress:
            raise ValueError(f"extraction status missing {key}")
    if not isinstance(progress["postprocess_version"], str) or not progress["postprocess_version"].strip():
        raise ValueError("extraction status has no postprocess version")
    for key in ("candidates", "complete", "remaining"):
        if type(progress[key]) is not int or progress[key] < 0:
            raise ValueError(f"extraction status {key} must be a nonnegative integer")
    if progress["complete"] + progress["remaining"] != progress["candidates"]:
        raise ValueError("extraction counts disagree: complete + remaining != candidates")
    blocked = progress["blocked_papers"]
    if not isinstance(blocked, list) or any(not isinstance(pid, str) for pid in blocked):
        raise ValueError("blocked_papers must be a list of paper ids")
    if len(set(blocked)) != len(blocked) or len(blocked) > progress["remaining"]:
        raise ValueError("blocked paper count is inconsistent with remaining papers")
    cost = progress["recorded_cost_cny"]
    if type(cost) not in (int, float) or not math.isfinite(cost) or cost < 0:
        raise ValueError("recorded extraction cost must be finite and nonnegative")


def graph_command(
    python: str, version: str, selected_dir: Path, *, complete: bool, postprocess_version: str,
) -> list[str]:
    command = [python, "scripts/build_kg.py", "--version", version,
               "--export-selected-run", str(selected_dir)]
    for manifest in sorted((PROJECT_ROOT / "outputs/runs").glob("*_full_corpus*/manifest.json")):
        try:
            record = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(record, dict) or record.get("postprocess_version") != postprocess_version or not record.get("finished_at"):
            continue
        if not all((manifest.parent / name).is_file() for name in ("materials.jsonl", "predictions.jsonl")):
            continue
        command += ["--run-dir", str(manifest.parent)]
    if complete:
        command.append("--require-complete")
    return command


def validate_selected_run(selected: Path, progress: dict, command: list[str], *, complete: bool) -> None:
    """Do not start four model runs on an absent, legacy or inconsistent export."""
    manifest = json.loads((selected / "manifest.json").read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise ValueError("selected_run manifest must be a JSON object")
    if manifest.get("postprocess_version") != progress["postprocess_version"]:
        raise ValueError("selected_run postprocess version does not match current extraction")
    paper_ids, sources = manifest.get("paper_ids"), manifest.get("paper_sources")
    if not isinstance(paper_ids, list) or not paper_ids or any(not isinstance(pid, str) for pid in paper_ids):
        raise ValueError("selected_run must list successful paper ids")
    if len(set(paper_ids)) != len(paper_ids) or type(manifest.get("papers")) is not int or manifest["papers"] != len(paper_ids):
        raise ValueError("selected_run paper count is absent or inconsistent")
    if not isinstance(sources, dict) or set(sources) != set(paper_ids):
        raise ValueError("selected_run must have exactly one source per paper")
    allowed = {str(Path(command[index + 1]).resolve()) for index, value in enumerate(command) if value == "--run-dir"}
    if any(not isinstance(value, str) or str(Path(value).resolve()) not in allowed for value in sources.values()):
        raise ValueError("selected_run contains an unapproved extraction source")
    if not manifest.get("finished_at") or type(manifest.get("corpus_complete")) is not bool:
        raise ValueError("selected_run completion metadata is missing")
    if complete and (not manifest["corpus_complete"] or len(paper_ids) != progress["candidates"]):
        raise ValueError("selected_run does not certify full current-version corpus coverage")
    for name in ("materials.jsonl", "predictions.jsonl", "predictions_grounded.jsonl"):
        if not (selected / name).is_file():
            raise ValueError(f"selected_run missing {name}")


def blocked(state: dict, run_dir: Path, status: str, error: str) -> int:
    state.update(status=status, error=error, finished_at=now())
    save_state(state, run_dir)
    return 2


def preserve_existing_sample(state: dict, run_dir: Path, version: str) -> bool:
    """An existing human audit sheet must never be overwritten by a rerun."""
    check_stop()
    sample = PROJECT_ROOT / "outputs/kg_quality" / version / "sample.csv"
    if not sample.is_file():
        return False
    log_path = run_dir / f"{len(state['stages']) + 1:02d}_triple_sample.log"
    stage = {
        "name": "triple_sample", "status": "preserved_existing", "started_at": now(),
        "finished_at": now(), "log": str(log_path.relative_to(PROJECT_ROOT)),
        "sample_path": str(sample.relative_to(PROJECT_ROOT)),
    }
    try:
        with sample.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            rows = list(reader)
            stage.update(sample_rows=len(rows), correct_column_present="correct" in (reader.fieldnames or []),
                         judged_rows=sum(str(row.get("correct") or "").strip() in {"0", "1"} for row in rows))
    except (OSError, UnicodeError, csv.Error) as error:
        stage["inspection_error"] = f"{type(error).__name__}: {error}"
    log_path.write_text("Existing sample preserved without resampling, changing labels or scoring.\n"
                        + json.dumps(stage, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    state["stages"].append(stage)
    save_state(state, run_dir)
    check_stop()
    return True


def strict_object(text: str) -> dict:
    """Reject duplicate keys and non-finite provenance metadata."""
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON key: {key}")
            result[key] = value
        return result

    def invalid_constant(value):
        raise ValueError(f"non-finite JSON constant: {value}")

    value = json.loads(text, object_pairs_hook=unique_object, parse_constant=invalid_constant)
    if not isinstance(value, dict):
        raise ValueError("provenance metadata must be a JSON object")
    return value


def preflight_lora_snapshot(path: Path, model: str | None = None, prompt_version: str | None = None) -> dict:
    """Pin the replay source before any output or subprocess is created."""
    path = path if path.is_absolute() else PROJECT_ROOT / path
    path = path.resolve(strict=True)
    data = path.read_bytes()
    rows = [strict_object(line) for line in data.decode("utf-8").splitlines() if line.strip()]
    if not rows:
        raise ValueError("LoRA input snapshot must contain at least one paper")
    paper_ids, teachers = set(), set()
    for row in rows:
        paper_id = row.get("paper_id")
        if not isinstance(paper_id, str) or not paper_id.strip() or paper_id in paper_ids:
            raise ValueError("snapshot paper IDs must be nonempty and unique")
        paper_ids.add(paper_id)
        config = row.get("replay_config")
        if not isinstance(config, dict):
            raise ValueError(f"{paper_id}: snapshot must contain replay_config")
        pair = config.get("model"), config.get("prompt_version")
        if any(not isinstance(value, str) or not value.strip() for value in pair):
            raise ValueError(f"{paper_id}: snapshot model/prompt must be nonempty strings")
        if type(config.get("batch_char_budget")) is not int or config["batch_char_budget"] <= 0:
            raise ValueError(f"{paper_id}: snapshot batch_char_budget must be a positive integer")
        modalities = config.get("modalities")
        if (not isinstance(modalities, list) or not modalities
                or any(not isinstance(value, str) or value not in {"caption", "table", "text"} for value in modalities)
                or len(set(modalities)) != len(modalities)):
            raise ValueError(f"{paper_id}: snapshot modalities must be a nonempty unique supported list")
        teachers.add(pair)
    if len(teachers) != 1:
        raise ValueError("snapshot must use one homogeneous model/prompt pair")
    teacher_model, teacher_prompt = teachers.pop()
    if model is not None and model != teacher_model:
        raise ValueError("--lora-model differs from the input snapshot")
    if prompt_version is not None and prompt_version != teacher_prompt:
        raise ValueError("--lora-prompt-version differs from the input snapshot")
    return {
        "input_snapshot": str(path), "input_snapshot_sha256": hashlib.sha256(data).hexdigest(),
        "model": teacher_model, "prompt_version": teacher_prompt, "papers": len(rows),
        "artifact_status": "candidate_only", "quality_certified": False, "training_authorized": False,
        "source_audit_passed": False, "technical_checks_passed": False,
    }


def reject_symlinks(path: Path) -> None:
    if any(candidate.is_symlink() for candidate in (path, *path.parents)):
        raise ValueError(f"symlink paths are not accepted: {path}")


def new_run_directory(value: Path | None, run_id: str) -> Path:
    root = PROJECT_ROOT / "outputs/overnight"
    requested = value if value is not None else root / run_id
    if ".." in requested.parts:
        raise ValueError("--run-dir must not contain parent traversal")
    path = requested if requested.is_absolute() else PROJECT_ROOT / requested
    path = Path(os.path.abspath(path))
    if path == root or not path.is_relative_to(root):
        raise ValueError("--run-dir must be strictly below outputs/overnight")
    reject_symlinks(path)
    if path.exists():
        raise ValueError(f"run output already exists: {path}")
    return path


def candidate_manifest(data_dir: Path, replay: dict) -> tuple[Path, str]:
    """Validate the handoff and derive its cache from the exported manifest."""
    snapshot = Path(replay["input_snapshot"]).read_bytes()
    if hashlib.sha256(snapshot).hexdigest() != replay["input_snapshot_sha256"]:
        raise ValueError("input snapshot changed since preflight")
    copied = data_dir / "input_snapshot.jsonl"
    manifest_path = data_dir / "file_manifest.json"
    for path in (copied, manifest_path):
        reject_symlinks(path)
    if copied.read_bytes() != snapshot:
        raise ValueError("candidate input_snapshot.jsonl does not exactly match the pinned snapshot")
    manifest_bytes = manifest_path.read_bytes()
    manifest = strict_object(manifest_bytes.decode("utf-8"))
    config = manifest.get("source_config")
    if not isinstance(config, dict) or any(config.get(key) != value for key, value in {
        "model": replay["model"], "prompt_version": replay["prompt_version"],
        "replay_source": "input_snapshot", "input_snapshot_sha256": replay["input_snapshot_sha256"],
    }.items()):
        raise ValueError("candidate source_config does not match the pinned replay")
    source = manifest.get("source_inputs", {}).get("input_snapshot", {})
    if (not isinstance(source, dict) or source.get("path") != replay["input_snapshot"]
            or source.get("sha256") != replay["input_snapshot_sha256"]):
        raise ValueError("candidate manifest does not bind the original input snapshot")
    files = manifest.get("files")
    if not isinstance(files, dict) or not files:
        raise ValueError("candidate file_manifest must declare its byte files")
    if {path.name for path in data_dir.iterdir()} != {*files, "file_manifest.json"}:
        raise ValueError("candidate directory contains undeclared or missing files")
    for name, entry in files.items():
        if not isinstance(name, str) or Path(name).name != name or name in {".", "..", "file_manifest.json"}:
            raise ValueError("candidate manifest contains an unsafe filename")
        path = data_dir / name
        reject_symlinks(path)
        if (not isinstance(entry, dict) or not path.is_file()
                or hashlib.sha256(path.read_bytes()).hexdigest() != entry.get("sha256")):
            raise ValueError(f"candidate file hash mismatch: {name}")
    copied_entry = files.get("input_snapshot.jsonl", {})
    if not isinstance(copied_entry, dict) or copied_entry.get("sha256") != replay["input_snapshot_sha256"]:
        raise ValueError("candidate manifest does not bind the copied input snapshot")
    cache_value = config.get("cache_path")
    if not isinstance(cache_value, str) or not cache_value.strip():
        raise ValueError("candidate source_config must identify its response cache")
    cache = Path(cache_value)
    cache = cache if cache.is_absolute() else PROJECT_ROOT / cache
    return cache.resolve(), hashlib.sha256(manifest_bytes).hexdigest()


def verify_lora_source_audit(data_dir: Path, audit_dir: Path, replay: dict, manifest_sha256: str) -> dict:
    _, current_manifest_sha = candidate_manifest(data_dir, replay)
    if current_manifest_sha != manifest_sha256:
        raise ValueError("candidate file_manifest.json changed during or after source audit")
    audit_path = audit_dir / "audit.json"
    reject_symlinks(audit_path)
    audit_bytes = audit_path.read_bytes()
    report = strict_object(audit_bytes.decode("utf-8"))
    expected = {
        "policy_version": "r7_source_candidate_v2", "artifact_status": "candidate_only",
        "material_condition_claim_support": "not_assessed", "data_dir": str(data_dir.resolve()),
    }
    if any(report.get(key) != value for key, value in expected.items()):
        raise ValueError("source audit policy, status or data directory does not match this candidate")
    if (type(report.get("checks")) is not int or report["checks"] <= 0
            or report.get("issues") != []
            or type(report.get("errors_n")) is not int or report["errors_n"] != 0
            or type(report.get("api_calls")) is not int or report["api_calls"] != 0
            or report.get("technical_pass") is not True
            or report.get("technical_checks_passed", True) is not True
            or any(report.get(key) is not False for key in ("quality_certified", "training_authorized", "gpu_training"))):
        raise ValueError("source audit failed or overstates candidate quality/authorization")
    return {
        "audit_path": str(audit_path), "audit_sha256": hashlib.sha256(audit_bytes).hexdigest(),
        "file_manifest_path": str(data_dir / "file_manifest.json"),
        "file_manifest_sha256": current_manifest_sha, "source_audit_passed": True,
        "technical_checks_passed": True,
    }


def validate_snapshot_selected_sources(selected: Path, replay: dict) -> None:
    """ML and cached replay must name each paper's identical original manifest."""
    snapshot = Path(replay["input_snapshot"]).read_bytes()
    if hashlib.sha256(snapshot).hexdigest() != replay["input_snapshot_sha256"]:
        raise ValueError("input snapshot changed since preflight")
    rows = {row["paper_id"]: row for row in
            (strict_object(line) for line in snapshot.decode("utf-8").splitlines() if line.strip())}
    selected_manifest = strict_object((selected / "manifest.json").read_text(encoding="utf-8"))
    if not set(rows) == set(selected_manifest["paper_sources"]) == set(selected_manifest["paper_ids"]):
        raise ValueError("snapshot and selected graph must contain exactly the same paper IDs")
    for key in ("model", "prompt_version"):
        if key in selected_manifest and selected_manifest[key] != replay[key]:
            raise ValueError(f"selected graph {key} differs from the input snapshot")
    for paper_id, source_dir in selected_manifest["paper_sources"].items():
        row = rows.get(paper_id, {})
        source = row.get("source_manifest")
        if not isinstance(source, str) or not source.strip():
            raise ValueError(f"{paper_id}: snapshot has no original source_manifest")
        source_path = Path(source)
        source_path = source_path if source_path.is_absolute() else PROJECT_ROOT / source_path
        expected = Path(source_dir) / "manifest.json"
        if source_path.resolve(strict=True) != expected.resolve(strict=True):
            raise ValueError(f"{paper_id}: snapshot original manifest differs from selected graph source")
        if hashlib.sha256(source_path.read_bytes()).hexdigest() != row.get("source_manifest_sha256"):
            raise ValueError(f"{paper_id}: snapshot original manifest hash differs")


def verify_selected_replay(selected: Path, replay: dict) -> None:
    selected_manifest = selected / "manifest.json"
    reject_symlinks(selected_manifest)
    if hashlib.sha256(selected_manifest.read_bytes()).hexdigest() != replay["selected_manifest_sha256"]:
        raise ValueError("selected graph manifest changed after alignment")
    validate_snapshot_selected_sources(selected, replay)


def export_lora_candidate(snapshot: Path, data_dir: Path, audit_dir: Path, *,
                          model: str | None = None, prompt_version: str | None = None) -> int:
    """Standalone Make entry point sharing the same exact-source export/audit gate."""
    try:
        replay = preflight_lora_snapshot(snapshot, model, prompt_version)
        data_dir = data_dir if data_dir.is_absolute() else PROJECT_ROOT / data_dir
        audit_dir = audit_dir if audit_dir.is_absolute() else PROJECT_ROOT / audit_dir
        for path in (data_dir, audit_dir):
            reject_symlinks(path)
            if path.exists() and (not path.is_dir() or any(path.iterdir())):
                raise ValueError(f"output must be a new or empty directory: {path}")
        data_dir, audit_dir = data_dir.resolve(), audit_dir.resolve()
        if data_dir.is_relative_to(audit_dir) or audit_dir.is_relative_to(data_dir):
            raise ValueError("candidate and audit output directories must not overlap")
        command = [sys.executable, "scripts/prepare_lora_data.py", "--input-snapshot", replay["input_snapshot"],
                   "--model", replay["model"], "--prompt-version", replay["prompt_version"],
                   "--out-dir", str(data_dir)]
        result = subprocess.run(command, cwd=PROJECT_ROOT, env=cpu_environment(), check=False)
        if result.returncode != 0:
            return result.returncode
        cache, manifest_sha = candidate_manifest(data_dir, replay)
        command = [sys.executable, "scripts/audit_lora_data.py", "--data-dir", str(data_dir),
                   "--cache", str(cache), "--out-dir", str(audit_dir)]
        result = subprocess.run(command, cwd=PROJECT_ROOT, env=cpu_environment(), check=False)
        if result.returncode != 0:
            return result.returncode
        verify_lora_source_audit(data_dir, audit_dir, replay, manifest_sha)
        return 0
    except (OSError, ValueError, TypeError, AttributeError) as error:
        print(f"LoRA replay rejected: {type(error).__name__}: {error}", file=sys.stderr)
        return 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--concurrency", type=int, choices=range(1, 7), default=4)
    parser.add_argument("--per-round", type=int, default=40)
    parser.add_argument("--max-cost-cny", type=float, default=600)
    parser.add_argument("--skip-extraction", action="store_true", help="explicit local-only preview of currently complete data")
    parser.add_argument("--unique-version", action="store_true",
                        help="write a timestamped graph version instead of replacing the formal v2.0 snapshot")
    parser.add_argument("--lora-input-snapshot", type=Path, required=True,
                        help="explicit frozen JSONL with per-paper exact replay configuration")
    parser.add_argument("--lora-model", default=None, help="optional teacher override; must equal the snapshot")
    parser.add_argument("--lora-prompt-version", default=None, help="optional prompt override; must equal the snapshot")
    parser.add_argument("--run-dir", type=Path, default=None, help="new directory strictly below outputs/overnight")
    args = parser.parse_args(argv)
    if args.per_round <= 0 or not math.isfinite(args.max_cost_cny) or args.max_cost_cny <= 0:
        parser.error("--per-round and --max-cost-cny must be positive")
    run_id = datetime.now(SHANGHAI).strftime("%Y%m%d-%H%M%S-%f")
    try:
        replay = preflight_lora_snapshot(args.lora_input_snapshot, args.lora_model, args.lora_prompt_version)
        run_dir = new_run_directory(args.run_dir, run_id)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    state = {"run_id": run_id, "started_at": now(), "status": "running", "stages": [], "r7": replay}
    python = sys.executable
    child_env = cpu_environment(dict(os.environ, PYTHON=python, CONCURRENCY=str(args.concurrency),
                     PER_ROUND=str(args.per_round), MAX_COST_CNY=str(args.max_cost_cny),
                     LOG=str(run_dir / "extraction.log")))
    run_dir.mkdir(parents=True, exist_ok=False)
    try:
        save_state(state, run_dir)
        check_stop()
        extraction_partial = False
        if not args.skip_extraction:
            code = run_stage(state, run_dir, "extraction", ["bash", "scripts/supervise_extraction.sh"], env=child_env)
            if code == 5:
                raise StopRequested("extraction supervisor reported a graceful stop")
            if code in {3, 4}:
                extraction_partial = True
                state["stages"][-1]["status"] = "partial"
                state["preview_reason"] = f"extraction exit {code}: budget limit or isolated paper failures; only offline preview jobs follow"
                save_state(state, run_dir)
            elif code != 0:
                return blocked(state, run_dir, "blocked_extraction", f"extraction supervisor exited {code}; review its log before resuming")
        try:
            progress = extraction_status(python, env=child_env)
            validate_progress(progress)
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            return blocked(state, run_dir, "blocked_extraction_status", f"{type(error).__name__}: {error}")
        state["extraction"] = progress
        complete = progress["remaining"] == 0 and not extraction_partial
        if progress["complete"] == 0:
            return blocked(state, run_dir, "blocked_no_complete_papers", "no complete current-version papers are available")
        if complete:
            version = f"v2.0-reproduce-{run_id}" if args.unique_version else "v2.0"
        else:
            version = f"v2.0-preview-{run_id}"
        state["graph_version"] = version
        selected = run_dir / "selected_run"
        command = graph_command(python, version, selected, complete=complete,
                                postprocess_version=progress["postprocess_version"])
        if "--run-dir" not in command:
            return blocked(state, run_dir, "blocked_graph_sources", "no finished current-version extraction sources with output files")
        if run_stage(state, run_dir, "graph", command, env=child_env) != 0:
            return blocked(state, run_dir, "blocked_graph", "graph build failed; dependent jobs were not started")
        try:
            validate_selected_run(selected, progress, command, complete=complete)
            validate_snapshot_selected_sources(selected, replay)
        except (OSError, ValueError, TypeError) as error:
            state["stages"][-1]["status"] = "invalid_output"
            return blocked(state, run_dir, "blocked_selected_run", f"{type(error).__name__}: {error}")
        replay.update(selected_manifest_path=str(selected / "manifest.json"),
                      selected_manifest_sha256=hashlib.sha256((selected / "manifest.json").read_bytes()).hexdigest())
        if not preserve_existing_sample(state, run_dir, version):
            run_stage(state, run_dir, "triple_sample", [python, "scripts/kg_quality_sample.py", "--version", version, "--n", "200"], env=child_env)
        run_stage(state, run_dir, "graph_analysis", [python, "scripts/analyze_kg.py", "--version", version], env=child_env)
        data_dir, audit_dir = run_dir / "lora_data", run_dir / "lora_source_audit"
        replay["data_dir"] = str(data_dir)
        command = [python, "scripts/prepare_lora_data.py", "--input-snapshot", replay["input_snapshot"],
                   "--model", replay["model"], "--prompt-version", replay["prompt_version"],
                   "--out-dir", str(data_dir)]
        if run_stage(state, run_dir, "lora_data", command, env=child_env) != 0:
            return blocked(state, run_dir, "blocked_lora_data", "candidate generation failed; model jobs were not started")
        try:
            cache, manifest_sha = candidate_manifest(data_dir, replay)
        except (OSError, ValueError, TypeError, AttributeError) as error:
            return blocked(state, run_dir, "blocked_lora_source_audit", f"{type(error).__name__}: {error}")
        command = [python, "scripts/audit_lora_data.py", "--data-dir", str(data_dir),
                   "--cache", str(cache), "--out-dir", str(audit_dir)]
        if run_stage(state, run_dir, "lora_source_audit", command, env=child_env) != 0:
            return blocked(state, run_dir, "blocked_lora_source_audit", "candidate source audit failed; model jobs were not started")
        try:
            replay.update(verify_lora_source_audit(data_dir, audit_dir, replay, manifest_sha))
        except (OSError, ValueError, TypeError, AttributeError) as error:
            state["stages"][-1]["status"] = "invalid_output"
            return blocked(state, run_dir, "blocked_lora_source_audit", f"{type(error).__name__}: {error}")
        save_state(state, run_dir)
        for prop in ("specific_capacity", "capacity_retention"):
            for mode in ("grounded", "include_ungrounded"):
                try:
                    verify_selected_replay(selected, replay)
                except (OSError, ValueError, TypeError) as error:
                    replay.update(source_audit_passed=False, technical_checks_passed=False)
                    return blocked(state, run_dir, "blocked_selected_evidence_changed", f"{type(error).__name__}: {error}")
                command = [python, "scripts/train_property_models.py", "--run-dir", str(selected),
                           "--property", prop, "--out-dir", str(run_dir / "ml" / prop / mode)]
                if mode == "include_ungrounded":
                    command.append("--include-ungrounded")
                run_stage(state, run_dir, f"ml_{prop}_{mode}", command, env=child_env)
                try:
                    verify_selected_replay(selected, replay)
                except (OSError, ValueError, TypeError) as error:
                    replay.update(source_audit_passed=False, technical_checks_passed=False)
                    return blocked(state, run_dir, "blocked_selected_evidence_changed", f"{type(error).__name__}: {error}")
        try:
            verify_selected_replay(selected, replay)
            verified = verify_lora_source_audit(data_dir, audit_dir, replay, manifest_sha)
            if verified != {key: replay[key] for key in verified}:
                raise ValueError("source audit evidence changed after verification")
        except (OSError, ValueError, TypeError, AttributeError) as error:
            replay.update(source_audit_passed=False, technical_checks_passed=False)
            return blocked(state, run_dir, "blocked_lora_evidence_changed", f"{type(error).__name__}: {error}")
        failed = [stage["name"] for stage in state["stages"] if stage["status"] == "failed"]
        state["failed_stages"] = failed
        state["status"] = "failed_offline_jobs" if failed else "completed_offline_jobs" if complete else "preview_with_open_items"
        state["finished_at"] = now()
        save_state(state, run_dir)
        return 0 if complete and not failed else 2
    except StopRequested as error:
        state.update(status="stopped", error=str(error), finished_at=now())
        save_state(state, run_dir)
        return 5
    except Exception as error:
        state.update(status="failed", error=f"{type(error).__name__}: {error}", finished_at=now())
        save_state(state, run_dir)
        raise


if __name__ == "__main__":
    raise SystemExit(main())
