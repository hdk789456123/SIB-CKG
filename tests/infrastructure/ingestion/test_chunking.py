from __future__ import annotations

import sys
import types
from types import SimpleNamespace

from langchain_core.documents import Document

from backend.infrastructure.ingestion.chunking import apply_contextual_prefix, split_documents


def test_split_documents_preserves_multimodal_context_boundaries() -> None:
    docs = [
        Document(
            page_content="Equation: x+y=z",
            metadata={
                "modality": "equation",
                "previous_context": "The diffusion barrier is shown below.",
                "next_context": "This explains the electrochemical trend.",
            },
        ),
        Document(
            page_content="Table content: Material=NaFePO4; Capacity=120.",
            metadata={
                "modality": "table",
                "previous_context": "Table 1 compares sodium cathodes.",
                "next_context": "NaFePO4 is the best sample.",
            },
        ),
    ]

    chunks = split_documents(docs, chunk_size=80, chunk_overlap=10)

    equation_chunk = next(chunk for chunk in chunks if chunk.metadata.get("modality") == "equation")
    table_chunk = next(chunk for chunk in chunks if chunk.metadata.get("modality") == "table")

    assert equation_chunk.metadata["equation_context"]["previous"] == "The diffusion barrier is shown below."
    assert table_chunk.metadata["table_context"]["next"] == "NaFePO4 is the best sample."


def test_llm_contextual_prefix_uses_chat_primary_model(monkeypatch) -> None:
    observed: dict[str, object] = {}

    class FakeChatOpenAI:
        def __init__(self, **kwargs) -> None:
            observed.update(kwargs)

        def invoke(self, prompt: str):
            observed["prompt"] = prompt
            return SimpleNamespace(content="LLM 上下文")

    fake_module = types.ModuleType("langchain_openai")
    fake_module.ChatOpenAI = FakeChatOpenAI
    monkeypatch.setitem(sys.modules, "langchain_openai", fake_module)
    settings = SimpleNamespace(
        openai_api_key="key",
        openai_base_url="https://example.test/v1",
        chat_primary_model="gpt-test",
    )
    documents = [
        Document(
            page_content="NaFePO4 shows stable cycling.",
            metadata={"source_name": "paper.md", "section": "Results"},
        )
    ]

    prefixed = apply_contextual_prefix(documents, settings=settings, use_llm=True)

    assert observed["model"] == "gpt-test"
    assert observed["api_key"] == "key"
    assert observed["base_url"] == "https://example.test/v1"
    assert prefixed[0].page_content.startswith("[LLM 上下文] ")
