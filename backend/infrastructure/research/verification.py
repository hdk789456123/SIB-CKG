from __future__ import annotations

import json
import logging
from typing import Any, Protocol

from langchain.messages import HumanMessage, SystemMessage
from langchain_core.documents import Document

from backend.domain.trust import ClaimVerdict
from backend.infrastructure.ai.chat_models import ChatModelRegistry, ChatRole
from backend.infrastructure.verification import keyword_support_report
from backend.infrastructure.verification.crag import decide_crag
from backend.infrastructure.verification.judge import parse_judge_payload
from backend.infrastructure.verification.runtime import VerificationRuntimeSettings
from backend.infrastructure.verification.self_reflection import apply_self_rag_revision
from backend.workflows.research.contracts import (
    AnswerDraft,
    ResearchPlanDraft,
    RetrievedContext,
    RetrieverPort,
    SelfRAGReflection,
    VerificationOutcome,
)

logger = logging.getLogger(__name__)

_LLM_JUDGE_CONFIDENCE_THRESHOLD = 0.5
_LLM_JUDGE_SUPPORT_RATIO_THRESHOLD = 0.5

_JUDGE_SYSTEM_PROMPT = """You are a factual evidence judge.
Return strict JSON with:
{
  "claims": [{"claim": "...", "verdict": "supported", "evidence_ids": [1], "reasoning": "..."}],
  "overall_confidence": 0.0
}
Only use verdict values: supported, partially_supported, not_supported.
"""

_SELF_RAG_SYSTEM_PROMPT = """You are a reflective answer critic.
Return strict JSON with:
{
  "unsupported_claims": [{"claim": "...", "issue": "...", "action": "keep"}],
  "revised_answer": "..."
}
Only use action values: keep, revise.
"""


class JudgePort(Protocol):
    def verify(self, *, answer: str, documents: list[Document]) -> tuple[float, list[ClaimVerdict]]: ...


class SelfRAGPort(Protocol):
    def reflect(
        self,
        *,
        query: str,
        answer: str,
        documents: list[Document],
    ) -> tuple[str, list[SelfRAGReflection]]: ...


def _message_text(message: Any) -> str:
    content = getattr(message, "content", message)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                value = item.get("text")
                if isinstance(value, str):
                    parts.append(value)
        return "".join(parts)
    return str(content) if content is not None else ""


def _extract_json_payload(text: str) -> dict[str, object] | None:
    start_index: int | None = None
    depth = 0
    in_string = False
    escape = False

    for index, char in enumerate(text):
        if start_index is None:
            if char == "{":
                start_index = index
                depth = 1
                in_string = False
                escape = False
            continue

        if in_string:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
            continue

        if char == '"':
            in_string = True
            continue
        if char == "{":
            depth += 1
            continue
        if char != "}":
            continue

        depth -= 1
        if depth != 0:
            continue

        candidate = text[start_index : index + 1]
        try:
            payload = json.loads(candidate)
        except json.JSONDecodeError:
            start_index = None
            continue
        return payload if isinstance(payload, dict) else None

    return None


def _format_documents(documents: list[Document], *, limit: int = 6) -> str:
    lines: list[str] = []
    for index, document in enumerate(documents[:limit], start=1):
        metadata = document.metadata or {}
        source = metadata.get("source_name", "unknown")
        section = metadata.get("section_label") or metadata.get("section") or "root"
        snippet = " ".join(document.page_content.split())
        lines.append(f"[{index}] source={source} section={section}\n{snippet[:600]}")
    return "\n\n".join(lines) if lines else "No evidence."


def _mcp_observations_to_documents(observations: list[dict[str, Any]] | None) -> list[Document]:
    documents: list[Document] = []
    for index, item in enumerate(observations or [], start=1):
        content = " ".join(str(item.get("content") or "").split())
        if not content:
            continue
        source = " ".join(str(item.get("source") or "mcp").split()) or "mcp"
        documents.append(
            Document(
                page_content=content,
                metadata={
                    "source_name": f"MCP:{source}",
                    "section": "external",
                    "modality": "external",
                    "retrieval_channel": "mcp",
                    "mcp_observation_index": index,
                },
            )
        )
    return documents


def _revised_result(answer: AnswerDraft, revised_text: str) -> dict[str, Any]:
    result = dict(answer.result)
    if len(result) == 1:
        key = next(iter(result))
        result[key] = revised_text
        return result
    result["answer"] = revised_text
    return result


class RegistryJudgeAdapter:
    def __init__(self, chat_models: ChatModelRegistry) -> None:
        self._chat_models = chat_models

    def verify(self, *, answer: str, documents: list[Document]) -> tuple[float, list[ClaimVerdict]]:
        if not documents or not self._chat_models.is_configured(ChatRole.JUDGE):
            return 0.0, []

        try:
            model = self._chat_models.get(ChatRole.JUDGE)
            response = model.invoke(
                [
                    SystemMessage(content=_JUDGE_SYSTEM_PROMPT),
                    HumanMessage(
                        content=(
                            f"Answer:\n{answer}\n\n"
                            f"Evidence:\n{_format_documents(documents)}\n\n"
                            "Return JSON only."
                        )
                    ),
                ]
            )
        except Exception:
            logger.warning(
                "LLM judge invocation failed; degrading to keyword verification.",
                exc_info=True,
            )
            return 0.0, []

        payload = _extract_json_payload(_message_text(response))
        if payload is None:
            logger.warning(
                "LLM judge returned an unparseable JSON payload; degrading to keyword verification."
            )
            return 0.0, []
        return parse_judge_payload(payload)


