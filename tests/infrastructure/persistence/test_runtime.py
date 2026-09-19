from __future__ import annotations

from backend.config.settings import AppSettings
from backend.domain.chat import ChatPlan, ResearchAnswer, TaskType
from backend.domain.memory import MemoryRecord
from backend.domain.trust import TrustReport
from backend.infrastructure.persistence.runtime import PersistentMemoryRuntime


class FakeRepository:
    def __init__(self) -> None:
        self.saved: list[MemoryRecord] = []

    def list_for_user(self, user_id: str, limit: int) -> list[MemoryRecord]:
        return [
            MemoryRecord(
                id=1,
                user_id=user_id,
                memory_type="fact",
                content="Keep cathodes dry.",
                source_query="storage",
                importance=0.7,
                created_at="2026-04-22T10:00:00",
            )
        ]

    def save(self, record: MemoryRecord) -> None:
        self.saved.append(record)


class FakeCheckpointerFactory:
    def build(self):
        return object()


def _answer() -> ResearchAnswer:
    return ResearchAnswer(
        task_type=TaskType.FACT_QA,
        plan=ChatPlan(
            sub_tasks=["检索"],
            retrieval_focus=["text"],
            expected_output_format="answer",
        ),
        result={
            "answer": (
                "Keep sodium layered oxides dry and sealed to reduce moisture-driven "
                "degradation over long storage windows."
            )
        },
        citations=[],
        traces=[],
    )


def _trust_report(*, supported: bool, confidence: float | None) -> TrustReport:
    return TrustReport(
        answer_supported=supported,
        evidence_overlap=0.8,
        unique_sources=2,
        recommendation="usable",
        confidence=confidence,
    )


def test_runtime_formats_prompt_context_and_saves_supported_answers() -> None:
    repository = FakeRepository()
    runtime = PersistentMemoryRuntime(
        AppSettings(memory_enabled=True),
        FakeCheckpointerFactory(),
        repository,
    )

    loaded = runtime.load_for_prompt(user_id="alice")
    runtime.remember_answer(
        user_id="alice",
        query="How should I store cathodes?",
        answer=_answer(),
        trust_report=_trust_report(supported=True, confidence=0.8),
    )

    assert "Keep cathodes dry." in loaded.prompt_text
    assert repository.saved[0].user_id == "alice"


def test_runtime_skips_memory_save_when_trust_report_is_missing() -> None:
    repository = FakeRepository()
    runtime = PersistentMemoryRuntime(
        AppSettings(memory_enabled=True),
        FakeCheckpointerFactory(),
        repository,
    )

    runtime.remember_answer(
        user_id="alice",
        query="How should I store cathodes?",
        answer=_answer(),
        trust_report=None,
    )

    assert repository.saved == []


def test_runtime_skips_memory_save_when_answer_not_supported() -> None:
    repository = FakeRepository()
    runtime = PersistentMemoryRuntime(
        AppSettings(memory_enabled=True),
        FakeCheckpointerFactory(),
        repository,
    )

    runtime.remember_answer(
        user_id="alice",
        query="How should I store cathodes?",
        answer=_answer(),
        trust_report=_trust_report(supported=False, confidence=0.9),
    )

    assert repository.saved == []


def test_runtime_skips_memory_save_when_confidence_is_too_low() -> None:
    repository = FakeRepository()
    runtime = PersistentMemoryRuntime(
        AppSettings(memory_enabled=True),
        FakeCheckpointerFactory(),
        repository,
    )

    runtime.remember_answer(
        user_id="alice",
        query="How should I store cathodes?",
        answer=_answer(),
        trust_report=_trust_report(supported=True, confidence=0.2),
    )

    assert repository.saved == []
