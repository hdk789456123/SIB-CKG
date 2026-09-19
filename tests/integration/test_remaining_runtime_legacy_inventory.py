from __future__ import annotations

from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
_BACKEND_ROOT = _REPO_ROOT / "backend"
_LEGACY_PACKAGE = "sib_" "rag_studio"
_LEGACY_SRC_PACKAGE = f"{_LEGACY_PACKAGE}.src.{_LEGACY_PACKAGE}"
_SRC_PACKAGE = f"src.{_LEGACY_PACKAGE}"

_LEGACY_TOUCHPOINT_MARKERS = (
    _LEGACY_SRC_PACKAGE,
    f"{_LEGACY_PACKAGE}.extraction",
    f"from {_SRC_PACKAGE}",
    f"{_SRC_PACKAGE}.extraction",
    "_ensure_legacy_namespace_aliases",
    "backend.infrastructure.retrieval.legacy_compat",
)


def _files_with_remaining_legacy_touchpoints() -> set[Path]:
    touched: set[Path] = set()
    for source_file in _BACKEND_ROOT.rglob("*.py"):
        source_text = source_file.read_text(encoding="utf-8")
        if any(marker in source_text for marker in _LEGACY_TOUCHPOINT_MARKERS):
            touched.add(source_file.relative_to(_REPO_ROOT))
    return touched


def test_backend_runtime_contains_no_remaining_legacy_touchpoints() -> None:
    touched_files = _files_with_remaining_legacy_touchpoints()
    assert touched_files == set(), (
        "Backend runtime must not reference removed legacy runtime touchpoints. "
        f"unexpected={sorted(str(path) for path in touched_files)}"
    )


def test_main_retrieval_runtime_path_has_no_legacy_namespace_repair() -> None:
    retrieval_path = Path("backend/infrastructure/research/retrieval.py")
    source_text = (_REPO_ROOT / retrieval_path).read_text(encoding="utf-8")

    assert "_ensure_legacy_namespace_aliases" not in source_text
    assert f"{_LEGACY_PACKAGE}.src" not in source_text


def test_legacy_compat_module_has_been_removed() -> None:
    assert not (_REPO_ROOT / "backend/infrastructure/retrieval/legacy_compat.py").exists()


def test_formal_runtime_surface_has_no_legacy_gateway_names() -> None:
    checked_files = [
        Path("backend/config/containers.py"),
        Path("backend/infrastructure/graph/legacy_gateway.py"),
        Path("backend/infrastructure/eval/gateway.py"),
        Path("backend/infrastructure/image_search/gateway.py"),
    ]

    for relative_path in checked_files:
        source_text = (_REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert "LegacyGraphGateway" not in source_text
        assert "LegacyRagasEvalGateway" not in source_text
        assert "LegacyImageSearchGateway" not in source_text
