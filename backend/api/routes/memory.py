from __future__ import annotations

import logging
from typing import Annotated, Any, NoReturn

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.api.deps import get_memory_service, get_settings
from backend.api.schemas.memory import (
    ClearMemoriesResponse,
    DeleteMemoryResponse,
    MemoryListResponse,
    MemorySessionStatusResponse,
    SaveMemoryRequest,
    SaveMemoryResponse,
)
from backend.api.security import public_error_message
from backend.application.memory.service import MemoryService
from backend.config.settings import AppSettings

router = APIRouter(prefix="/memory", tags=["memory"])
logger = logging.getLogger(__name__)


def _as_mapping(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump()
    return value


def _raise_memory_unavailable(exc: RuntimeError, settings: AppSettings) -> NoReturn:
    logger.exception("Memory route failed")
    raise HTTPException(
        status_code=503,
        detail=public_error_message(exc, expose_error_details=settings.expose_error_details),
    ) from exc


@router.get("", response_model=MemoryListResponse)
def list_memories(
    service: Annotated[MemoryService, Depends(get_memory_service)],
    settings: Annotated[AppSettings, Depends(get_settings)],
    user_id: str = Query(...),
    limit: int = Query(default=20, ge=1, le=100),
) -> MemoryListResponse:
    try:
        payload = _as_mapping(service.list_memories(user_id=user_id, limit=limit))
        return MemoryListResponse.model_validate(payload)
    except RuntimeError as exc:
        _raise_memory_unavailable(exc, settings)


@router.post("", response_model=SaveMemoryResponse)
def save_memory(
    request: SaveMemoryRequest,
    service: Annotated[MemoryService, Depends(get_memory_service)],
    settings: Annotated[AppSettings, Depends(get_settings)],
) -> SaveMemoryResponse:
    try:
        payload = _as_mapping(service.save_memory(**request.model_dump()))
        return SaveMemoryResponse.model_validate(payload)
    except RuntimeError as exc:
        _raise_memory_unavailable(exc, settings)


@router.delete("/{memory_id}", response_model=DeleteMemoryResponse)
def delete_memory(
    memory_id: int,
    service: Annotated[MemoryService, Depends(get_memory_service)],
    settings: Annotated[AppSettings, Depends(get_settings)],
    user_id: str = Query(...),
) -> DeleteMemoryResponse:
    try:
        payload = _as_mapping(service.delete_memory(memory_id=memory_id, user_id=user_id))
        return DeleteMemoryResponse.model_validate(payload)
    except KeyError as exc:
        message = exc.args[0] if exc.args else "记忆条目不存在或无权限删除"
        raise HTTPException(status_code=404, detail=str(message)) from exc
    except RuntimeError as exc:
        _raise_memory_unavailable(exc, settings)


@router.delete("", response_model=ClearMemoriesResponse)
def clear_memories(
    service: Annotated[MemoryService, Depends(get_memory_service)],
    settings: Annotated[AppSettings, Depends(get_settings)],
    user_id: str = Query(...),
) -> ClearMemoriesResponse:
    try:
        payload = _as_mapping(service.clear_memories(user_id=user_id))
        return ClearMemoriesResponse.model_validate(payload)
    except RuntimeError as exc:
        _raise_memory_unavailable(exc, settings)


@router.get("/session/status", response_model=MemorySessionStatusResponse)
def session_status(
    service: Annotated[MemoryService, Depends(get_memory_service)],
) -> MemorySessionStatusResponse:
    return MemorySessionStatusResponse.model_validate(_as_mapping(service.session_status()))
