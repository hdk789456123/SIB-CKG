"""Check controlled S3/S4 resources; execute only with explicit model-call and review gates.

The default mode validates local resources without generating answers. Execution uses
the shared bound QA runner/scorer, requires a human or disclosed AI-assisted review,
and writes new output only. It never creates or signs a human review declaration.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.infrastructure.eval.ai_review import check_ai_review
from backend.infrastructure.eval.controlled_resources import (
    ControlledProtocol,
    ResourceNotReady,
    compile_controlled,
    preflight,
)
from backend.infrastructure.eval.controlled_workflow import ControlledWorkflowSystem
from backend.infrastructure.eval.qa_runner import (
    load_benchmark,
    run_benchmark,
    save_results,
    summarize,
)
from backend.infrastructure.eval.usage_io import UsageEventStore, summarize_execution_usage
from backend.infrastructure.eval.workflow_protocol import RECIPES, credential_names
from backend.infrastructure.ingestion.retrieval_corpus import file_sha
from backend.infrastructure.retrieval.bound_hybrid_index import write_json


def check_review(path: Path, benchmark: Path) -> dict:
    review_bytes = path.read_bytes()
    review = json.loads(review_bytes)
    if (
        review.get("schema") not in {"qa_benchmark_review_signoff_v1", "qa_benchmark_ai_assisted_review_v1"}
        or review.get("benchmark_sha256") != file_sha(benchmark)
        or not isinstance(review.get("reviewer"), str)
        or not review["reviewer"].strip()
    ):
        raise ValueError("a complete source-bound benchmark review declaration is required")
    timestamp = datetime.fromisoformat(review["reviewed_at"])
    if timestamp.tzinfo is None or timestamp.timestamp() > time.time():
        raise ValueError("review timestamp must be timezone-aware and cannot be in the future")
    if review["schema"] == "qa_benchmark_ai_assisted_review_v1":
        return {
            "signoff_sha256": hashlib.sha256(review_bytes).hexdigest(),
            "benchmark_sha256": review["benchmark_sha256"],
            **check_ai_review(review, benchmark),
        }
    if review.get("human_review_completed") is not True:
        raise ValueError("a complete source-bound human benchmark review declaration is required")
    return {
        "signoff_sha256": hashlib.sha256(review_bytes).hexdigest(),
        "benchmark_sha256": review["benchmark_sha256"],
        "human_review_declaration_supplied": True,
        "human_identity_independently_verified": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--protocol", type=Path, required=True)
    parser.add_argument("--recipe", choices=RECIPES, required=True)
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
        raise FileExistsError("controlled evaluation requires a new output directory")
    protocol_bytes = args.protocol.read_bytes()
    protocol = ControlledProtocol.model_validate_json(protocol_bytes)
    items = None
    review = None
    if args.run_with_model_calls:
        if args.benchmark is None or args.benchmark_review is None:
            parser.error("execution requires --benchmark and --benchmark-review")
        review = check_review(args.benchmark_review, args.benchmark)
        items = load_benchmark(args.benchmark, args.split)
        if args.limit:
            items = items[: args.limit]
        if not items:
            parser.error("selected benchmark is empty")
    names = credential_names(protocol)
    env = dotenv_values(args.env_file, interpolate=False) if args.env_file.is_file() else {}
    credentials = {
        key: str(os.environ[key] if key in os.environ else env.get(key) or "") for key in names
    }
    recipe = compile_controlled(protocol, args.recipe, credentials)
    # Local inference uses explicit local directories. Never download fallback weights.
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    args.out_dir.mkdir(parents=True, exist_ok=False)
    manifest = {
        "schema": "controlled_qa_run_v1",
        "status": "checking_resources",
        "recipe": recipe.public,
        "protocol_file_sha256": hashlib.sha256(protocol_bytes).hexdigest(),
        "run_with_model_calls": args.run_with_model_calls,
        "review": review,
        "split": args.split,
        "limit": args.limit,
        "quality_certified": False,
        "human_judge_calibrated": False,
        "started_unix": time.time(),
        "implementation_sha256": {
            name: file_sha(ROOT / name)
            for name in (
                "scripts/run_controlled_qa.py",
                "backend/infrastructure/eval/controlled_resources.py",
                "backend/infrastructure/eval/ai_review.py",
                "backend/infrastructure/eval/controlled_workflow.py",
                "backend/infrastructure/diagnostics.py",
                "backend/infrastructure/eval/workflow_protocol.py",
                "backend/infrastructure/eval/qa_runner.py",
                "backend/infrastructure/research/answering.py",
                "backend/infrastructure/research/retrieval.py",
                "backend/infrastructure/research/planning.py",
                "backend/infrastructure/research/verification.py",
                "backend/workflows/research/graph.py",
                "backend/infrastructure/tools/graph_tool.py",
            )
        },
    }

    def save():
        write_json(args.out_dir / "run_manifest.json", manifest)

    save()
    ready = None
    system = None
    try:
        ready = preflight(protocol, recipe)
        manifest["resource_checks"] = ready.metadata
        if args.protocol.read_bytes() != protocol_bytes:
            raise ValueError("protocol changed during resource checks")
        if not args.run_with_model_calls:
            manifest.update(status="resources_verified_generation_not_started", model_api_calls=0)
            return 0
        if (
            file_sha(args.benchmark) != review["benchmark_sha256"]
            or file_sha(args.benchmark_review) != review["signoff_sha256"]
            or check_review(args.benchmark_review, args.benchmark) != review
        ):
            raise ValueError("protocol or benchmark changed before execution")
        system = ControlledWorkflowSystem(protocol, recipe, ready)
        trace_dir = args.out_dir / "traces"
        trace_dir.mkdir()

        def persist_trace(position, trace):
            target = trace_dir / f"{position:04d}.json"
            if target.exists():
                raise FileExistsError("execution trace already exists")
            write_json(target, trace)

        system.set_trace_sink(persist_trace)
        usage_store = UsageEventStore(args.out_dir / "model_usage")
        system.set_usage_sink(usage_store)
        manifest.update(
            status="running",
            system_name=system.name,
            system_metadata=system.metadata,
            model_api_calls=None,
            benchmark_path=str(args.benchmark.resolve()),
            benchmark_file_sha256=review["benchmark_sha256"],
            selected_items=len(items),
        )
        save()
        results = run_benchmark(items, system)
        system.finish_validation()
        usage_store.verify(system.metadata["executions"])
        if (
            args.protocol.read_bytes() != protocol_bytes
            or file_sha(args.benchmark) != review["benchmark_sha256"]
            or file_sha(args.benchmark_review) != review["signoff_sha256"]
            or check_review(args.benchmark_review, args.benchmark) != review
        ):
            raise ValueError("protocol or benchmark changed during execution")
        save_results(results, args.out_dir / f"{system.name}.jsonl")
        summary = summarize(items, results, qualitative_categories={"mechanism"} if args.qualitative_mechanism else frozenset())
        (args.out_dir / "summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        )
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
        if system is not None:
            manifest["system_metadata"] = system.metadata
            manifest["usage_summary"] = summarize_execution_usage(system.metadata["executions"])
        cleanup_error = None
        if ready is not None:
            try:
                ready.close()
            except Exception as error:
                cleanup_error = error
                manifest["cleanup_error_type"] = type(error).__name__
                if manifest["status"] not in {
                    "failed",
                    "resources_not_ready",
                    "failed_after_execution",
                }:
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
        if cleanup_error is not None and manifest["status"] == "resource_cleanup_failed":
            raise RuntimeError("controlled resource cleanup failed") from None


if __name__ == "__main__":
    raise SystemExit(main())
