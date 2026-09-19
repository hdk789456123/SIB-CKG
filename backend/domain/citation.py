from __future__ import annotations

from pydantic import BaseModel


class Citation(BaseModel):
    source_name: str | None = None
    display_name: str | None = None
    source_title: str | None = None
    original_source_name: str | None = None
    page: int | str | None = None
    section: str | None = None
    modality: str | None = None
    table_id: str | None = None
    figure_id: str | None = None
    figure_group_id: str | None = None
    panel_label: str | None = None
    panel_id: str | None = None
    image_path: str | None = None
