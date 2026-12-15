"""Finish one existing night job by exporting its terminal result assets once.

Polls only the supplied job's status until the already-running pipeline finishes. It never
starts extraction or model jobs and honors the shared stop file. Export success preserves
the pipeline's original terminal status, including failures and preview limitations.
"""

from __future__ import annotations

import argparse
import fcntl
import json
import math
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts import run_research_night as night  # noqa: E402

MANAGED_DOCS = (
    "docs/HANDOFF_CODEX.md",
    "docs/thesis_planning/2026-11-07-system-reinforcement-plan-v2.md",
    "docs/thesis_planning/2026-12-12-code-and-plan-audit.md",
    "outputs/thesis/experiment_log.md",
)


def _read_state(run_dir: Path) -> dict:
    state = json.loads((run_dir / "status.json").read_text(encoding="utf-8"))
    if not isinstance(state, dict) or not isinstance(state.get("stages"), list):
        raise ValueError("night status must contain an object and a stage list")
    return state


def _save_state(state: dict, run_dir: Path) -> None:
    night.save_state(state, run_dir)
    assets = state.get("assets", {})
    details = ["", "论文资产收尾：", f"- 状态：`{assets.get('status', 'pending')}`；"
               f"原任务状态：`{assets.get('previous_status', 'unknown')}`。",
               f"- 产物目录：`{assets.get('out_dir', '')}`；manifest：`{assets.get('manifest', '')}`。",
               f"- 导出实际退出码：`returncode={assets.get('returncode', 'pending')}`；"
               "资产为现有研究结果快照，不代表人工验收或论文结果最终冻结。"]
    if assets.get("error"):
        details.append(f"- 资产收尾问题：{assets['error']}")
    for relative in MANAGED_DOCS:
        path = night.PROJECT_ROOT / relative
        text = path.read_text(encoding="utf-8")
        block = text.split(night.BEGIN, 1)[1].split(night.END, 1)[0].strip()
        night.replace_status(path, block + "\n" + "\n".join(details))


def _ready(state: dict) -> bool:
    status = str(state.get("status", ""))
    terminal = status in {"completed_offline_jobs", "preview_with_open_items", "failed_offline_jobs", "failed"}
    terminal = terminal or status.startswith("blocked_") or status == "failed_assets"
    if status == "finalizing_assets" and state.get("assets", {}).get("previous_status"):
        terminal = any(stage.get("name") == "thesis_assets" and stage.get("status") in {"completed", "failed", "invalid_output"}
                       for stage in state["stages"])
    return terminal and bool(state.get("finished_at")) and not any(
        stage.get("status") == "running" for stage in state["stages"]
    )


def _finish(state: dict, run_dir: Path, *, stopped: bool = False) -> str:
    assets = state["assets"]
    stage = next((item for item in reversed(state["stages"]) if item.get("name") == "thesis_assets"), None)
    if stage is not None:
        assets.update(returncode=stage.get("returncode"), log=stage.get("log"), finished_at=stage.get("finished_at"))
        stage.update(out_dir=assets["out_dir"], manifest=assets["manifest"])
    success = stage is not None and stage.get("returncode") == 0 and stage.get("status") == "completed"
    if success:
        try:
            manifest = json.loads((run_dir / "assets/manifest.json").read_text(encoding="utf-8"))
            if not isinstance(manifest, dict) or type(manifest.get("asset_count")) is not int:
                raise ValueError("asset export manifest has no asset_count")
            assets["asset_count"] = manifest["asset_count"]
        except (OSError, ValueError) as error:
            success = False
            assets["error"] = f"{type(error).__name__}: {error}"
            stage["status"] = "invalid_output"
    assets["status"] = "completed" if success else "failed"
    assets["finalized_at"] = night.now()
    if stopped:
        state["status"] = "stopped"
    elif success:
        state["status"] = assets["previous_status"]
    else:
        state["status"] = "failed_assets"
        message = assets.get("error") or f"thesis asset exporter exited {assets.get('returncode')}"
        state["error"] = "; ".join(filter(None, (state.get("error"), message)))
        state["failed_stages"] = list(dict.fromkeys([*state.get("failed_stages", []), "thesis_assets"]))
    _save_state(state, run_dir)
    return "stopped" if stopped else "finalized"


def check_once(run_dir: Path, *, python: str | None = None) -> str:
    """Read one job; export at most once if terminal. Pending polls perform no writes."""
    run_dir = run_dir.resolve()
    run_dir.relative_to((night.PROJECT_ROOT / "outputs/overnight").resolve())
    state = _read_state(run_dir)
    if state.get("status") == "stopped" or (night.PROJECT_ROOT / "outputs/runs/STOP_FULL_EXTRACTION").exists():
        return "stopped"
    if state.get("assets", {}).get("finalized_at"):
        return "already_finalized"
    if not _ready(state):
        return "waiting"
    # Only terminal jobs create a lock. The live pipeline is never locked or modified
    # while a read-only poll waits; concurrent finalizers cannot export twice.
    with (run_dir / ".assets_finalizer.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return "busy"
        state = _read_state(run_dir)
        if state.get("status") == "stopped" or (night.PROJECT_ROOT / "outputs/runs/STOP_FULL_EXTRACTION").exists():
            return "stopped"
        if state.get("assets", {}).get("finalized_at"):
            return "already_finalized"
        if not _ready(state):
            return "waiting"
        out_dir = run_dir / "assets"
        existing = next((item for item in reversed(state["stages"]) if item.get("name") == "thesis_assets"), None)
        state.setdefault("assets", {
            "previous_status": state["status"], "out_dir": str(out_dir.relative_to(night.PROJECT_ROOT)),
            "manifest": str((out_dir / "manifest.json").relative_to(night.PROJECT_ROOT)),
        })
        if existing is not None:
            return _finish(state, run_dir)  # recover recorded completion; never re-export
        state["status"] = "finalizing_assets"
        state["assets"].update(status="running", started_at=night.now())
        _save_state(state, run_dir)
        command = [python or sys.executable, "scripts/export_thesis_assets.py", "--out-dir", str(out_dir)]
        try:
            night.run_stage(state, run_dir, "thesis_assets", command)
        except night.StopRequested as error:
            state["error"] = "; ".join(filter(None, (state.get("error"), str(error))))
            return _finish(state, run_dir, stopped=True)
        return _finish(state, run_dir)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--poll-seconds", type=float, default=30)
    parser.add_argument("--once", action="store_true", help="perform one check without waiting")
    args = parser.parse_args(argv)
    if not math.isfinite(args.poll_seconds) or not 0 < args.poll_seconds <= 60:
        parser.error("--poll-seconds must be positive and at most 60")
    run_dir = args.run_dir if args.run_dir.is_absolute() else night.PROJECT_ROOT / args.run_dir
    while True:
        try:
            result = check_once(run_dir)
        except FileNotFoundError:
            if not run_dir.is_dir():
                parser.error(f"night run directory does not exist: {run_dir}")
            result = "waiting"
        print(f"{night.now()} assets finalizer: {result}", flush=True)
        if result != "waiting" or args.once:
            if result == "stopped":
                return 5
            if result == "busy":
                return 2
            if result in {"finalized", "already_finalized"}:
                return 0 if _read_state(run_dir).get("assets", {}).get("status") == "completed" else 2
            return 0
        time.sleep(args.poll_seconds)


if __name__ == "__main__":
    raise SystemExit(main())
