"""Public ingestion helpers, loaded only when explicitly requested.

Importing text-only corpus/extraction modules must not import the optional splitter's
transformer and Torch dependencies. The original package-level helper API is preserved.
"""

from importlib import import_module

_EXPORT_MODULES = {
    "apply_contextual_prefix": ".chunking",
    "split_documents": ".chunking",
    "clean_documents": ".cleaning",
    "enrich_documents": ".extraction",
    "list_source_files": ".loaders",
    "load_file": ".loaders",
}


def __getattr__(name: str):
    module_name = _EXPORT_MODULES.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(module_name, __name__), name)
    globals()[name] = value
    return value

__all__ = [
    "apply_contextual_prefix",
    "clean_documents",
    "enrich_documents",
    "list_source_files",
    "load_file",
    "split_documents",
]
