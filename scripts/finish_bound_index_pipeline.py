"""Wait for one observed encoding process, then materialize and verify its output.

This finite dependency worker never restarts, kills or replaces the encoder.
Only full materialization plus functional smoke append factual completion notes.
No human/GPU gates are changed; a timeout leaves the encoder running.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import shlex
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.infrastructure.ingestion.retrieval_corpus import file_sha
from backend.infrastructure.retrieval.bound_hybrid_index import write_json


def matching_process(pid: int, encoding_dir: Path) -> bool | None:
    result = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True)
    if result.returncode == 1 and not result.stdout.strip():
        return False
    if result.returncode != 0:
        return None  # observation failure is not evidence that the encoder stopped
    tokens = shlex.split(result.stdout.strip())
    try:
        target = Path(tokens[tokens.index("--out-dir") + 1]).resolve()
    except (ValueError, IndexError):
        return False
    return any(t.endswith("/build_bound_hybrid_index.py") for t in tokens) and target == encoding_dir.resolve()


def encoding_succeeded(encoding_dir: Path) -> bool:
    try:
        progress = json.loads((encoding_dir / "progress.json").read_text())
        manifest = json.loads((encoding_dir / "encoding_manifest.json").read_text())
        contract = json.loads((encoding_dir / "contract.json").read_text())
        return (progress.get("status") == "encoded_pending_materialization" and progress.get("encoding_complete") is True
            and progress.get("encoded_chunks") == contract["total_chunks"]
            and manifest.get("encoding_complete") is True and manifest.get("total_chunks") == contract["total_chunks"])
    except (FileNotFoundError, ValueError, KeyError):
        return False


def append_completion(docs: list[Path], index_dir: Path, smoke_file: Path) -> None:
    manifest = json.loads((index_dir / "manifest.json").read_text())
    smoke = json.loads(smoke_file.read_text())
    if (manifest.get("status") != "complete" or smoke.get("status") != "completed"
        or manifest["rows"] != smoke.get("total_indexed_chunks")
        or smoke.get("index_manifest_sha256") != file_sha(index_dir / "manifest.json")
        or smoke.get("network_attempts") != [] or smoke.get("qa_evaluated") is not False
        or smoke.get("quality_certified") is not False or manifest.get("quality_certified") is not False
        or smoke.get("model_api_calls") != 0 or smoke.get("training") is not False
        or smoke.get("device") != "cpu" or smoke.get("relevance_evaluated") is not False
        or len(smoke.get("queries", [])) != 4):
        raise ValueError("completion evidence is missing or inconsistent")
    for path in docs:
        if not path.is_file() or not path.resolve().is_relative_to(ROOT / "docs"):
            raise ValueError("completion notes require existing project documentation")
    marker = f"<!-- bound-index-complete:{file_sha(index_dir / 'manifest.json')} -->"
    timestamp = datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(timespec="seconds")
    tick = chr(96)
    note = (f"\n\n{marker}\n## {timestamp} 统一双路索引任务自动终态\n\n"
        f"独立索引已写入{manifest['rows']}个绑定来源片段；Chroma稠密向量与紧凑稀疏数组、原文目录"
        f"已按全部编码分片回放。固定{len(smoke['queries'])}条真实查询完成本地检索/引用功能冒烟。"
        "这不是相关性评测、正式S4或QA准确率；人工审核/GPU训练仍未授权，生产默认配置未切换。\n\n"
        f"索引：{tick}{index_dir.relative_to(ROOT)}{tick}；功能证据：{tick}{smoke_file.relative_to(ROOT)}{tick}；"
        f"索引manifest SHA256：{tick}{file_sha(index_dir / 'manifest.json')}{tick}。0模型API，CPU嵌入推理，无训练。\n")
    for path in docs:
        if marker not in path.read_text():
            with path.open("a", encoding="utf-8") as handle:
                handle.write(note)
                handle.flush()
                os.fsync(handle.fileno())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--encoder-pid", type=int, required=True)
    parser.add_argument("--encoding-dir", type=Path, required=True)
    parser.add_argument("--index-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--progress-doc", type=Path, required=True)
    parser.add_argument("--timeout-seconds", type=int, default=86400)
    args = parser.parse_args(argv)
    if args.encoder_pid <= 0 or args.timeout_seconds <= 0:
        parser.error("positive encoder PID and timeout required")
    args.encoding_dir, args.index_dir, args.out_dir = (p.resolve() for p in (args.encoding_dir, args.index_dir, args.out_dir))
    if not args.index_dir.is_relative_to(ROOT / "outputs") or args.index_dir.exists():
        parser.error("a new project outputs index directory is required")
    args.out_dir.mkdir(parents=True, exist_ok=False)
    with (args.out_dir / "worker.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        status = {"status": "waiting_for_observed_encoder", "encoder_pid": args.encoder_pid,
            "encoding_dir": str(args.encoding_dir), "index_dir": str(args.index_dir),
            "started_unix": time.time(), "quality_certified": False, "model_api_calls": 0}
        def save(phase, **extra):
            status.update(status=phase, updated_unix=time.time(), **extra)
            write_json(args.out_dir / "pipeline.json", status)
            print(json.dumps(status), flush=True)
        save("waiting_for_observed_encoder")
        try:
            deadline = time.monotonic() + args.timeout_seconds
            while True:
                observed = matching_process(args.encoder_pid, args.encoding_dir)
                if observed is False:
                    break
                if time.monotonic() > deadline:
                    save("wait_timeout_encoder_left_running")
                    return 2
                if observed is None:
                    save("observation_uncertain_encoder_not_restarted")
                time.sleep(30)
            if not encoding_succeeded(args.encoding_dir):
                save("encoding_not_complete")
                return 2
            save("materializing")
            for phase, command in (
                ("materialization", [sys.executable, str(ROOT / "scripts/materialize_bound_hybrid_index.py"),
                    "--encoding-dir", str(args.encoding_dir), "--out-dir", str(args.index_dir)]),
                ("functional_smoke", [sys.executable, str(ROOT / "scripts/smoke_bound_hybrid_index.py"),
                    "--index-dir", str(args.index_dir), "--out-dir", str(args.out_dir / "smoke")]),
            ):
                save(phase)
                with (args.out_dir / f"{phase}.log").open("w") as log:
                    process = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT)
                if process.returncode != 0:
                    save("failed", failed_phase=phase, exit_code=process.returncode)
                    return process.returncode
            append_completion([ROOT / "docs/thesis_planning/2026-11-07-system-reinforcement-plan-v2.md", args.progress_doc.resolve()],
                args.index_dir, args.out_dir / "smoke/smoke.json")
            save("completed", index_manifest_sha256=file_sha(args.index_dir / "manifest.json"),
                smoke_sha256=file_sha(args.out_dir / "smoke/smoke.json"), plan_and_progress_updated=True, qa_evaluated=False)
            return 0
        except BaseException as error:
            save("failed", error_type=type(error).__name__)
            raise


if __name__ == "__main__":
    raise SystemExit(main())
