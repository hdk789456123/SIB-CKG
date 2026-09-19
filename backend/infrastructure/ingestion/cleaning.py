from __future__ import annotations

import re
from collections.abc import Iterable

from langchain_core.documents import Document

REFERENCE_HEADING_PATTERN = re.compile(
    r"^\s*(references|bibliography|acknowledg(e)?ments?)\s*$",
    re.IGNORECASE | re.MULTILINE,
)
PAGE_NUMBER_PATTERN = re.compile(r"^\s*\d+\s*$", re.MULTILINE)

# 更精准：只匹配行首出现的 doi:/www./journal 前缀，且整行长度有限（典型页眉/脚格式）
# 原始 "article" 关键词删除，避免误删正文句子
HEADER_FOOTER_PATTERN = re.compile(
    r"^[ \t]*(https?://\S+|www\.\S+|doi:\s*10\.\S+|©\s*\d{4}|copyright\s+\d{4}).*$",
    re.IGNORECASE | re.MULTILINE,
)
MULTISPACE_PATTERN = re.compile(r"[ \t]{2,}")


def strip_reference_tail(text: str) -> str:
    match = REFERENCE_HEADING_PATTERN.search(text)
    if match:
        return text[: match.start()].strip()
    return text


def clean_text(text: str) -> str:
    text = strip_reference_tail(text)
    text = PAGE_NUMBER_PATTERN.sub("", text)
    text = HEADER_FOOTER_PATTERN.sub("", text)
    text = MULTISPACE_PATTERN.sub(" ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def infer_section_label(text: str) -> str:
    lowered = text.lower()
    if any(token in lowered for token in ("abstract", "we investigate", "this work")):
        return "abstract_or_intro"
    if any(token in lowered for token in ("experimental", "synthesis", "prepared by", "electrode was")):
        return "methods"
    if any(token in lowered for token in ("result", "discussion", "capacity", "cycle", "rate capability")):
        return "results"
    if any(token in lowered for token in ("conclusion", "in summary", "in this study")):
        return "conclusion"
    return "body"


def clean_documents(documents: Iterable[Document]) -> list[Document]:
    cleaned: list[Document] = []
    for document in documents:
        content = clean_text(document.page_content)
        if not content:
            continue
        metadata = dict(document.metadata)
        metadata["section_label"] = infer_section_label(content)
        cleaned.append(Document(page_content=content, metadata=metadata))
    return cleaned
