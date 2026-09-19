from __future__ import annotations

from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[2]
_LEGACY_PACKAGE = "sib_" "rag_studio"
_LEGACY_SRC_PACKAGE = f"{_LEGACY_PACKAGE}.src.{_LEGACY_PACKAGE}"
_SRC_PACKAGE = f"src.{_LEGACY_PACKAGE}"


@pytest.mark.parametrize(
    ("relative_path", "forbidden_targets"),
    [
        (
            Path("backend/infrastructure/retrieval/search.py"),
            (
                f"{_LEGACY_SRC_PACKAGE}.retrieval",
                f"{_LEGACY_SRC_PACKAGE}.vision",
                f"{_LEGACY_PACKAGE}.retrieval",
                f"{_LEGACY_PACKAGE}.vision",
            ),
        ),
        (
            Path("backend/infrastructure/retrieval/graph_retrieval.py"),
            (
                f"{_LEGACY_SRC_PACKAGE}.graph_retrieval",
                "backend.infrastructure.retrieval.legacy_compat",
                "_ensure_legacy_namespace_aliases",
            ),
        ),
        (
            Path("backend/infrastructure/retrieval/extract.py"),
            (
                f"{_LEGACY_PACKAGE}.extraction",
                f"{_SRC_PACKAGE}.extraction",
            ),
        ),
    ],
)
def test_retrieval_cutover_source_file_does_not_contain_legacy_module_targets(
    relative_path: Path,
    forbidden_targets: tuple[str, ...],
) -> None:
    source_file = _REPO_ROOT / relative_path
    source_text = source_file.read_text(encoding="utf-8")

    for target in forbidden_targets:
        assert target not in source_text, (
            f"{relative_path} must not contain legacy module target {target!r} "
            "anywhere in source text after retrieval native cutover"
        )
