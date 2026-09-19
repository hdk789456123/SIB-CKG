from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from backend.api.deps import get_export_service
from backend.application.export.service import ExportService

router = APIRouter(prefix="/export", tags=["export"])


@router.get("/csv")
def export_csv(service: Annotated[ExportService, Depends(get_export_service)]):
    try:
        return StreamingResponse(
            service.export_csv(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=extraction_records.csv"},
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/jsonl")
def export_jsonl(service: Annotated[ExportService, Depends(get_export_service)]):
    try:
        return StreamingResponse(
            service.export_jsonl(),
            media_type="application/x-ndjson",
            headers={"Content-Disposition": "attachment; filename=extraction_records.jsonl"},
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
