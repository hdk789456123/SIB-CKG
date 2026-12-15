"""RAGAS 评测命令行脚本。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.config.containers import Container
from backend.config.settings import AppSettings
from backend.infrastructure.eval.loader import load_benchmark_records
from backend.infrastructure.eval.runner import run_ragas_benchmark
from backend.infrastructure.eval.serializer import serialize_ragas_summary
from backend.infrastructure.integrations.langsmith import enable_langsmith_tracing


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="RAGAS 评测脚本 —— 面向钠离子电池 RAG 系统",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--mode",
        choices=["dense", "bm25", "hybrid"],
        default=None,
        help="检索模式（默认使用 .env 中的 RETRIEVAL_MODE）",
    )
    parser.add_argument(
        "--output", "-o",
        type=str,
        default=None,
        help="JSON 报告保存路径（不指定则只打印到终端）",
    )
    parser.add_argument(
        "--benchmark",
        type=str,
        default=None,
        help="自定义 benchmark jsonl 路径",
    )
    parser.add_argument(
        "--no-llm",
        action="store_true",
        help="仅禁用 LLM 评分；回答生成和验证仍可能调用 LLM",
    )
    parser.add_argument(
        "--llm",
        action="store_true",
        help="强制使用 LLM 评分（需要 chat_primary_provider=openai 且 OPENAI_API_KEY 可用）",
    )
    return parser.parse_args()


def _llm_scoring_guard(settings: AppSettings) -> str | None:
    provider = (settings.chat_primary_provider or "").strip().lower()
    api_key = (settings.openai_api_key or "").strip()

    if provider == "openai" and api_key:
        return None

    missing: list[str] = []
    if provider != "openai":
        missing.append(f"chat_primary_provider={provider or 'unset'}")
    if not api_key:
        missing.append("OPENAI_API_KEY=unset")
    return (
        "--llm requires OpenAI-backed scoring, but the current environment is missing: "
        + ", ".join(missing)
        + ". Refusing to silently fall back to keyword scoring."
    )


def _print_summary(summary_dict: dict) -> None:
    """美化打印评测摘要。"""
    print("\n" + "=" * 56)
    print("  📊  RAGAS 评测报告")
    print("=" * 56)
    print(f"  检索模式        : {summary_dict['mode']}")
    print(f"  评分方式        : {'LLM' if summary_dict['llm_used'] else '词面代理（仅评分不使用 LLM）'}")
    print(f"  评测问题数      : {summary_dict['total_questions']}")
    if 'successful_questions' in summary_dict:
        print(f"  成功 / 失败     : {summary_dict['successful_questions']} / {summary_dict['failed_questions']}")
        print("  指标分母        : 成功题数；须同时报告失败数")
    print(f"  总耗时          : {summary_dict['elapsed_total_s']} s")
    print("-" * 56)
    print(f"  faithfulness      （忠实度）    : {summary_dict['faithfulness']:.4f}")
    print(f"  answer_relevancy  （答案相关性）: {summary_dict['answer_relevancy']:.4f}")
    print(f"  context_precision （上下文精准）: {summary_dict['context_precision']:.4f}")
    print(f"  context_recall    （上下文召回）: {summary_dict['context_recall']:.4f}")
    print("=" * 56)

    rows = summary_dict.get("rows", [])
    if rows:
        print("\n  📋 逐题明细：")
        print("-" * 56)
        for i, row in enumerate(rows, 1):
            print(f"  [{i}] {row['question'][:50]}…")
            if row.get('status') == 'error':
                print(f"       ERROR: {row.get('error_type', 'unknown')}; 未评分")
                continue
            print(f"       F={row['faithfulness']:.3f}  "
                  f"AR={row['answer_relevancy']:.3f}  "
                  f"CP={row['context_precision']:.3f}  "
                  f"CR={row['context_recall']:.3f}  "
                  f"({row['elapsed_s']}s)")
    print()


def main() -> None:
    args = parse_args()

    settings = AppSettings(_env_file=PROJECT_ROOT / ".env", project_root=PROJECT_ROOT)  # type: ignore[call-arg]
    enable_langsmith_tracing(settings)
    container = Container(settings)

    if args.llm:
        guard_message = _llm_scoring_guard(settings)
        if guard_message is not None:
            print(f"ERROR: {guard_message}", file=sys.stderr)
            raise SystemExit(2)

    # use_llm 优先级：--llm > --no-llm > 自动判断
    use_llm: bool | None = None
    if args.llm:
        use_llm = True
    elif args.no_llm:
        use_llm = False

    benchmark_path = Path(args.benchmark) if args.benchmark else None
    if benchmark_path is None:
        benchmark_path = PROJECT_ROOT / "data/benchmark/qa_benchmark.jsonl"

    print(f"\n🔬 启动 RAGAS 评测（mode={args.mode or 'env default'}）…\n")

    records = load_benchmark_records(benchmark_path)
    summary = run_ragas_benchmark(
        records=records,
        workflow=container.research_workflow,
        runtime=container.retrieval_runtime,
        mode=args.mode,
        use_llm=use_llm,
    )

    summary_dict = serialize_ragas_summary(summary)
    _print_summary(summary_dict)

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(summary_dict, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"✅ 报告已保存至：{out_path}\n")


if __name__ == "__main__":
    main()