class RegistrySelfRAGAdapter:
    def __init__(self, chat_models: ChatModelRegistry) -> None:
        self._chat_models = chat_models

    def reflect(
        self,
        *,
        query: str,
        answer: str,
        documents: list[Document],
    ) -> tuple[str, list[SelfRAGReflection]]:
        if not documents or not self._chat_models.is_configured(ChatRole.JUDGE):
            return answer, []

        try:
            # Phase 5 reuses the judge-capable role for self-reflection so all
            # model initialization stays inside ChatModelRegistry.
            model = self._chat_models.get(ChatRole.JUDGE)
            response = model.invoke(
                [
                    SystemMessage(content=_SELF_RAG_SYSTEM_PROMPT),
                    HumanMessage(
                        content=(
                            f"Query:\n{query}\n\n"
                            f"Answer:\n{answer}\n\n"
                            f"Evidence:\n{_format_documents(documents)}\n\n"
                            "Return JSON only."
                        )
                    ),
                ]
            )
        except Exception:
            logger.warning(
                "Self-RAG reflection failed; keeping the original answer.",
                exc_info=True,
            )
            return answer, []

        payload = _extract_json_payload(_message_text(response))
        if payload is None:
            logger.warning(
                "Self-RAG returned an unparseable JSON payload; keeping the original answer."
            )
            return answer, []
        return apply_self_rag_revision(original_answer=answer, payload=payload)


class VerificationService:
    def __init__(
        self,
        runtime: VerificationRuntimeSettings,
        retriever: RetrieverPort | None = None,
        judge: JudgePort | None = None,
        self_rag: SelfRAGPort | None = None,
    ) -> None:
        self._runtime = runtime
        self._retriever = retriever
        self._judge = judge
        self._self_rag = self_rag

    def verify(
        self,
        *,
        query: str,
        answer: AnswerDraft,
        retrieved: RetrievedContext,
        plan: ResearchPlanDraft,
        mode: str | None = None,
        mcp_observations: list[dict[str, Any]] | None = None,
    ) -> VerificationOutcome:
        external_documents = _mcp_observations_to_documents(mcp_observations)
        active_retrieved = retrieved
        verification_documents = [*active_retrieved.documents, *external_documents]
        trust = keyword_support_report(answer.text, verification_documents)
        refined_retrieved: RetrievedContext | None = None

        if (
            self._runtime.crag_enabled
            and self._retriever is not None
            and verification_documents
            and (trust.confidence or 0.0) < self._runtime.crag_confidence_high
        ):
            refined_retrieved = self._retriever.retrieve(query=query, plan=plan, mode=mode)
            if refined_retrieved.documents:
                active_retrieved = refined_retrieved
                verification_documents = [*active_retrieved.documents, *external_documents]
                trust = keyword_support_report(answer.text, verification_documents)

        llm_judge_claims: list[ClaimVerdict] = []

        if self._runtime.llm_judge_enabled and self._judge is not None and verification_documents:
            confidence, verdicts = self._judge.verify(answer=answer.text, documents=verification_documents)
            if verdicts:
                supported_count = sum(
                    1 for verdict in verdicts if verdict.verdict in {"supported", "partially_supported"}
                )
                support_ratio = supported_count / len(verdicts)
                answer_supported = (
                    confidence >= _LLM_JUDGE_CONFIDENCE_THRESHOLD
                    and support_ratio >= _LLM_JUDGE_SUPPORT_RATIO_THRESHOLD
                )
                recommendation = (
                    "Answer appears grounded in retrieved evidence."
                    if answer_supported
                    else "Evidence is weak. Review unsupported claims."
                )
                trust = trust.model_copy(
                    update={
                        "answer_supported": answer_supported,
                        "recommendation": recommendation,
                        "confidence": confidence,
                        "judge_mode": "llm_judge",
                        "claim_verdicts": verdicts,
                    }
                )
                llm_judge_claims = verdicts

        crag = None
        if self._runtime.crag_enabled:
            crag = decide_crag(
                confidence=trust.confidence,
                high=self._runtime.crag_confidence_high,
                low=self._runtime.crag_confidence_low,
                refined_docs_count=len(active_retrieved.documents) if refined_retrieved is not None else 0,
            )

        revised_answer = None
        self_rag_reflections: list[SelfRAGReflection] = []
        if self._runtime.self_rag_enabled and self._self_rag is not None and verification_documents:
            revised_text, self_rag_reflections = self._self_rag.reflect(
                query=query,
                answer=answer.text,
                documents=verification_documents,
            )
            self_rag_reflections = self_rag_reflections[: self._runtime.self_rag_max_reflections]
            if revised_text != answer.text:
                revised_answer = AnswerDraft(
                    text=revised_text,
                    result=_revised_result(answer, revised_text),
                )

        return VerificationOutcome(
            trust_report=trust,
            revised_answer=revised_answer,
            refined_retrieved=refined_retrieved,
            crag=crag,
            self_rag=self_rag_reflections,
            llm_judge=llm_judge_claims,
        )
