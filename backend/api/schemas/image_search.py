from __future__ import annotations

from pydantic import BaseModel, Field


class ImageSearchKeyValue(BaseModel):
    name: str
    value: str
    unit: str = ""


class ImageSearchResult(BaseModel):
    image_path: str | None = None
    caption: str = ""
    source_name: str | None = None
    section_label: str | None = None
    figure_id: str | None = None
    figure_group_id: str | None = None
    figure_group_caption: str | None = None
    image_label: str | None = None
    ocr_text: str = ""
    vlm_description: str = ""
    figure_type: str = ""
    vlm_key_values: list[ImageSearchKeyValue] = Field(default_factory=list)
    retrieval_score: float | None = None
