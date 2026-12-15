"""Drive the R2 full-corpus extraction in resumable rounds.

The frozen RAG corpus contains 2253 papers; extraction selects 1934 research papers.
Running all of them as one process means a single crash can cost the whole night, so this script
walks the corpus in rounds of ``--per-round`` papers, runs each round as its own
``extract_llm.py`` process, and isolates persistently failing papers after bounded retries.

Every round reuses the same content-addressed cache and writes its own run directory, so an
interrupted round only loses the calls that were in flight; rerunning skips everything that
already came back.

Paper selection: original cathode research only. Reviews and computational papers remain
in the frozen RAG corpus but must not become experimental measurement sources. Completion
requires the current postprocessing version, so old responses are replayed through the
cache after an integrity fix without changing the frozen prompt or old test outputs.

Usage:
    python scripts/run_full_extraction.py --dry-run
    python scripts/run_full_extraction.py --per-round 120
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.ingestion.llm_extraction.runner import POSTPROCESS_VERSION  # noqa: E402

REGISTRY = PROJECT_ROOT / "data/processed/corpus_registry.jsonl"
MINERU_DIR = PROJECT_ROOT / "data/processed/mineru"
RUNS_DIR = PROJECT_ROOT / "outputs/runs"
DONE_LOG = PROJECT_ROOT / "outputs/runs/full_extraction_rounds.jsonl"
STOP_FILE = PROJECT_ROOT / "outputs/runs/STOP_FULL_EXTRACTION"


def _primary_done_papers(exclude_labels: set[str]) -> list[str]:
    papers: list[str] = []
    for line in REGISTRY.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        entry = json.loads(line)
        if entry.get("duplicate_of") or entry.get("parse_status") != "done":
            continue
        if entry.get("screen_label") != "cathode_research" or entry.get("screen_label") in exclude_labels:
            continue
        papers.append(str(entry["paper_id"]))
    return papers


def _manifests() -> list[tuple[Path, dict]]:
    manifests = []
    for path in sorted(RUNS_DIR.glob("*/manifest.json")):
        if "_full_corpus" not in path.parent.name:
            continue
        try:
            manifest = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        if isinstance(manifest, dict):
            manifests.append((path, manifest))
    return manifests


def _recorded_cost() -> float:
    # The old round log contains duplicate interrupted entries; manifests are unique.
    return round(sum(float(m.get("cost_cny") or 0) for _, m in _manifests()), 6)


def _complete_outputs(manifest_path: Path, manifest: dict) -> bool:
    """A manifest certifies completion only after its output files are present."""
    finished_at = manifest.get("finished_at")
    if not isinstance(finished_at, str) or not finished_at.strip():
        return False
    try:
        datetime.fromisoformat(finished_at.replace("Z", "+00:00"))
    except ValueError:
        return False
    for filename, count_field in (
        ("predictions.jsonl", "measurements_kept"),
        ("predictions_grounded.jsonl", "measurements_grounded"),
        ("materials.jsonl", "materials"),
    ):
        path = manifest_path.parent / filename
        if not path.is_file():
            return False
        paper_ids = manifest.get("paper_ids")
        if not isinstance(paper_ids, list) or any(not isinstance(paper_id, str) for paper_id in paper_ids):
            return False
        expected = manifest.get(count_field)
        if count_field in manifest and (type(expected) is not int or expected < 0):
            return False
        attempted = set(paper_ids)
        actual = 0
        try:
            with path.open(encoding="utf-8") as handle:
                for line in handle:
                    if not line.strip():
                        continue
                    row = json.loads(line)
                    if not isinstance(row, dict) or row.get("paper_id") not in attempted:
                        return False
                    actual += 1
        except (OSError, UnicodeError, json.JSONDecodeError):
            return False
        if expected is not None and actual != expected:
            return False
    return True


def _already_extracted() -> set[str]:
    """Papers a finished round attempted and did not record as failed.

    Completion is read from the manifest's ``paper_ids``, not from ``predictions.jsonl``:
    a paper with no reportable measurement writes no rows and would otherwise be retried
    every round forever. A paper that lost one of its batches is listed under
    ``failed_papers`` and is re-queued — the cache serves the batches that did come back,
    so only the lost one is paid for again.
    """
    done: set[str] = set()
    for path, manifest in _manifests():
        if manifest.get("postprocess_version") != POSTPROCESS_VERSION or not _complete_outputs(path, manifest):
            continue
        failed = {row.get("paper_id") for row in manifest.get("failed_papers", [])}
        if not failed <= set(manifest.get("paper_ids", [])):
            continue  # failure attribution must refer to papers actually attempted
        if manifest.get("failed_batches") and not failed:
            continue  # legacy/malformed failure accounting must never certify completeness
        done |= {paper_id for paper_id in manifest.get("paper_ids", []) if paper_id not in failed}
    return done


def _failed_attempts() -> dict[str, int]:
    counts: dict[str, int] = {}
    manifests = _manifests()
    by_run = {path.parent.name: manifest for path, manifest in manifests}
    for _, manifest in manifests:
        if manifest.get("postprocess_version") != POSTPROCESS_VERSION:
            continue
        failed = {row.get("paper_id") for row in manifest.get("failed_papers", [])}
        if not failed <= set(manifest.get("paper_ids", [])) or (manifest.get("failed_batches") and not failed):
            failed = set(manifest.get("paper_ids", []))
        for paper_id in failed:
            counts[paper_id] = counts.get(paper_id, 0) + 1
    # A timeout/crash may produce no manifest. Record these attempts too, so restarting
    # the driver cannot pay for the same broken paper indefinitely. Manifest failures
    # above already account for finished runs and must not be counted a second time.
    if DONE_LOG.exists():
        for line in DONE_LOG.read_text(encoding="utf-8").splitlines():
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if record.get("postprocess_version") != POSTPROCESS_VERSION:
                continue
            attempted = set(record.get("paper_ids", []))
            manifest = by_run.get(record.get("run"))
            if manifest and manifest.get("postprocess_version") == POSTPROCESS_VERSION:
                attempted -= set(manifest.get("paper_ids", []))
            for paper_id in attempted:
                counts[paper_id] = counts.get(paper_id, 0) + 1
    return counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--per-round", type=int, default=40, help="papers per subprocess round")
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--exclude-label", action="append", default=["off_topic"])
    parser.add_argument("--max-papers", type=int, default=0, help="stop after this many papers (0 = all)")
    parser.add_argument("--rounds", type=int, default=0, help="stop after this many rounds (0 = until done)")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--status-json", action="store_true", help="read-only progress, shared with the supervisor")
    parser.add_argument("--max-cost-cny", type=float, default=600.0, help="stop below the overall thesis budget of 800 CNY")
    parser.add_argument("--round-timeout-s", type=float, default=3600, help="restart a stuck child using its response cache")
    parser.add_argument("--max-paper-attempts", type=int, default=3, help="isolate persistently failing papers without blocking the rest")
    args = parser.parse_args(argv)
    for name in ("per_round", "concurrency", "round_timeout_s", "max_paper_attempts", "max_cost_cny"):
        if getattr(args, name) <= 0:
            parser.error(f"--{name.replace('_', '-')} must be positive")
    for name in ("max_papers", "rounds"):
        if getattr(args, name) < 0:
            parser.error(f"--{name.replace('_', '-')} must be nonnegative")

    exclude = set(args.exclude_label)
    candidates = _primary_done_papers(exclude)
    done = _already_extracted()
    remaining = [paper for paper in candidates if paper not in done]
    attempts = _failed_attempts()
    blocked = [paper for paper in remaining if attempts.get(paper, 0) >= args.max_paper_attempts]
    if args.status_json:
        print(json.dumps({"postprocess_version": POSTPROCESS_VERSION, "candidates": len(candidates),
                          "complete": len(set(candidates) & done), "remaining": len(remaining),
                          "blocked_papers": blocked,
                          "recorded_cost_cny": _recorded_cost()}, ensure_ascii=False))
        return 0
    print(f"corpus: {len(candidates)} primary parsed papers (excluded labels: {sorted(exclude)})")
    print(f"already extracted: {len(done)}; remaining: {len(remaining)}")
    if args.max_papers:
        remaining = remaining[: args.max_papers]
    if not remaining:
        print("nothing to do")
        return 0

    rounds = 0
    while remaining:
        if STOP_FILE.exists():
            print(f"graceful stop requested by {STOP_FILE}; cached progress is preserved")
            return 5
        if not args.dry_run and _recorded_cost() >= args.max_cost_cny:
            print(f"recorded extraction cost reached limit {args.max_cost_cny:g} CNY; stopping")
            return 3
        if args.rounds and rounds >= args.rounds:
            print(f"stopped after {rounds} rounds (--rounds)")
            break
        attempts = _failed_attempts()
        pending = [paper for paper in remaining if attempts.get(paper, 0) < args.max_paper_attempts]
        if not pending:
            print(f"persistent failures need review after {args.max_paper_attempts} attempts: {remaining}")
            return 4
        batch = pending[: args.per_round]
        round_name = f"r2_full_corpus_integrity_{rounds + 1:02d}"
        command = [
            sys.executable, "-u", "scripts/extract_llm.py",
            "--prompt-version", "extract_v2",
            "--run-name", round_name,
            "--concurrency", str(args.concurrency),
        ]
        for paper_id in batch:
            command += ["--paper", paper_id]
        print(f"\n=== round {rounds + 1}: {len(batch)} papers -> {round_name}")
        print("  $ " + " ".join(command[:9]) + f" --paper ... ({len(batch)} ids)")
        if args.dry_run:
            remaining = [paper for paper in remaining if paper not in set(batch)]
            rounds += 1
            continue

        started = time.time()
        child_env = dict(os.environ)
        child_env.setdefault("PYTHONUNBUFFERED", "1")
        try:
            result = subprocess.run(command, cwd=PROJECT_ROOT, check=False, env=child_env, timeout=args.round_timeout_s)
            returncode = result.returncode
        except subprocess.TimeoutExpired:
            returncode = 124
            print("round timed out; successful responses remain cached")
        elapsed = time.time() - started
        manifest_candidates = [p for p in sorted(RUNS_DIR.glob(f"*_{round_name}/manifest.json"))
                               if p.stat().st_mtime >= started]
        record = {
            "round": rounds + 1,
            "papers": len(batch),
            "paper_ids": batch,
            "returncode": returncode,
            "postprocess_version": POSTPROCESS_VERSION,
            "elapsed_s": round(elapsed, 1),
            "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }
        if manifest_candidates:
            manifest = json.loads(manifest_candidates[-1].read_text(encoding="utf-8"))
            record.update({
                "run": manifest_candidates[-1].parent.name,
                "api_calls": manifest.get("api_calls"),
                "cache_hits": manifest.get("cache_hits"),
                "cost_cny": manifest.get("cost_cny"),
                "kept": manifest.get("measurements_kept"),
                "failed_papers": len(manifest.get("failed_papers", [])),
            })
        DONE_LOG.parent.mkdir(parents=True, exist_ok=True)
        with DONE_LOG.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        print(f"  round {rounds + 1} finished: rc={returncode} in {elapsed / 60:.1f} min, {record.get('cost_cny')}")

        progressed = _already_extracted()
        new_remaining = [paper for paper in remaining if paper not in progressed]
        if len(new_remaining) == len(remaining):
            updated_attempts = _failed_attempts()
            if not any(updated_attempts.get(paper, 0) > attempts.get(paper, 0) for paper in batch):
                print("no verifiable progress or recorded failure; stopping for review")
                return 2
            print("round made no progress; failures recorded for bounded retry/isolation")
        remaining = new_remaining
        rounds += 1

    print(f"\nrounds run: {rounds}; still remaining: {len(remaining)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
