from __future__ import annotations

import json
import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from backend.workflows.research.contracts import RetrievedContext


class NoEvidencePolicy(StrEnum):
    REFUSE = "refuse"
    EXTERNAL_FALLBACK = "external_fallback"
    ANSWER_WITH_WARNING = "answer_with_warning"


class AnswerMode(StrEnum):
    LOCAL_GROUNDED = "local_grounded"
    EXTERNAL_GROUNDED = "external_grounded"
    REFUSE = "refuse"
    UNGROUNDED_WARNING = "ungrounded_warning"


@dataclass(frozen=True, slots=True)
class EvidencePolicySettings:
    no_evidence_policy: NoEvidencePolicy = NoEvidencePolicy.EXTERNAL_FALLBACK
    allow_ungrounded_answer: bool = False
    mcp_enabled: bool = False
    mcp_pre_answer_enabled: bool = True
    min_local_evidence_docs: int = 1
    min_external_evidence_items: int = 1

    @classmethod
    def from_app_settings(cls, settings: Any) -> EvidencePolicySettings:
        raw_policy = str(getattr(settings, "no_evidence_policy", NoEvidencePolicy.EXTERNAL_FALLBACK.value))
        try:
            policy = NoEvidencePolicy(raw_policy.strip().lower())
        except ValueError:
            policy = NoEvidencePolicy.EXTERNAL_FALLBACK
        return cls(
            no_evidence_policy=policy,
            allow_ungrounded_answer=bool(getattr(settings, "allow_ungrounded_answer", False)),
            mcp_enabled=bool(getattr(settings, "mcp_enabled", False)),
            mcp_pre_answer_enabled=bool(getattr(settings, "mcp_pre_answer_enabled", True)),
            min_local_evidence_docs=max(0, int(getattr(settings, "min_local_evidence_docs", 1))),
            min_external_evidence_items=max(0, int(getattr(settings, "min_external_evidence_items", 1))),
        )


@dataclass(frozen=True, slots=True)
class EvidencePolicyDecision:
    answer_mode: AnswerMode
    local_evidence_status: str
    external_evidence_status: str
    should_run_mcp: bool
    should_call_llm: bool
    reason: str

    def to_payload(self) -> dict[str, Any]:
        return {
            "answer_mode": self.answer_mode.value,
            "local_evidence_status": self.local_evidence_status,
            "external_evidence_status": self.external_evidence_status,
            "should_run_mcp": self.should_run_mcp,
            "should_call_llm": self.should_call_llm,
            "reason": self.reason,
        }

    @classmethod
    def from_payload(cls, payload: dict[str, Any] | None) -> EvidencePolicyDecision:
        if not payload:
            return cls(
                answer_mode=AnswerMode.LOCAL_GROUNDED,
                local_evidence_status="sufficient",
                external_evidence_status="skipped",
                should_run_mcp=False,
                should_call_llm=True,
                reason="legacy default",
            )
        try:
            answer_mode = AnswerMode(str(payload.get("answer_mode", AnswerMode.LOCAL_GROUNDED.value)))
        except ValueError:
            return cls(
                answer_mode=AnswerMode.REFUSE,
                local_evidence_status=str(payload.get("local_evidence_status", "insufficient")),
                external_evidence_status=str(payload.get("external_evidence_status", "skipped")),
                should_run_mcp=False,
                should_call_llm=False,
                reason="invalid evidence policy payload",
            )
        return cls(
            answer_mode=answer_mode,
            local_evidence_status=str(payload.get("local_evidence_status", "sufficient")),
            external_evidence_status=str(payload.get("external_evidence_status", "skipped")),
            should_run_mcp=bool(payload.get("should_run_mcp", False)),
            should_call_llm=bool(payload.get("should_call_llm", True)),
            reason=str(payload.get("reason", "")),
        )


def _has_local_evidence(retrieved: RetrievedContext, *, min_documents: int) -> bool:
    min_documents = max(1, min_documents)
    if len(retrieved.documents) >= min_documents:
        return True
    if retrieved.citations:
        return True
    return retrieved.graph_rag is not None and not retrieved.graph_rag.is_empty()


