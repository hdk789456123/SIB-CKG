from __future__ import annotations

from typing import cast

from fastapi import Request

from backend.application.eval.service import EvalService
from backend.application.export.service import ExportService
from backend.application.graph.service import GraphService
from backend.application.image_search.service import ImageSearchService
from backend.application.memory.service import MemoryService
from backend.application.research_chat.service import ResearchChatService
from backend.application.tasks.service import TasksService
from backend.config.containers import Container
from backend.config.settings import AppSettings
from backend.workflows.research.graph import ResearchWorkflow


def get_container(request: Request) -> Container:
    return cast(Container, request.app.state.container)


def get_settings(request: Request) -> AppSettings:
    return get_container(request).settings


def get_research_workflow(request: Request) -> ResearchWorkflow:
    """Return the primary phase-2 research workflow used by /chat and /chat/stream."""

    return get_container(request).research_workflow


def get_research_chat_service(request: Request) -> ResearchChatService:
    """Build the frontend-facing chat service from the phase-2 workflow."""

    return get_container(request).build_research_chat_service()


def get_memory_service(request: Request) -> MemoryService:
    """Return the frontend-facing memory service used by /memory routes."""

    return get_container(request).memory_service


def get_graph_service(request: Request) -> GraphService:
    """Return the frontend-facing graph service used by /graph routes."""

    return get_container(request).graph_service


def get_image_search_service(request: Request) -> ImageSearchService:
    """Return the frontend-facing image search service used by /image/search."""

    return get_container(request).image_search_service


def get_eval_service(request: Request) -> EvalService:
    """Return the frontend-facing eval service used by /eval/ragas routes."""

    return get_container(request).eval_service


def get_export_service(request: Request) -> ExportService:
    """Return the frontend-facing export service used by /export routes."""

    return get_container(request).export_service


def get_tasks_service(request: Request) -> TasksService:
    """Return the frontend-facing tasks compat service used by /tasks/run."""

    return get_container(request).tasks_service
