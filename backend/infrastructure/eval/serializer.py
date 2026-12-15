from __future__ import annotations

from typing import Any

from .runner import RagasSummary


def serialize_ragas_summary(summary: RagasSummary) -> dict[str, Any]:
    stable_rows = list(summary.rows)
    return {
        "faithfulness": round(summary.faithfulness, 4),
        "answer_relevancy": round(summary.answer_relevancy, 4),
        "context_precision": round(summary.context_precision, 4),
        "context_recall": round(summary.context_recall, 4),
        "total_questions": summary.total_questions,
        "successful_questions": summary.successful_questions,
        "failed_questions": summary.failed_questions,
        "schema_version": summary.schema_version,
        "metric_denominator": summary.metric_denominator,
        "llm_used": summary.llm_used,
        "mode": summary.mode,
        "elapsed_total_s": round(summary.elapsed_total_s, 2),
        "rows": stable_rows,
    }
