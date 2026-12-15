"""Evaluation exports, loaded only when their runtime is explicitly requested."""

from importlib import import_module
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .gateway import RagasEvalGateway
    from .runtime import EvalRuntimeState

__all__ = ["RagasEvalGateway", "EvalRuntimeState"]
_EXPORT_MODULES = {"RagasEvalGateway": ".gateway", "EvalRuntimeState": ".runtime"}


def __getattr__(name: str):
    module_name = _EXPORT_MODULES.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(module_name, __name__), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))
