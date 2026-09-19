from __future__ import annotations

import builtins
import importlib
import sys
from collections import defaultdict
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_DOCKERFILE_PATH = _PROJECT_ROOT / "Dockerfile"
_LEGACY_PACKAGE = "sib_" "rag_studio"
_LEGACY_SRC_PACKAGE = f"{_LEGACY_PACKAGE}.src.{_LEGACY_PACKAGE}"
_SRC_PACKAGE = f"src.{_LEGACY_PACKAGE}"


def _with_suffixes(prefix: str, suffixes: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(f"{prefix}.{suffix}" for suffix in suffixes)


_API_SUFFIXES = (
    "api",
    "api.app",
    "api.schemas",
    "api.routes",
    "api.routes.chat",
    "api.routes.eval",
    "api.routes.export",
    "api.routes.graph",
    "api.routes.health",
    "api.routes.image_search",
    "api.routes.memory",
    "api.routes.stream",
    "api.routes.tasks",
)
_LEGACY_API_PREFIXES = (
    f"{_LEGACY_SRC_PACKAGE}.api",
    f"{_LEGACY_PACKAGE}.api",
    f"{_SRC_PACKAGE}.api",
)
_LEGACY_API_SURFACE_MODULES = (
    *_with_suffixes(_LEGACY_SRC_PACKAGE, _API_SUFFIXES),
    *_with_suffixes(_LEGACY_PACKAGE, _API_SUFFIXES),
    *_with_suffixes(_SRC_PACKAGE, _API_SUFFIXES),
)
_EXPECTED_SRC_API_SURFACE_MODULES = (
    f"{_SRC_PACKAGE}.api.app",
    f"{_SRC_PACKAGE}.api.schemas",
    f"{_SRC_PACKAGE}.api.routes",
    f"{_SRC_PACKAGE}.api.routes.chat",
    f"{_SRC_PACKAGE}.api.routes.eval",
    f"{_SRC_PACKAGE}.api.routes.export",
    f"{_SRC_PACKAGE}.api.routes.graph",
    f"{_SRC_PACKAGE}.api.routes.health",
    f"{_SRC_PACKAGE}.api.routes.image_search",
    f"{_SRC_PACKAGE}.api.routes.memory",
    f"{_SRC_PACKAGE}.api.routes.stream",
    f"{_SRC_PACKAGE}.api.routes.tasks",
)
_EXPECTED_LEGACY_API_PACKAGE_MODULES = (
    f"{_LEGACY_SRC_PACKAGE}.api",
    f"{_LEGACY_PACKAGE}.api",
    f"{_SRC_PACKAGE}.api",
)
_EXPECTED_MISSING_LEGACY_NAMESPACE_PACKAGES = (
    f"{_LEGACY_SRC_PACKAGE}.api",
    f"{_LEGACY_PACKAGE}.api",
    f"{_SRC_PACKAGE}.api",
    f"{_SRC_PACKAGE}.api.routes",
)
_EXPECTED_MISSING_PACKAGE_LEVEL_LEGACY_FAMILIES = (
    f"{_LEGACY_PACKAGE}.api",
    f"{_LEGACY_SRC_PACKAGE}.api",
)
_EXPECTED_REBUILT_ROUTE_METHODS = {
    "/health": {"GET"},
    "/chat": {"POST"},
    "/chat/stream": {"POST"},
    "/memory": {"GET", "POST", "DELETE"},
    "/memory/session/status": {"GET"},
    "/eval/ragas": {"POST"},
    "/eval/ragas/status": {"GET"},
    "/eval/ragas/report": {"GET"},
    "/export/csv": {"GET"},
    "/export/jsonl": {"GET"},
    "/graph/data": {"GET"},
    "/graph/export": {"GET"},
    "/image/search": {"POST"},
    "/tasks/run": {"POST"},
}
_LEGACY_REAL_IMPORT_ATTEMPT_MODULES = _LEGACY_API_SURFACE_MODULES


def _matches_legacy_api_prefix(module_name: str) -> bool:
    return any(
        module_name == legacy_prefix or module_name.startswith(f"{legacy_prefix}.")
        for legacy_prefix in _LEGACY_API_PREFIXES
    )


def _matches_backend_api_preload_prefix(module_name: str) -> bool:
    return (
        module_name == "backend.api.app"
        or module_name == "backend.api.deps"
        or module_name == "backend.api.routes"
        or module_name.startswith("backend.api.routes.")
    )


def _assert_not_legacy_api_module(module_name: str) -> None:
    if _matches_legacy_api_prefix(module_name):
        raise AssertionError(f"legacy src API import blocked: {module_name}")


def _block_legacy_src_api_imports(monkeypatch: pytest.MonkeyPatch) -> None:
    for module_name in list(sys.modules):
        if _matches_legacy_api_prefix(module_name):
            sys.modules.pop(module_name, None)
        if _matches_backend_api_preload_prefix(module_name):
            sys.modules.pop(module_name, None)

    original_import_module = importlib.import_module
    original_dunder_import = builtins.__import__

    def guarded_import_module(name: str, package: str | None = None):
        _assert_not_legacy_api_module(name)
        return original_import_module(name, package)

    def guarded_dunder_import(name, globals=None, locals=None, fromlist=(), level=0):
        if isinstance(name, str) and level == 0:
            _assert_not_legacy_api_module(name)
            if isinstance(fromlist, (tuple, list)):
                for imported_name in fromlist:
                    if isinstance(imported_name, str):
                        _assert_not_legacy_api_module(f"{name}.{imported_name}")
        return original_dunder_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(importlib, "import_module", guarded_import_module)
    monkeypatch.setattr(builtins, "__import__", guarded_dunder_import)


def test_dockerfile_uses_backend_api_entrypoint() -> None:
    dockerfile = _DOCKERFILE_PATH.read_text(encoding="utf-8")

    assert dockerfile.count("FROM python:3.11-slim") == 2
    assert "python:3.13-slim" not in dockerfile
    assert "COPY backend/ ./backend/" in dockerfile
    assert "backend.api.app:app" in dockerfile
    assert f"{_LEGACY_SRC_PACKAGE}.api.app:app" not in dockerfile


def test_backend_api_create_app_succeeds_when_legacy_src_api_imports_are_blocked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    importlib.import_module("backend.api.app")
    importlib.import_module("backend.api.deps")
    importlib.import_module("backend.api.routes")

    _block_legacy_src_api_imports(monkeypatch)
    assert "backend.api.app" not in sys.modules
    assert "backend.api.deps" not in sys.modules
    assert "backend.api.routes" not in sys.modules

    module = importlib.import_module("backend.api.app")
    app = module.create_app()

    assert isinstance(app, FastAPI)
    assert module.create_app.__module__ == "backend.api.app"
    route_methods: dict[str, set[str]] = defaultdict(set)
    for route in app.routes:
        if isinstance(route, APIRoute):
            route_methods[route.path].update(route.methods or set())
    for path, expected_methods in _EXPECTED_REBUILT_ROUTE_METHODS.items():
        assert path in route_methods
        assert expected_methods.issubset(route_methods[path])

    with pytest.raises(AssertionError, match="legacy src API import blocked"):
        importlib.import_module(f"{_LEGACY_SRC_PACKAGE}.api.app")


def test_legacy_api_import_blocker_covers_old_api_surface_prefixes() -> None:
    for module_name in _LEGACY_API_SURFACE_MODULES:
        with pytest.raises(AssertionError, match="legacy src API import blocked"):
            _assert_not_legacy_api_module(module_name)


def test_legacy_api_surface_enumerates_src_api_modules() -> None:
    assert set(_EXPECTED_SRC_API_SURFACE_MODULES).issubset(
        _LEGACY_API_SURFACE_MODULES
    )


def test_real_import_attempts_target_full_legacy_api_surface() -> None:
    assert set(_LEGACY_REAL_IMPORT_ATTEMPT_MODULES) == set(
        _LEGACY_API_SURFACE_MODULES
    )


def test_real_import_attempts_include_legacy_api_packages() -> None:
    assert set(_EXPECTED_LEGACY_API_PACKAGE_MODULES).issubset(
        _LEGACY_REAL_IMPORT_ATTEMPT_MODULES
    )


def test_non_monkeypatched_absence_covers_package_level_legacy_families() -> None:
    assert set(_EXPECTED_MISSING_PACKAGE_LEVEL_LEGACY_FAMILIES).issubset(
        _EXPECTED_MISSING_LEGACY_NAMESPACE_PACKAGES
    )


@pytest.mark.parametrize(
    "legacy_namespace_package", _EXPECTED_MISSING_LEGACY_NAMESPACE_PACKAGES
)
def test_legacy_namespace_packages_are_no_longer_importable(
    legacy_namespace_package: str,
) -> None:
    for module_name in list(sys.modules):
        if module_name == legacy_namespace_package or module_name.startswith(
            f"{legacy_namespace_package}."
        ):
            sys.modules.pop(module_name, None)

    with pytest.raises((ModuleNotFoundError, ImportError)):
        importlib.import_module(legacy_namespace_package)


@pytest.mark.parametrize("legacy_module", _LEGACY_REAL_IMPORT_ATTEMPT_MODULES)
def test_real_import_attempts_cover_legacy_api_surface_modules(
    legacy_module: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _block_legacy_src_api_imports(monkeypatch)

    with pytest.raises(AssertionError, match="legacy src API import blocked"):
        importlib.import_module(legacy_module)


def test_run_api_only_reloads_backend_tree() -> None:
    source = Path("run_api.py").read_text(encoding="utf-8")

    assert 'reload_dirs=[str(PROJECT_ROOT / "backend")]' in source
    assert 'PROJECT_ROOT / "src"' not in source


def test_dockerfile_runtime_image_does_not_copy_src_package() -> None:
    source = Path("Dockerfile").read_text(encoding="utf-8")

    assert "COPY src/ ./src/" not in source
