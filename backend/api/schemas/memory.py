from __future__ import annotations

from pydantic import BaseModel, Field


class MemoryItemSchema(BaseModel):
    id: int | None = None
    memory_type: str = "fact"
    content: str
    source_query: str = ""
    importance: float = 1.0
    created_at: str | None = None


class MemoryListResponse(BaseModel):
    user_id: str
    total: int
    memories: list[MemoryItemSchema] = Field(default_factory=list)


class SaveMemoryRequest(BaseModel):
    user_id: str = Field(..., min_length=1)
    content: str = Field(..., min_length=1)
    source_query: str = ""
    memory_type: str = "fact"
    importance: float = Field(default=1.0, ge=0.0, le=10.0)


class SaveMemoryResponse(BaseModel):
    ok: bool
    message: str


class DeleteMemoryResponse(BaseModel):
    ok: bool
    deleted_id: int


class ClearMemoriesResponse(BaseModel):
    ok: bool
    deleted_count: int


class MemorySessionStatusResponse(BaseModel):
    enabled: bool
    checkpointer: bool
    message: str
