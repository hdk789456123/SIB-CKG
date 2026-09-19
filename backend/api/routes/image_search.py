from __future__ import annotations

import io
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile

from backend.api.deps import get_image_search_service, get_settings
from backend.api.schemas.image_search import ImageSearchResult
from backend.application.image_search.service import ImageSearchService
from backend.config.settings import AppSettings

router = APIRouter(prefix="/image", tags=["image_search"])
_READ_CHUNK_SIZE = 1024 * 1024
_ALLOWED_EXTENSIONS_BY_CONTENT_TYPE = {
    "image/png": {".png"},
    "image/jpeg": {".jpg", ".jpeg"},
    "image/webp": {".webp"},
    "image/gif": {".gif"},
}
_CONTENT_TYPES_BY_PIL_FORMAT = {
    "PNG": {"image/png"},
    "JPEG": {"image/jpeg"},
    "WEBP": {"image/webp"},
    "GIF": {"image/gif"},
}


def _as_mapping(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump()
    return value


async def _read_limited_upload(file: UploadFile, *, max_bytes: int) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(_READ_CHUNK_SIZE)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(status_code=413, detail="上传图片超过大小限制")
        chunks.append(chunk)
    return b"".join(chunks)


def _validate_upload_content_type(file: UploadFile, settings: AppSettings) -> None:
    content_type = (file.content_type or "").split(";", 1)[0].strip().lower()
    if content_type not in settings.resolve_image_upload_allowed_types():
        raise HTTPException(status_code=415, detail="仅支持 PNG/JPEG/WebP/GIF 图片上传")


def _validate_upload_extension(file: UploadFile) -> None:
    content_type = (file.content_type or "").split(";", 1)[0].strip().lower()
    filename = file.filename or ""
    extension = f".{filename.rsplit('.', 1)[1].lower()}" if "." in filename else ""
    if extension not in _ALLOWED_EXTENSIONS_BY_CONTENT_TYPE.get(content_type, set()):
        raise HTTPException(status_code=415, detail="仅支持 PNG/JPEG/WebP/GIF 图片上传")


def _validate_image_bytes(file_bytes: bytes, *, declared_content_type: str) -> None:
    if not file_bytes:
        raise HTTPException(status_code=400, detail="上传文件不是有效图片")
    try:
        from PIL import Image, UnidentifiedImageError

        with Image.open(io.BytesIO(file_bytes)) as image:
            detected_content_types = _CONTENT_TYPES_BY_PIL_FORMAT.get(str(image.format).upper(), set())
            if declared_content_type not in detected_content_types:
                raise HTTPException(status_code=400, detail="上传图片类型与文件内容不匹配")
            image.verify()
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise HTTPException(status_code=400, detail="上传文件不是有效图片") from exc


@router.post("/search", response_model=list[ImageSearchResult])
async def search_image(
    file: Annotated[UploadFile, File(...)],
    service: Annotated[ImageSearchService, Depends(get_image_search_service)],
    settings: Annotated[AppSettings, Depends(get_settings)],
    top_k: int = Query(default=5, ge=1, le=20),
) -> list[ImageSearchResult]:
    try:
        _validate_upload_content_type(file, settings)
        _validate_upload_extension(file)
        file_bytes = await _read_limited_upload(file, max_bytes=settings.image_upload_max_bytes)
        declared_content_type = (file.content_type or "").split(";", 1)[0].strip().lower()
        _validate_image_bytes(file_bytes, declared_content_type=declared_content_type)
        payload = service.search(
            file_bytes=file_bytes,
            filename=file.filename or "upload",
            top_k=top_k,
        )
        return [ImageSearchResult.model_validate(_as_mapping(item)) for item in payload]
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        if str(exc) == "多模态检索未启用，请设置 MULTIMODAL_ENABLED=true":
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        raise
