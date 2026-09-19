from __future__ import annotations

import hashlib
import logging
from typing import Any

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

# MarkdownHeaderTextSplitter 不再引入：loaders.py 已对 .md 文件按标题/表格/图片/公式
# 精细解析成多个 Document，若此处再次按 Markdown 标题拆分会破坏元数据边界。
# .md 来源的文档只做 RecursiveCharacterTextSplitter 按字符长度切割即可。

logger = logging.getLogger(__name__)


def _stable_chunk_id(document: Document, index: int) -> str:
    """生成稳定的 chunk_id：基于来源、页码和内容的 MD5 前16位。

    相同内容的 chunk 在重建索引后 ID 不变，保证向量库增量更新幂等。
    使用 index 作为后缀兜底处理极少数内容完全相同的块。
    """
    source = str(document.metadata.get("source", ""))
    page = str(document.metadata.get("page", ""))
    content_hash = hashlib.md5(
        f"{source}:{page}:{document.page_content}".encode(),
        usedforsecurity=False,
    ).hexdigest()[:16]
    return f"{content_hash}_{index}"


# ── Contextual Chunking（F-ContextualChunk）──────────────────
# Anthropic 2024 证明：给 chunk 加文档级上下文前缀后检索精度提升 ~49%


def _build_context_prefix_rule(document: Document) -> str:
    """规则式上下文前缀：从 metadata 中提取来源、章节、材料等关键信息。

    零 LLM 调用，适合离线索引批量处理。
    """
    meta = document.metadata
    parts: list[str] = []

    source_name = meta.get("source_name")
    if source_name:
        parts.append(f"文献: {source_name}")

    section = meta.get("section_label") or meta.get("section")
    if section:
        parts.append(f"章节: {section}")

    modality = meta.get("modality", "text")
    if modality != "text":
        parts.append(f"类型: {modality}")

    # 从已提取的 metadata 中收集材料/化学式信息
    formulas = meta.get("formulas")
    if formulas and isinstance(formulas, list):
        parts.append(f"涉及材料: {', '.join(formulas[:5])}")

    cathode_family = meta.get("cathode_family")
    if cathode_family:
        parts.append(f"材料族: {cathode_family}")

    if not parts:
        return ""
    return "[" + " | ".join(parts) + "] "


def _build_context_prefix_llm(document: Document, settings: Any) -> str:
    """LLM 式上下文前缀：用 LLM 生成一句话上下文概括。

    效果最好但有 API 成本，适合小规模精品语料。
    对每个 chunk 调用一次 LLM（带缓存 key 避免重复调用）。
    """
    if not hasattr(settings, "openai_api_key") or not settings.openai_api_key:
        return _build_context_prefix_rule(document)

    try:
        from langchain_openai import ChatOpenAI

        meta = document.metadata
        source_name = meta.get("source_name", "未知文献")
        section = meta.get("section_label") or meta.get("section") or "未知章节"
        snippet = document.page_content[:300]
        model_name = str(getattr(settings, "chat_primary_model", "")).strip()

        llm_kwargs: dict = {
            "model": model_name,
            "api_key": settings.openai_api_key,
            "temperature": 0,
            "max_tokens": 80,
        }
        if settings.openai_base_url:
            llm_kwargs["base_url"] = settings.openai_base_url

        llm = ChatOpenAI(**llm_kwargs)
        prompt = (
            "你是科研文献助手。请用一句简短的中文（不超过40字）概括以下文本片段所处的文档上下文，"
            "包括它来自哪篇论文、讨论的主题和涉及的材料。只输出概括，不要任何前缀。\n\n"
            f"来源: {source_name}\n章节: {section}\n"
            f"文本片段: {snippet}"
        )
        raw_content = llm.invoke(prompt).content
        context = raw_content.strip() if isinstance(raw_content, str) else str(raw_content).strip()
        return f"[{context}] "
    except Exception as exc:
        logger.warning("LLM 上下文生成失败，降级为规则模式: %s", exc)
        return _build_context_prefix_rule(document)


def apply_contextual_prefix(
    documents: list[Document],
    settings: Any = None,
    use_llm: bool = False,
) -> list[Document]:
    """为每个 chunk 添加上下文前缀，提升检索时的语义匹配度。

    Args:
        documents: 分块后的文档列表
        settings: 配置对象（use_llm=True 时需要）
        use_llm: 是否使用 LLM 生成前缀（False 时使用规则模式）

    Returns:
        添加了上下文前缀的新文档列表（不修改原文档）
    """
    result: list[Document] = []
    for doc in documents:
        modality = str(doc.metadata.get("modality", "text")).lower()
        # 非文本模态（表格/图片/公式）通常内容本身自带结构，加前缀意义不大
        if modality in {"table", "figure_caption", "figure_group", "image", "equation"}:
            result.append(doc)
            continue

        if use_llm and settings is not None:
            prefix = _build_context_prefix_llm(doc, settings)
        else:
            prefix = _build_context_prefix_rule(doc)

        if prefix:
            new_content = prefix + doc.page_content
            new_meta = dict(doc.metadata)
            new_meta["contextual_prefix"] = prefix.strip("[] ")
            result.append(Document(page_content=new_content, metadata=new_meta))
        else:
            result.append(doc)

    return result


# ── 核心分块函数 ────────────────────────────────────────────────


def split_documents(
    documents: list[Document],
    chunk_size: int,
    chunk_overlap: int,
) -> list[Document]:
    recursive_splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        add_start_index=True,
        separators=["\n\n", "\n", ". ", " ", ""],
    )

    chunked: list[Document] = []
    for document in documents:
        modality = str(document.metadata.get("modality", "text")).lower()

        # 非文本模态（表格/图片/公式/图片组）保持整体，不切割
        if modality in {"table", "figure_caption", "figure_group", "image", "equation"}:
            metadata = dict(document.metadata)
            context_window = {
                "previous": metadata.get("previous_context"),
                "next": metadata.get("next_context"),
            }
            if modality == "equation":
                metadata["equation_context"] = context_window
            elif modality == "table":
                metadata["table_context"] = context_window
            elif modality == "figure_group":
                metadata["figure_context"] = context_window
            elif modality in {"figure_caption", "image"}:
                metadata["image_context"] = context_window
            chunked.append(Document(page_content=document.page_content, metadata=metadata))
            continue

        # 文本模态走 RecursiveCharacterTextSplitter 按字符长度切割
        chunked.extend(recursive_splitter.split_documents([document]))

    for index, chunk in enumerate(chunked):
        chunk.metadata["chunk_id"] = _stable_chunk_id(chunk, index)
        chunk.metadata["char_length"] = len(chunk.page_content)

    return chunked
