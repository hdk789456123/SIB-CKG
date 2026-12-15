"""Check S2 resources; explicit reviewed execution uses isolated original v0.5 and shared scoring."""

from __future__ import annotations

import argparse
import hashlib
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
from backend.infrastructure.eval.historical_runtime import (
    HistoricalRuntimeProtocol,
    HistoricalWorkflowSystem,
    preflight_historical,
)
from backend.infrastructure.eval.qa_runner import (
    load_benchmark,
    run_benchmark,
    save_results,
    summarize,
)
from backend.infrastructure.eval.workflow_protocol import credential_names
from backend.infrastructure.ingestion.retrieval_corpus import file_sha
from backend.infrastructure.retrieval.bound_hybrid_index import write_json
from scripts.run_controlled_qa import check_review


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--protocol", type=Path, required=True)
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    parser.add_argument("--out-dir", type=Path, required=True)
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
        raise FileExistsError("historical controlled evaluation requires a new output directory")
    original = args.protocol.read_bytes()
    protocol = HistoricalRuntimeProtocol.model_validate_json(original)
    items, review = None, None
    if args.run_with_model_calls:
        if args.benchmark is None or args.benchmark_review is None:
            parser.error("execution requires --benchmark and --benchmark-review")
        review = check_review(args.benchmark_review, args.benchmark)
        items = load_benchmark(args.benchmark, args.split)
        if args.limit:
            items = items[: args.limit]
        if not items:
            parser.error("selected benchmark is empty")
    names = credential_names(protocol.common)
    env = dotenv_values(args.env_file, interpolate=False) if args.env_file.is_file() else {}
    credentials = {
        name: str(os.environ[name] if name in os.environ else env.get(name) or "") for name in names
    }
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", TOKENIZERS_PARALLELISM="false")
    args.out_dir.mkdir(parents=True, exist_ok=False)
    manifest = {
        "schema": "historical_controlled_qa_run_v1",
        "status": "checking_resources",
        "protocol": protocol.model_dump(mode="json"),
        "protocol_file_sha256": hashlib.sha256(original).hexdigest(),
        "run_with_model_calls": args.run_with_model_calls,
        "review": review,
        "split": args.split,
        "limit": args.limit,
        "model_api_calls": 0,
        "quality_certified": False,
        "human_judge_calibrated": False,
        "started_unix": time.time(),
        "implementation_sha256": {
            name: file_sha(ROOT / name)
            for name in (
                "scripts/run_historical_qa.py",
                "scripts/run_controlled_qa.py",
                "backend/infrastructure/eval/ai_review.py",
                "backend/infrastructure/eval/historical_runtime.py",
                "backend/infrastructure/eval/historical_runtime_child.py",
                "backend/infrastructure/eval/qa_runner.py",
            )
        },
    }

    def save():
        write_json(args.out_dir / "run_manifest.json", manifest)

    def inputs_unchanged():
        if args.protocol.read_bytes() != original:
            raise ValueError("historical protocol changed during the run")
        if review and (
            file_sha(args.benchmark) != review["benchmark_sha256"]
            or file_sha(args.benchmark_review) != review["signoff_sha256"]
            or check_review(args.benchmark_review, args.benchmark) != review
        ):
            raise ValueError("historical benchmark/review changed during the run")

    save()
    system = None
    try:
        ready = preflight_historical(protocol, credentials)
        manifest["resources"] = ready.metadata
        inputs_unchanged()
        if not args.run_with_model_calls:
            manifest["status"] = "resources_verified_generation_not_started"
            return 0
        system = HistoricalWorkflowSystem(protocol, ready, args.out_dir / "worker")
        trace_dir = args.out_dir / "traces"
        trace_dir.mkdir()

        def persist(position, trace):
            path = trace_dir / f"{position:04d}.json"
            if path.exists():
                raise FileExistsError("historical trace already exists")
            write_json(path, trace)

        from backend.infrastructure.eval.usage_io import UsageEventStore

        system.set_trace_sink(persist)
        usage_store = UsageEventStore(args.out_dir / "model_usage")
        system.set_usage_sink(usage_store)
        manifest.update(
            status="running",
            system_name=system.name,
            model_api_calls=None,
            benchmark_path=str(args.benchmark.resolve()),
            benchmark_file_sha256=review["benchmark_sha256"],
            selected_items=len(items),
        )
        save()
        results = run_benchmark(items, system)
        system.finish_validation()
        usage_store.verify(system.metadata["executions"])
        inputs_unchanged()
        save_results(results, args.out_dir / f"{system.name}.jsonl")
        summary = summarize(items, results, qualitative_categories={"mechanism"} if args.qualitative_mechanism else frozenset())
        write_json(args.out_dir / "summary.json", summary)
        manifest["status"] = (
            "completed_with_operational_errors" if summary["errors"] else "completed"
        )
        return 0
    except ResourceNotReady as error:
        manifest.update(
            status="resources_not_ready" if system is None else "failed_after_execution",
            failure_code=error.code,
            model_api_calls=0 if system is None else None,
        )
        return 2
    except Exception as error:
        manifest.update(status="failed", error_type=type(error).__name__)
        raise
    finally:
        cleanup_error = None
        if system is not None:
            from backend.infrastructure.eval.usage_io import summarize_execution_usage

            manifest["system_metadata"] = system.metadata
            manifest["usage_summary"] = summarize_execution_usage(system.metadata["executions"])
            try:
                system.close()
            except Exception as error:
                cleanup_error = error
                manifest["cleanup_error_type"] = type(error).__name__
                if manifest["status"] in {"completed", "completed_with_operational_errors"}:
                    manifest["status"] = "resource_cleanup_failed"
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
        if cleanup_error and manifest["status"] == "resource_cleanup_failed":
            raise RuntimeError("historical worker cleanup failed") from None


if __name__ == "__main__":
    raise SystemExit(main())
