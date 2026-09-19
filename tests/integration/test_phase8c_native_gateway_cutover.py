from __future__ import annotations

from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[2]
_LEGACY_PACKAGE = "sib_" "rag_studio"
_LEGACY_SRC_PACKAGE = f"{_LEGACY_PACKAGE}.src.{_LEGACY_PACKAGE}"


@pytest.mark.parametrize(
    ("relative_path", "forbidden_targets"),
    [
        (
            Path("backend/infrastructure/graph/legacy_gateway.py"),
            (
                f"{_LEGACY_PACKAGE}.knowledge_graph",
                f"{_LEGACY_SRC_PACKAGE}.knowledge_graph",
            ),
        ),
        (
            Path("backend/infrastructure/eval/gateway.py"),
            (
                f"{_LEGACY_PACKAGE}.ragas_eval",
                f"{_LEGACY_PACKAGE}.config",
                f"{_LEGACY_SRC_PACKAGE}.ragas_eval",
                f"{_LEGACY_SRC_PACKAGE}.config",
            ),
        ),
    ],
)
def test_bridge_gateway_cutover_source_files_do_not_contain_legacy_module_targets(
    relative_path: Path,
    forbidden_targets: tuple[str, ...],
) -> None:
    source_file = _REPO_ROOT / relative_path
    source_text = source_file.read_text(encoding="utf-8")

    for target in forbidden_targets:
        assert target not in source_text, (
            f"{relative_path} must not contain legacy module target {target!r} "
            "anywhere in source text after bridge gateway cutover"
        )
