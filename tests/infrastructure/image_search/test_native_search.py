from __future__ import annotations

import sys
from types import SimpleNamespace

import numpy as np
import pytest

from backend.infrastructure.image_search.native_search import (
    ImageEncoder,
    _feature_output_to_array,
    _normalize_feature_vector,
)


def test_image_encoder_uses_chinese_clip_components_for_chinese_clip_models(monkeypatch) -> None:
    calls: dict[str, object] = {}

    class FakeTorch:
        @staticmethod
        def no_grad():
            class _Ctx:
                def __enter__(self):
                    return None

                def __exit__(self, exc_type, exc, tb):
                    return False

            return _Ctx()

    class FakeChineseModel:
        @classmethod
        def from_pretrained(cls, model_name: str):
            calls["model_name"] = model_name
            calls["model_cls"] = cls.__name__
            return SimpleNamespace(eval=lambda: calls.setdefault("eval_called", True))

    class FakeChineseProcessor:
        @classmethod
        def from_pretrained(cls, model_name: str):
            calls["processor_name"] = model_name
            calls["processor_cls"] = cls.__name__
            return object()

    class FakeClipModel:
        @classmethod
        def from_pretrained(cls, model_name: str):
            raise AssertionError("plain CLIPModel should not be used for chinese-clip models")

    class FakeClipProcessor:
        @classmethod
        def from_pretrained(cls, model_name: str):
            raise AssertionError("plain CLIPProcessor should not be used for chinese-clip models")

    fake_transformers = SimpleNamespace(
        ChineseCLIPModel=FakeChineseModel,
        ChineseCLIPProcessor=FakeChineseProcessor,
        CLIPModel=FakeClipModel,
        CLIPProcessor=FakeClipProcessor,
    )
    fake_pil_image = SimpleNamespace()
    fake_pil = SimpleNamespace(Image=fake_pil_image)

    monkeypatch.setitem(sys.modules, "torch", FakeTorch)
    monkeypatch.setitem(sys.modules, "transformers", fake_transformers)
    monkeypatch.setitem(sys.modules, "PIL", fake_pil)
    monkeypatch.setitem(sys.modules, "PIL.Image", fake_pil_image)

    encoder = ImageEncoder("OFA-Sys/chinese-clip-vit-base-patch16")

    encoder._lazy_init()

    assert calls == {
        "model_name": "OFA-Sys/chinese-clip-vit-base-patch16",
        "model_cls": "FakeChineseModel",
        "processor_name": "OFA-Sys/chinese-clip-vit-base-patch16",
        "processor_cls": "FakeChineseProcessor",
        "eval_called": True,
    }


def test_image_encoder_uses_plain_clip_components_without_requiring_chinese_clip(monkeypatch) -> None:
    calls: dict[str, object] = {}

    class FakeTorch:
        @staticmethod
        def no_grad():
            class _Ctx:
                def __enter__(self):
                    return None

                def __exit__(self, exc_type, exc, tb):
                    return False

            return _Ctx()

    class FakeClipModel:
        @classmethod
        def from_pretrained(cls, model_name: str):
            calls["model_name"] = model_name
            calls["model_cls"] = cls.__name__
            return SimpleNamespace(eval=lambda: calls.setdefault("eval_called", True))

    class FakeClipProcessor:
        @classmethod
        def from_pretrained(cls, model_name: str):
            calls["processor_name"] = model_name
            calls["processor_cls"] = cls.__name__
            return object()

    fake_transformers = SimpleNamespace(
        CLIPModel=FakeClipModel,
        CLIPProcessor=FakeClipProcessor,
    )
    fake_pil_image = SimpleNamespace()
    fake_pil = SimpleNamespace(Image=fake_pil_image)

    monkeypatch.setitem(sys.modules, "torch", FakeTorch)
    monkeypatch.setitem(sys.modules, "transformers", fake_transformers)
    monkeypatch.setitem(sys.modules, "PIL", fake_pil)
    monkeypatch.setitem(sys.modules, "PIL.Image", fake_pil_image)

    encoder = ImageEncoder("openai/clip-vit-base-patch32")

    encoder._lazy_init()

    assert calls == {
        "model_name": "openai/clip-vit-base-patch32",
        "model_cls": "FakeClipModel",
        "processor_name": "openai/clip-vit-base-patch32",
        "processor_cls": "FakeClipProcessor",
        "eval_called": True,
    }


def test_normalize_feature_vector_flattens_chinese_clip_extra_dimension() -> None:
    vector = _normalize_feature_vector(np.array([[[3.0, 4.0]]], dtype=np.float32))

    assert vector == pytest.approx([0.6, 0.8])


def test_feature_output_to_array_uses_pooler_output_for_chinese_clip_model_outputs() -> None:
    class FakeTensor:
        def __init__(self, array: np.ndarray) -> None:
            self.array = array

        def cpu(self):
            return self

        def numpy(self) -> np.ndarray:
            return self.array

        def __bool__(self) -> bool:
            raise RuntimeError("tensor truth value is ambiguous")

    output = SimpleNamespace(
        last_hidden_state=FakeTensor(np.ones((1, 197, 768), dtype=np.float32)),
        pooler_output=FakeTensor(np.array([[3.0, 4.0]], dtype=np.float32)),
    )

    array = _feature_output_to_array(output)

    assert array.tolist() == [[3.0, 4.0]]
