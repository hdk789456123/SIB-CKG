"""Check isolated S0/S1 locally; generation requires explicit execution and disclosed review."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.infrastructure.eval.controlled_resources import ResourceNotReady
from backend.infrastructure.eval.qa_runner import (
    load_benchmark,
    run_benchmark,
    save_results,
    summarize,
)
from backend.infrastructure.eval.simple_baselines import (
    SYSTEMS,
    BaselineProtocol,
    ControlledBaselineSystem,
    load_common,
    prepare_baseline,
)
from backend.infrastructure.eval.usage_io import UsageEventStore, summarize_execution_usage
from backend.infrastructure.ingestion.retrieval_corpus import file_sha
from backend.infrastructure.retrieval.bound_hybrid_index import write_json
from scripts.run_controlled_qa import check_review


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--protocol", type=Path, required=True)
    parser.add_argument("--system", choices=SYSTEMS, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    parser.add_argument("--run-with-model-calls", action="store_true")
    parser.add_argument("--benchmark", type=Path)
    parser.add_argument("--benchmark-review", type=Path)
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--qualitative-mechanism", action="store_true")
    args = parser.parse_args(argv)
    if args.limit < 0:
        parser.error("--limit must be nonnegative")
    if args.out_dir.exists():
        raise FileExistsError("baseline evaluation requires a new output directory")
    protocol_sha = file_sha(args.protocol)
    protocol = BaselineProtocol.model_validate_json(args.protocol.read_bytes())
    common = load_common(protocol)
    review, items = None, None
    if args.run_with_model_calls:
        if args.benchmark is None or args.benchmark_review is None:
            parser.error("execution requires --benchmark and --benchmark-review")
        review = check_review(args.benchmark_review, args.benchmark)
        items = load_benchmark(args.benchmark, args.split)
        if args.limit:
            items = items[: args.limit]
        if not items:
            parser.error("selected benchmark is empty")
    binding = protocol.plan_s0 if args.system == "s0_plan" else common.primary
    names = {binding.api_key_env, binding.base_url_env}
    env = dotenv_values(args.env_file, interpolate=False) if args.env_file.is_file() else {}
    credentials = {
        key: str(os.environ[key] if key in os.environ else env.get(key) or "") for key in names
    }
    args.out_dir.mkdir(parents=True, exist_ok=False)
    manifest = {
        "schema": "controlled_simple_baseline_run_v1",
        "status": "checking_local_inputs",
        "system_role": args.system,
        "protocol_file_sha256": protocol_sha,
        "run_with_model_calls": args.run_with_model_calls,
        "review": review,
        "split": args.split,
        "limit": args.limit,
        "quality_certified": False,
        "human_judge_calibrated": False,
        "started_unix": time.time(),
        "model_invocations": 0,
        "monetary_cost": None,
    }
    system = None

    def save():
        write_json(args.out_dir / "run_manifest.json", manifest)

    save()
    try:
        ready = prepare_baseline(protocol, args.system, credentials)
        # These control files are checked before/after each call and content-rechecked at the end.
        ready.hashes[args.protocol.resolve()] = protocol_sha
        if review:
            ready.hashes.update({Path(name): digest for name, digest in review.get("bound_review_files_sha256", {}).items()})
            ready.hashes[args.benchmark.resolve()] = review["benchmark_sha256"]
            ready.hashes[args.benchmark_review.resolve()] = review["signoff_sha256"]
        for path in ready.hashes:
            stat = path.stat()
            ready.stats[str(path)] = (stat.st_size, stat.st_mtime_ns, stat.st_ino)
        ready.finish_validation()
        manifest["preparation"] = ready.metadata
        if not args.run_with_model_calls:
            manifest["status"] = "local_inputs_verified_generation_not_started"
            return 0
        system = ControlledBaselineSystem(ready)
        trace_dir = args.out_dir / "traces"
        trace_dir.mkdir()

        def persist_trace(position, trace):
            path = trace_dir / f"{position:04d}.json"
            if path.exists():
                raise FileExistsError("baseline trace already exists")
            write_json(path, trace)

        system.set_trace_sink(persist_trace)
        usage_store = UsageEventStore(args.out_dir / "model_usage")
        system.set_usage_sink(usage_store)
        manifest.update(
            status="running",
            system_name=system.name,
            selected_items=len(items),
            system_metadata=system.metadata,
            model_invocations=None,
        )
        save()
        results = run_benchmark(items, system)
        system.finish_validation()
        usage_store.verify(system.metadata["executions"])
        summary = summarize(items, results, qualitative_categories={"mechanism"} if args.qualitative_mechanism else frozenset())
        save_results(results, args.out_dir / f"{system.name}.jsonl")
        write_json(args.out_dir / "summary.json", summary)
        manifest["status"] = (
            "completed_with_operational_errors" if summary["errors"] else "completed"
        )
        return 0
    except ResourceNotReady as error:
        manifest.update(status="resources_not_ready", failure_code=error.code)
        return 2
    except Exception as error:
        manifest.update(status="failed", error_type=type(error).__name__)
        raise
    finally:
        if system is not None:
            manifest["usage_summary"] = summarize_execution_usage(system.metadata["executions"])
            manifest.update(
                system_metadata=system.metadata,
                model_invocations=system.metadata["model_invocations"],
            )
        manifest["finished_unix"] = time.time()
        manifest["artifacts_sha256"] = {
            str(p.relative_to(args.out_dir)): file_sha(p)
            for p in sorted(args.out_dir.rglob("*"))
            if p.is_file() and p != args.out_dir / "run_manifest.json"
        }
        save()
        print(
            json.dumps(
                {"status": manifest["status"], "out_dir": str(args.out_dir)}, ensure_ascii=False
            )
        )


if __name__ == "__main__":
    raise SystemExit(main())
