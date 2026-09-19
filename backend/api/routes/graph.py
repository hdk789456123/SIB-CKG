from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from backend.api.deps import get_graph_service
from backend.api.schemas.graph import GraphDataResponse
from backend.application.graph.service import GraphService
from backend.domain.graph import GraphData

router = APIRouter(prefix="/graph", tags=["knowledge_graph"])


@router.get("/data", response_model=GraphDataResponse)
def get_graph_data(
    service: Annotated[GraphService, Depends(get_graph_service)],
    refresh: bool = Query(default=False),
) -> GraphDataResponse:
    payload = service.get_graph_data(refresh=refresh)
    if isinstance(payload, GraphData):
        return GraphDataResponse.model_validate(payload.model_dump(mode="python"))
    return GraphDataResponse.model_validate(payload)


@router.get("/export")
def export_graph(
    service: Annotated[GraphService, Depends(get_graph_service)],
) -> Response:
    xml_content = service.export_graphml()
    return Response(
        content=xml_content,
        media_type="application/xml",
        headers={"Content-Disposition": "attachment; filename=knowledge_graph.graphml"},
    )

