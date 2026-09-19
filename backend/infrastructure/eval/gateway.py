from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.config.settings import AppSettings
from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings
from backend.workflows.research.graph import ResearchWorkflow

from .loader import load_benchmark_records
from .runner import run_ragas_benchmark
from .serializer import serialize_ragas_summary


class RagasEvalGateway:
    def __init__(
        self,
        settings: AppSettings,
        runtime: RetrievalRuntimeSettings,
        workflow: ResearchWorkflow,
    ) -> None:
        self._settings = settings
        self._runtime = runtime
        self._workflow = workflow

    def _benchmark_path(self) -> Path:
        return self._settings.project_root / 'data/benchmark/qa_benchmark.jsonl'

    def run(self, *, mode: str | None, use_llm: bool | None) -> dict[str, Any]:
        records = load_benchmark_records(self._benchmark_path())
        summary = run_ragas_benchmark(
            records=records,
            workflow=self._workflow,
            runtime=self._runtime,
            mode=mode,
            use_llm=use_llm,
        )
        return serialize_ragas_summary(summary)
