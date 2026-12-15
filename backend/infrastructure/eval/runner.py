from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from backend.application.research_chat.dto import ResearchChatRequest
from backend.domain.chat import ResearchAnswer
from backend.workflows.research.contracts import AnswerDraft, RetrievedContext

logger = logging.getLogger(__name__)


def _answer_from_state(workflow: Any, state: dict[str, Any]) -> ResearchAnswer:
    answer_from_state = getattr(workflow, "answer_from_state", None)
    if callable(answer_from_state):
        return answer_from_state(state)

    payload = state.get("final_answer")
    if isinstance(payload, ResearchAnswer):
        return payload
    if isinstance(payload, dict):
        return ResearchAnswer.model_validate(payload)
    raise ValueError("Workflow state did not include a final_answer payload.")


@dataclass(slots=True)
class RagasRow:
    question: str
    answer: str
    contexts: list[str]
    ground_truth: str
    faithfulness: float = 0.0
    answer_relevancy: float = 0.0
    context_precision: float = 0.0
    context_recall: float = 0.0
    elapsed_s: float = 0.0
    retrieved_documents: list[dict[str, Any]] = field(default_factory=list)
    graph_context: str = ""
    status: str = "ok"
    error_type: str = ""
    answer_result: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class RagasSummary:
    faithfulness: float = 0.0
    answer_relevancy: float = 0.0
    context_precision: float = 0.0
    context_recall: float = 0.0
    total_questions: int = 0
    successful_questions: int = 0
    failed_questions: int = 0
    schema_version: int = 2
    metric_denominator: str = "successful_questions"
    llm_used: bool = False
    mode: str = "hybrid"
    elapsed_total_s: float = 0.0
    rows: list[dict[str, Any]] = field(default_factory=list)


def _score_with_ragas_llm(rows: list[RagasRow], runtime: Any) -> tuple[list[RagasRow], bool]:
    try:
        from datasets import Dataset  # type: ignore[import]
        from langchain_openai import ChatOpenAI, OpenAIEmbeddings  # type: ignore[import]
        from ragas import evaluate  # type: ignore[import]
        from ragas.embeddings import LangchainEmbeddingsWrapper  # type: ignore[import]
        from ragas.llms import LangchainLLMWrapper  # type: ignore[import]
        from ragas.metrics import (  # type: ignore[import]
            answer_relevancy,
            context_precision,
            context_recall,
            faithfulness,
        )
    except ImportError as exc:
        logger.warning("RAGAS or its dependencies are unavailable; skipping LLM scoring: %s", exc)
        return rows, False

    data = {
        "question": [row.question for row in rows],
        "answer": [row.answer for row in rows],
        "contexts": [row.contexts for row in rows],
        "ground_truth": [row.ground_truth for row in rows],
    }
    dataset = Dataset.from_dict(data)

    llm_kwargs: dict[str, Any] = {
        "model": runtime.chat_primary_model,
        "api_key": runtime.openai_api_key,
        "temperature": 0,
    }
    if runtime.openai_base_url:
        llm_kwargs["base_url"] = runtime.openai_base_url

    ragas_llm = LangchainLLMWrapper(ChatOpenAI(**llm_kwargs))
    ragas_embeddings = LangchainEmbeddingsWrapper(
        OpenAIEmbeddings(
            api_key=runtime.openai_api_key,
            **({"base_url": runtime.openai_base_url} if runtime.openai_base_url else {}),
        )
    )

    metrics = [faithfulness, answer_relevancy, context_precision, context_recall]
    for metric in metrics:
        metric.llm = ragas_llm
        if hasattr(metric, "embeddings"):
            metric.embeddings = ragas_embeddings

    try:
        result: Any = evaluate(dataset, metrics=metrics)
        df = result.to_pandas()
        for index, row in enumerate(rows):
            row.faithfulness = float(df.iloc[index].get("faithfulness", 0.0) or 0.0)
            row.answer_relevancy = float(df.iloc[index].get("answer_relevancy", 0.0) or 0.0)
            row.context_precision = float(df.iloc[index].get("context_precision", 0.0) or 0.0)
            row.context_recall = float(df.iloc[index].get("context_recall", 0.0) or 0.0)
    except Exception as exc:  # pragma: no cover - defensive fallback around optional deps
        logger.warning("RAGAS LLM evaluation failed: %s", exc)
        return rows, False

    return rows, True


