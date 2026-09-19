from __future__ import annotations

from langchain_core.documents import Document

_VISUAL_MODALITIES = {"figure", "figure_caption", "figure_group", "image"}


def is_visual_document(document: Document) -> bool:
    modality = str(document.metadata.get("modality", "")).lower()
    return modality in _VISUAL_MODALITIES


def summarize_figure_documents(documents: list[Document]) -> list[dict[str, str | None]]:
    summaries: list[dict[str, str | None]] = []

    for document in documents:
        if not is_visual_document(document):
            continue

        metadata = document.metadata
        summaries.append(
            {
                "figure_group_id": metadata.get("figure_group_id"),
                "figure_id": metadata.get("figure_id"),
                "panel_id": metadata.get("panel_id"),
                "panel_label": metadata.get("panel_label"),
                "source_name": metadata.get("source_name"),
                "section": metadata.get("section_label") or metadata.get("section"),
                "caption": metadata.get("figure_group_caption") or document.page_content[:220],
                "image_path": metadata.get("image_path"),
                "retrieval_channel": metadata.get("retrieval_channel"),
            }
        )

    return summaries


def _quote_header_value(value: object) -> str:
    text = str(value)
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def format_visual_evidence_block(document: Document, index: int = 1) -> str:
    metadata = document.metadata
    source = metadata.get("source_name", "unknown")
    page = metadata.get("page", "n/a")
    section = metadata.get("section_label") or metadata.get("section") or "root"
    retrieval_channel = metadata.get("retrieval_channel", "unknown")
    figure_id = metadata.get("figure_id", "")
    figure_group_id = metadata.get("figure_group_id", "")
    panel_id = metadata.get("panel_id", "")
    panel_label = metadata.get("panel_label", "")
    image_path = metadata.get("image_path", "")
    figure_group_caption = metadata.get("figure_group_caption", "")
    image_label = metadata.get("image_label", "")

    header = (
        f"[{index}] source_name={_quote_header_value(source)} page={page} "
        f"section={_quote_header_value(section)} retrieval_channel={retrieval_channel} "
        f"figure_id={figure_id} figure_group_id={figure_group_id} "
        f"panel_id={panel_id} panel_label={panel_label} "
        f"image_path={_quote_header_value(image_path)}"
    )

    detail_lines = [document.page_content]
    if figure_group_caption and figure_group_caption not in document.page_content:
        detail_lines.append(f"Shared caption: {figure_group_caption}")
    if image_label and image_label not in document.page_content:
        detail_lines.append(f"Panel note: {image_label}")

    return f"{header}\n" + "\n".join(detail_lines)