def _has_external_evidence(observations: list[dict[str, Any]], *, min_items: int) -> bool:
    min_items = max(1, min_items)
    usable = [item for item in observations if str(item.get("content") or "").strip()]
    return len(usable) >= min_items


_FICTIONAL_OR_UNSUPPORTED_PATTERNS = (
    "fictional",
    "fictitious",
    "non existent",
    "nonexistent",
    "unobtainium",
    "kryptonite",
    "quantum banana",
    "teleportation",
    "room temperature superconduct",
    "zero resistance",
)

_EXTERNAL_OR_TEMPORAL_PATTERNS = (
    "latest",
    "current",
    "industry news",
    "government policy",
    "commercial price",
    "price trends",
    "usd per kilogram",
    "commercialization",
    "deployment outside",
    "outside this local corpus",
    "beyond the papers",
    "beyond this corpus",
    "catl",
    "byd",
)

_STRICT_QUERY_PATTERNS = (
    "doi",
    "exact",
    "proves",
    "reported for",
)


def _normalize_for_match(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def _significant_words(value: str) -> set[str]:
    stopwords = {
        "about",
        "after",
        "and",
        "are",
        "because",
        "beyond",
        "cathode",
        "cathodes",
        "corpus",
        "does",
        "for",
        "from",
        "how",
        "included",
        "into",
        "ion",
        "ions",
        "local",
        "made",
        "paper",
        "papers",
        "report",
        "reports",
        "sodium",
        "status",
        "that",
        "the",
        "this",
        "what",
        "which",
        "with",
    }
    return {
        word
        for word in _normalize_for_match(value).split()
        if len(word) > 2 and word not in stopwords
    }


def _quoted_phrases(query: str) -> list[str]:
    phrases: list[str] = []
    for match in re.findall(r'"([^"]{8,})"|“([^”]{8,})”|\'([^\']{8,})\'', query):
        for phrase in match:
            if phrase and phrase.strip():
                phrases.append(phrase.strip())
    return phrases


def _retrieved_text(retrieved: RetrievedContext) -> str:
    parts: list[str] = []
    for document in retrieved.documents:
        parts.append(str(document.page_content or ""))
        metadata = getattr(document, "metadata", None)
        if isinstance(metadata, dict) and metadata:
            parts.append(json.dumps(metadata, ensure_ascii=False, default=str))
    for citation in retrieved.citations:
        try:
            parts.append(json.dumps(citation.model_dump(mode="json"), ensure_ascii=False, default=str))
        except AttributeError:
            parts.append(str(citation))
    if retrieved.graph_rag is not None:
        parts.extend(retrieved.graph_rag.entities)
        parts.extend(retrieved.graph_rag.community_summaries)
        parts.append(retrieved.graph_rag.graph_context)
    return "\n".join(part for part in parts if part)


def _is_strict_query(query: str) -> bool:
    normalized = _normalize_for_match(query)
    if not normalized:
        return False
    if _quoted_phrases(query):
        return True
    if re.search(r"\b20\d{2}\b", normalized) and any(
        pattern in normalized for pattern in _EXTERNAL_OR_TEMPORAL_PATTERNS
    ):
        return True
    return any(pattern in normalized for pattern in (*_FICTIONAL_OR_UNSUPPORTED_PATTERNS, *_STRICT_QUERY_PATTERNS))


def _phrase_is_covered(phrase: str, evidence_text: str) -> bool:
    normalized_phrase = _normalize_for_match(phrase)
    normalized_evidence = _normalize_for_match(evidence_text)
    if not normalized_phrase:
        return True
    if normalized_phrase in normalized_evidence:
        return True

    phrase_words = _significant_words(phrase)
    if not phrase_words:
        return True
    evidence_words = _significant_words(evidence_text)
    overlap = len(phrase_words & evidence_words) / len(phrase_words)
    return overlap >= 0.7


def _strict_local_evidence_sufficient(query: str, retrieved: RetrievedContext) -> bool:
    if not _is_strict_query(query):
        return True

    evidence_text = _retrieved_text(retrieved)
    normalized_query = _normalize_for_match(query)
    normalized_evidence = _normalize_for_match(evidence_text)

    if not normalized_evidence:
        return False

    for phrase in _quoted_phrases(query):
        if not _phrase_is_covered(phrase, evidence_text):
            return False

    suspicious_terms = [
        pattern
        for pattern in _FICTIONAL_OR_UNSUPPORTED_PATTERNS
        if pattern in normalized_query and pattern not in {"fictional", "fictitious", "non-existent", "nonexistent"}
    ]
    if suspicious_terms and not all(term in normalized_evidence for term in suspicious_terms):
        return False

    if any(pattern in normalized_query for pattern in _EXTERNAL_OR_TEMPORAL_PATTERNS):
        required_terms = [
            term
            for term in ("2026", "catl", "byd", "policy", "price", "commercialization", "deployment", "news")
            if term in normalized_query
        ]
        if required_terms and not all(term in normalized_evidence for term in required_terms):
            return False

    if "doi" in normalized_query and "doi" not in normalized_evidence:
        return False

    numbers = set(re.findall(r"\b\d+(?:\.\d+)?\b", normalized_query))
    exact_or_price_query = any(pattern in normalized_query for pattern in ("exact", "price", "usd", "kilogram"))
    if exact_or_price_query and numbers:
        evidence_numbers = set(re.findall(r"\b\d+(?:\.\d+)?\b", normalized_evidence))
        return numbers.issubset(evidence_numbers)

    return True


def decide_evidence_policy(
    *,
    query: str = "",
    retrieved: RetrievedContext,
    settings: EvidencePolicySettings,
    mcp_observations: list[dict[str, Any]] | None = None,
) -> EvidencePolicyDecision:
    observations = list(mcp_observations or [])
    local_ok = _has_local_evidence(retrieved, min_documents=settings.min_local_evidence_docs)
    if local_ok and not _strict_local_evidence_sufficient(query, retrieved):
        local_ok = False
    if local_ok:
        return EvidencePolicyDecision(
            answer_mode=AnswerMode.LOCAL_GROUNDED,
            local_evidence_status="sufficient",
            external_evidence_status="skipped",
            should_run_mcp=False,
            should_call_llm=True,
            reason="local evidence sufficient",
        )

    external_ok = _has_external_evidence(observations, min_items=settings.min_external_evidence_items)
    if external_ok:
        return EvidencePolicyDecision(
            answer_mode=AnswerMode.EXTERNAL_GROUNDED,
            local_evidence_status="insufficient",
            external_evidence_status="sufficient",
            should_run_mcp=False,
            should_call_llm=True,
            reason="local evidence insufficient; external evidence sufficient",
        )

    can_try_mcp = (
        settings.no_evidence_policy is NoEvidencePolicy.EXTERNAL_FALLBACK
        and settings.mcp_enabled
        and settings.mcp_pre_answer_enabled
        and not observations
    )
    if can_try_mcp:
        return EvidencePolicyDecision(
            answer_mode=AnswerMode.REFUSE,
            local_evidence_status="insufficient",
            external_evidence_status="skipped",
            should_run_mcp=True,
            should_call_llm=False,
            reason="local evidence insufficient; pre-answer MCP fallback requested",
        )

    if settings.allow_ungrounded_answer and settings.no_evidence_policy is NoEvidencePolicy.ANSWER_WITH_WARNING:
        return EvidencePolicyDecision(
            answer_mode=AnswerMode.UNGROUNDED_WARNING,
            local_evidence_status="insufficient",
            external_evidence_status="insufficient" if observations else "skipped",
            should_run_mcp=False,
            should_call_llm=True,
            reason="ungrounded answer explicitly allowed",
        )

    return EvidencePolicyDecision(
        answer_mode=AnswerMode.REFUSE,
        local_evidence_status="insufficient",
        external_evidence_status="insufficient" if observations else "skipped",
        should_run_mcp=False,
        should_call_llm=False,
        reason="evidence insufficient and ungrounded answer disabled",
    )
