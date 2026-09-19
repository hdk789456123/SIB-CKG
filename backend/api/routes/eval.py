from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from backend.api.deps import get_eval_service
from backend.api.schemas.eval import (
    EvalReportResponse,
    EvalStartRequest,
    EvalStartResponse,
    EvalStatusResponse,
)
from backend.application.eval.service import EvalService
from backend.domain.evaluation import EvalReport

router = APIRouter(prefix="/eval", tags=["eval"])

_RUNNING_ERROR = "评测正在运行中，请稍后查询 /eval/ragas/status"
_MISSING_REPORT_ERROR = "暂无评测报告，请先 POST /eval/ragas 触发评测"


@router.post("/ragas", response_model=EvalStartResponse)
def start_ragas_eval(
    request: EvalStartRequest,
    background_tasks: BackgroundTasks,
    service: Annotated[EvalService, Depends(get_eval_service)],
) -> EvalStartResponse:
    try:
        payload = service.start(mode=request.mode, use_llm=request.use_llm)
    except RuntimeError as exc:
        if str(exc) == _RUNNING_ERROR:
            raise HTTPException(status_code=409, detail=_RUNNING_ERROR) from exc
        raise

    background_tasks.add_task(
        service.run_blocking_for_test,
        mode=request.mode,
        use_llm=request.use_llm,
    )
    return EvalStartResponse.model_validate(payload)


@router.get("/ragas/status", response_model=EvalStatusResponse)
def get_ragas_eval_status(
    service: Annotated[EvalService, Depends(get_eval_service)],
) -> EvalStatusResponse:
    return EvalStatusResponse.model_validate(service.status())


@router.get("/ragas/report", response_model=EvalReportResponse)
def get_ragas_eval_report(
    service: Annotated[EvalService, Depends(get_eval_service)],
) -> EvalReportResponse:
    try:
        payload = service.report()
    except KeyError as exc:
        message = exc.args[0] if exc.args else _MISSING_REPORT_ERROR
        if message == _MISSING_REPORT_ERROR:
            raise HTTPException(status_code=404, detail=message) from exc
        raise

    if isinstance(payload, EvalReport):
        return EvalReportResponse.model_validate(payload.model_dump(mode="python"))
    return EvalReportResponse.model_validate(payload)