def _score_keyword_fallback(row: RagasRow) -> RagasRow:
    answer_lower = row.answer.lower()
    gt_lower = row.ground_truth.lower()
    context_text = " ".join(row.contexts).lower()
    question_lower = row.question.lower()

    answer_words = {word for word in answer_lower.split() if len(word) > 3}
    if answer_words:
        row.faithfulness = sum(1 for word in answer_words if word in context_text) / len(answer_words)

    question_words = {word for word in question_lower.split() if len(word) > 3}
    if question_words:
        row.answer_relevancy = sum(1 for word in question_words if word in answer_lower) / len(question_words)

    gt_words = {word for word in gt_lower.split() if len(word) > 3}
    if gt_words and row.contexts:
        chunk_scores = []
        for chunk in row.contexts:
            chunk_lower = chunk.lower()
            chunk_scores.append(sum(1 for word in gt_words if word in chunk_lower) / len(gt_words))
        row.context_precision = sum(chunk_scores) / len(chunk_scores)
        row.context_recall = sum(1 for word in gt_words if word in context_text) / len(gt_words)

    return row


def run_ragas_benchmark(
    *,
    records: list[dict[str, Any]],
    workflow: Any,
    runtime: Any,
    mode: str | None,
    use_llm: bool | None,
) -> RagasSummary:
    started_at = time.time()
    eval_mode = mode or runtime.retrieval_mode
    eval_run_id = uuid4().hex
    rows: list[RagasRow] = []

    for record in records:
        question = str(record.get("question", "")).strip()
        if not question:
            continue

        question_started_at = time.time()
        answer_text = ""
        answer_result: dict[str, Any] = {}
        contexts = [""]
        retrieved_documents: list[dict[str, Any]] = []
        graph_context = ""
        status, error_type = "ok", ""
        try:
            state = workflow.invoke_state(
                ResearchChatRequest(
                    query=question,
                    mode=eval_mode,
                    session_id=f"eval::{eval_run_id}::{len(rows)}",
                )
            )
            answer = _answer_from_state(workflow, state)
            answer_result = dict(answer.result)
            draft = state.get("answer_draft")
            answer_text = draft.text if isinstance(draft, AnswerDraft) else ""
            for key in ("answer", "summary", "comparison"):
                value = answer_result.get(key)
                if isinstance(value, str) and value.strip():
                    answer_text = value
                    break
            retrieved = state.get("retrieved_context")
            if isinstance(retrieved, RetrievedContext):
                contexts = [doc.page_content[:800] for doc in retrieved.documents] or [""]
                retrieved_documents = [
                    {"page_content": doc.page_content, "metadata": dict(doc.metadata)}
                    for doc in retrieved.documents
                ]
                if retrieved.graph_rag is not None:
                    graph_context = retrieved.graph_rag.graph_context
        except Exception as exc:
            status, error_type = "error", type(exc).__name__
            logger.warning("Eval workflow execution failed for question %r: %s", question, exc)

        row = RagasRow(
            question=question,
            answer=answer_text,
            contexts=contexts,
            ground_truth=str(record.get("ground_truth", "")),
            elapsed_s=round(time.time() - question_started_at, 2),
            retrieved_documents=retrieved_documents,
            graph_context=graph_context,
            status=status,
            error_type=error_type,
            answer_result=answer_result,
        )
        rows.append(row)

    provider = str(getattr(runtime, "chat_primary_provider", "") or "").strip().lower()
    llm_available = provider == "openai" and bool(getattr(runtime, "openai_api_key", ""))
    llm_requested = llm_available if use_llm is None else bool(use_llm)

    scored_rows = [row for row in rows if row.status == "ok"]
    if scored_rows and llm_requested and llm_available:
        scored_rows, llm_used = _score_with_ragas_llm(scored_rows, runtime)
        if not llm_used:
            scored_rows = [_score_keyword_fallback(row) for row in scored_rows]
    else:
        scored_rows = [_score_keyword_fallback(row) for row in scored_rows]
        llm_used = False

    total = len(rows)

    def _mean(values: list[float]) -> float:
        return round(sum(values) / len(scored_rows), 4) if scored_rows else 0.0

    return RagasSummary(
        faithfulness=_mean([row.faithfulness for row in scored_rows]),
        answer_relevancy=_mean([row.answer_relevancy for row in scored_rows]),
        context_precision=_mean([row.context_precision for row in scored_rows]),
        context_recall=_mean([row.context_recall for row in scored_rows]),
        total_questions=total,
        successful_questions=len(scored_rows),
        failed_questions=total - len(scored_rows),
        llm_used=llm_used,
        mode=eval_mode,
        elapsed_total_s=round(time.time() - started_at, 2),
        rows=[
            {
                "question": row.question,
                "answer": row.answer,
                "answer_result": row.answer_result,
                "contexts": row.contexts,
                "retrieved_documents": row.retrieved_documents,
                "graph_context": row.graph_context,
                "status": row.status,
                "error_type": row.error_type,
                "ground_truth": row.ground_truth,
                "faithfulness": round(row.faithfulness, 4) if row.status == "ok" else None,
                "answer_relevancy": round(row.answer_relevancy, 4) if row.status == "ok" else None,
                "context_precision": round(row.context_precision, 4) if row.status == "ok" else None,
                "context_recall": round(row.context_recall, 4) if row.status == "ok" else None,
                "elapsed_s": row.elapsed_s,
            }
            for row in rows
        ],
    )
