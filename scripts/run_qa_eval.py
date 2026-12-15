"""Run benchmark v2 on one or more systems and write comparable results (plan v2, R5).

    python scripts/run_qa_eval.py --system direct --split dev --limit 5
    python scripts/run_qa_eval.py --system workflow --split test
    python scripts/run_qa_eval.py --system direct --system workflow --split test --compare

Systems: ``direct`` = primary chat model without retrieval (S0); ``bm25`` = a source-bound
BM25 snapshot plus one generation call (S1); ``workflow`` = the production
research workflow with whatever feature flags are set in the environment (CORRECTIVE_RETRIEVAL_ENABLED,
GRAPH_QUERY_ENABLED, BGE_SPARSE_ENABLED, ...), so an ablation is just a different environment.
Each run spends model tokens: use --limit while developing.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.eval.bm25_system import BM25RAGSystem, FrozenBM25Corpus  # noqa: E402
from backend.infrastructure.eval.qa_response import (  # noqa: E402
    response_text,
    response_total_tokens,
)
from backend.infrastructure.eval.qa_runner import (  # noqa: E402
    SystemAnswer,
    compare,
    load_benchmark,
    run_benchmark,
    save_results,
    summarize,
)
from backend.infrastructure.ingestion.corpus.identifiers import title_similarity  # noqa: E402
from backend.infrastructure.ingestion.corpus.registry import load_registry  # noqa: E402

TITLE_MATCH = 0.9


def _model_metadata(registry, role) -> dict:
    resolved = registry._resolve(role)
    base = resolved.kwargs.get("base_url")
    return {"provider": resolved.provider, "model": resolved.model,
            "temperature": resolved.kwargs.get("temperature"),
            "explicit_endpoint_sha256": hashlib.sha256(str(base).encode()).hexdigest() if base else None}


class DirectLLM:
    name = "direct"

    def __init__(self) -> None:
        from backend.config.containers import Container
        from backend.infrastructure.ai.chat_models import ChatRole

        registry = Container().chat_model_registry
        self.metadata = {"adapter": "direct", "primary": _model_metadata(registry, ChatRole.PRIMARY)}
        self._model = registry.get(ChatRole.PRIMARY)

    def answer(self, question: str) -> SystemAnswer:
        reply = self._model.invoke(question)
        return SystemAnswer(response_text(reply), cost_tokens=response_total_tokens(reply))


class WorkflowSystem:
    name = "workflow"

    def __init__(self, tag: str = "") -> None:
        from backend.application.research_chat.dto import ResearchChatRequest
        from backend.config.containers import Container
        from backend.infrastructure.ai.chat_models import ChatRole

        self.name = f"workflow{tag}"
        container = Container()
        self._service = container.build_research_chat_service()
        selected = ("retrieval_mode", "top_k", "image_top_k", "reranker_enabled", "reranker_provider",
                    "reranker_model", "bge_sparse_enabled", "hyde_enabled", "hyde_provider", "hyde_model",
                    "graph_retrieval_enabled", "graph_retrieval_top_k", "graph_v2_dir",
                    "graph_entity_linking_enabled", "graph_entity_model_path", "figure_index_dir",
                    "self_rag_enabled", "crag_enabled", "llm_judge_enabled")
        features = ("corrective_retrieval_enabled", "answer_retry_enabled", "max_rewrites",
                    "graph_query_enabled", "graph_query_text2cypher")
        self.metadata = {"adapter": "workflow", "models": {
            role.value: _model_metadata(container.chat_model_registry, role) for role in ChatRole},
            "settings": {key: str(value) if isinstance(value, Path) else value
                         for key in selected if (value := getattr(container.settings, key, None)) is not None},
            "v2_features": {key: getattr(container.v2_features, key) for key in features},
            "token_usage_scope": "unavailable_for_nested_workflow_calls"}
        self._request = ResearchChatRequest
        registry = load_registry(PROJECT_ROOT / "data/processed/corpus_registry.jsonl")
        self._titles = {e.paper_id: e.title for e in registry.values() if e.title}

    def _paper_id(self, citation) -> str:  # type: ignore[no-untyped-def]
        name = citation.source_title or citation.display_name or citation.source_name or ""
        best = max(self._titles.items(), key=lambda item: title_similarity(name, item[1]), default=("", ""))
        return best[0] if title_similarity(name, best[1]) >= TITLE_MATCH else name

    def answer(self, question: str) -> SystemAnswer:
        answer = self._service.run(self._request(query=question)).answer
        result = answer.result
        text = next((str(result[k]) for k in ("answer", "summary", "report", "text") if isinstance(result.get(k), str)), json.dumps(result, ensure_ascii=False))
        if (answer.evidence_policy or {}).get("answer_mode") == "refuse" and not text.strip():
            text = "No sufficient evidence."
        return SystemAnswer(text, sorted({self._paper_id(c) for c in answer.citations}))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--benchmark", default=str(PROJECT_ROOT / "data/benchmark/v2/test.jsonl"))
    parser.add_argument("--split", default="all", choices=["dev", "test", "all"])
    parser.add_argument("--system", action="append", choices=["direct", "bm25", "workflow"], required=True)
    parser.add_argument("--corpus", type=Path, help="explicit registry-bound retrieval snapshot for the S1 BM25 baseline")
    parser.add_argument("--bm25-top-k", type=int, default=6)
    parser.add_argument("--tag", default="", help="label for the workflow variant, e.g. _noGraph")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--compare", action="store_true")
    parser.add_argument("--out-dir", default=None)
    args = parser.parse_args(argv)
    if args.limit < 0:
        parser.error("--limit must be nonnegative")
    if len(args.system) != len(set(args.system)):
        parser.error("duplicate --system values are not allowed")
    if args.compare and len(args.system) != 2:
        parser.error("--compare requires both systems")
    if not re.fullmatch(r"[A-Za-z0-9_-]*", args.tag):
        parser.error("--tag accepts only letters, numbers, underscore and hyphen")
    if "bm25" in args.system and args.corpus is None:
        parser.error("--system bm25 requires --corpus")
    if args.bm25_top_k <= 0:
        parser.error("--bm25-top-k must be positive")

    benchmark = Path(args.benchmark)
    if not benchmark.exists():
        print(f"{benchmark} not found: benchmark v2 is written after the corpus is frozen")
        return 1
    items = load_benchmark(benchmark, args.split)
    if args.limit:
        items = items[: args.limit]
    if not items:
        parser.error("selected benchmark is empty")
    bm25_corpus = FrozenBM25Corpus(args.corpus) if "bm25" in args.system else None
    out_dir = Path(args.out_dir) if args.out_dir else PROJECT_ROOT / "outputs/qa" / f"{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns()}"
    # Claim a new output before constructing adapters, which may initialize external clients.
    out_dir.mkdir(parents=True, exist_ok=False)
    benchmark_sha = hashlib.sha256(benchmark.read_bytes()).hexdigest()
    manifest = {"schema": "qa_evaluation_run_v1", "status": "running", "benchmark_path": str(benchmark.resolve()),
                "benchmark_file_sha256": benchmark_sha, "selected_items": len(items), "split": args.split,
                "limit": args.limit, "systems": {}, "quality_certified": False, "human_judge_calibrated": False,
                "started_at_unix": time.time(), "implementation_sha256": {name: hashlib.sha256((PROJECT_ROOT / name).read_bytes()).hexdigest()
                    for name in ("scripts/run_qa_eval.py", "backend/infrastructure/eval/qa_runner.py",
                                 "backend/infrastructure/eval/qa_eval.py", "backend/infrastructure/eval/numeric_contract.py",
                                 "backend/infrastructure/eval/bm25_system.py", "backend/infrastructure/retrieval/text_index.py",
                                 "backend/infrastructure/retrieval/tokenization.py")}}
    def save_manifest():
        (out_dir / "run_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    save_manifest()
    all_results = {}
    try:
        for kind in args.system:
            if kind == "direct":
                system = DirectLLM()
            elif kind == "bm25":
                generator = DirectLLM()
                system = BM25RAGSystem(bm25_corpus, generator.answer, top_k=args.bm25_top_k)
                system.metadata["generator"] = generator.metadata
            else:
                system = WorkflowSystem(args.tag)
            manifest["systems"][system.name] = getattr(system, "metadata", {"adapter": kind, "configuration": "unreported"})
            save_manifest()
            results = run_benchmark(items, system)
            if hashlib.sha256(benchmark.read_bytes()).hexdigest() != benchmark_sha:
                raise ValueError("benchmark file changed while the system was running")
            all_results[system.name] = results
            save_results(results, out_dir / f"{system.name}.jsonl")
            summary = summarize(items, results)
            (out_dir / f"{system.name}_summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False), encoding="utf-8")
            print(system.name, json.dumps(summary, ensure_ascii=False))
        if args.compare:
            (name_a, a), (name_b, b) = all_results.items()
            comparison = compare(a, b)
            (out_dir / "comparison.json").write_text(json.dumps({"a": name_a, "b": name_b, **comparison}, indent=2), encoding="utf-8")
            print(f"{name_a} vs {name_b}:", json.dumps(comparison))
        manifest["status"] = "completed"
    except Exception as error:
        manifest["status"] = "failed"
        manifest["error_type"] = type(error).__name__
        raise
    finally:
        manifest["finished_at_unix"] = time.time()
        manifest["artifacts_sha256"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in out_dir.iterdir() if p.is_file() and p.name != "run_manifest.json"}
        save_manifest()
    print(f"-> {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
