from __future__ import annotations

from pydantic import BaseModel, Field


class GraphNode(BaseModel):
    id: str
    label: str
    type: str
    color: str
    degree: int = 0


class GraphLink(BaseModel):
    source: str
    target: str
    relation: str = ""


class GraphDataResponse(BaseModel):
    nodes: list[GraphNode] = Field(default_factory=list)
    links: list[GraphLink] = Field(default_factory=list)

