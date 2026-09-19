from __future__ import annotations

from pydantic import BaseModel


class EvidenceRecord(BaseModel):
    source: str | None = None
    snippet: str = ""
