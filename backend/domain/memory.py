from __future__ import annotations

from pydantic import BaseModel, Field


class MemoryItem(BaseModel):
    id: int | None = None
    memory_type: str = "fact"
    content: str = Field(..., min_length=1)
    source_query: str = ""
    importance: float = 1.0
    created_at: str | None = None


class MemoryRecord(MemoryItem):
    user_id: str = Field(..., min_length=1)


class MemoryList(BaseModel):
    user_id: str
    total: int
    memories: list[MemoryItem]


class MemorySaveResult(BaseModel):
    ok: bool
    message: str


class MemoryDeleteResult(BaseModel):
    ok: bool
    deleted_id: int


class MemoryClearResult(BaseModel):
    ok: bool
    deleted_count: int


class MemorySessionStatus(BaseModel):
    enabled: bool
    checkpointer: bool
    message: str
