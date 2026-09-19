from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Protocol

from backend.domain.evaluation import EvalReport
from backend.infrastructure.eval.runtime import EvalRuntimeState

logger = logging.getLogger(__name__)
_EVAL_FAILURE_MESSAGE = "评测任务失败，请查看服务端日志"


class EvalGateway(Protocol):
    def run(self, *, mode: str | None, use_llm: bool | None) -> dict[str, Any]: ...


@dataclass(slots=True)
class EvalService:
    runtime: EvalRuntimeState
    gateway: EvalGateway

    def start(self, *, mode: str | None, use_llm: bool | None) -> dict[str, object]:
        if not self.runtime.try_start():
            raise RuntimeError("评测正在运行中，请稍后查询 /eval/ragas/status")
        return {
            "ok": True,
            "message": "RAGAS 评测已在后台启动",
            "status_url": "/eval/ragas/status",
            "report_url": "/eval/ragas/report",
        }

    def run_blocking_for_test(self, *, mode: str | None, use_llm: bool | None) -> None:
        try:
            report = EvalReport.model_validate(self.gateway.run(mode=mode, use_llm=use_llm))
            self.runtime.finish(report=report.model_dump(mode="python"))
        except Exception:
            logger.exception("RAGAS evaluation background task failed")
            self.runtime.fail(error=_EVAL_FAILURE_MESSAGE)

    def status(self) -> dict[str, str]:
        return self.runtime.status()

    def report(self) -> EvalReport:
        report = self.runtime.report()
        if report is None:
            raise KeyError("暂无评测报告，请先 POST /eval/ragas 触发评测")
        return EvalReport.model_validate(report)
