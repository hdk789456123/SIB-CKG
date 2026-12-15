from __future__ import annotations

import importlib
import sys
from types import SimpleNamespace

import pytest


def _module():
    try:
        return importlib.import_module("backend.infrastructure.retrieval.graph_entity_linking")
    except ModuleNotFoundError:
        pytest.fail("local graph entity embedder factory is missing")


@pytest.mark.parametrize("path", [None, "BAAI/bge-m3", "https://example.test/model", "hf://model", "missing"])
def test_model_factory_rejects_remote_or_missing_paths_without_loading(path, monkeypatch) -> None:
    module = _module()
    monkeypatch.setitem(sys.modules, "sentence_transformers", SimpleNamespace(
        SentenceTransformer=lambda *a, **k: pytest.fail("model loader must not be called"),
    ))
    assert module.build_local_graph_embedder(path) is None


def test_local_factory_is_lazy_cpu_and_network_disabled(tmp_path, monkeypatch) -> None:
    module = _module()
    module._load_local_model.cache_clear()
    calls = []

    class Model:
        def encode(self, texts, **kwargs):
            calls.append(("encode", list(texts), kwargs))
            return [[1.0, 0.0] for _ in texts]

    def loader(path, **kwargs):
        calls.append(("load", path, kwargs))
        return Model()

    monkeypatch.setitem(sys.modules, "sentence_transformers", SimpleNamespace(SentenceTransformer=loader))
    embed = module.build_local_graph_embedder(tmp_path)
    assert callable(embed) and calls == []
    assert embed(["material"]) == [[1.0, 0.0]]
    assert calls[0][1] == str(tmp_path.resolve())
    assert calls[0][2] == {"device": "cpu", "local_files_only": True, "trust_remote_code": False}
    assert calls[1][2]["device"] == "cpu"
    assert calls[1][2]["show_progress_bar"] is False
    embed(["second query"])
    assert sum(call[0] == "load" for call in calls) == 1
    assert module._load_local_model.cache_info().maxsize == 2
    module._load_local_model.cache_clear()
