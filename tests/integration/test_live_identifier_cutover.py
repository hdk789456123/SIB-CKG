from __future__ import annotations

from pathlib import Path

_LEGACY_MARKERS = (
    "SIB-" "RAG Studio",
    "sib-" "rag-studio",
    "sodium_" "battery_rag",
)
_LIVE_SURFACE_DIRS = ("backend", "frontend", "scripts", "tests")
_ROOT_LIVE_SUFFIXES = {".py", ".ts", ".tsx", ".json", ".md", ".toml", ".yml", ".yaml", ".txt"}
_EXCLUDED_PATH_PARTS = {
    ".git",
    ".mypy_cache",
    ".next",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    "__pycache__",
    "node_modules",
    "outputs",
    "tmp",
}
_ROOT_LIVE_FILENAMES = {
    "Dockerfile",
}


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _iter_live_surface_files() -> list[Path]:
    root = _repo_root()
    self_path = Path(__file__).resolve()
    files: list[Path] = []
    for directory in _LIVE_SURFACE_DIRS:
        base = root / directory
        if not base.exists():
            continue
        for path in base.rglob("*"):
            if not path.is_file():
                continue
            if not _is_live_surface_file(path, root=root):
                continue
            if any(part in _EXCLUDED_PATH_PARTS for part in path.parts):
                continue
            if path.resolve() == self_path:
                continue
            files.append(path)
    for path in root.iterdir():
        if not path.is_file():
            continue
        if any(part in _EXCLUDED_PATH_PARTS for part in path.parts):
            continue
        if path.resolve() == self_path:
            continue
        if _is_live_surface_file(path, root=root):
            files.append(path)
    return sorted(files)


def _is_live_surface_file(path: Path, *, root: Path) -> bool:
    if path.parent == root:
        name = path.name
        if name.startswith(".env"):
            return True
        if name in _ROOT_LIVE_FILENAMES:
            return True
        return path.suffix in _ROOT_LIVE_SUFFIXES
    return path.suffix in _ROOT_LIVE_SUFFIXES


def test_live_surface_has_no_legacy_identifier_markers() -> None:
    hits: list[str] = []

    for path in _iter_live_surface_files():
        text = path.read_text(encoding="utf-8")
        for marker in _LEGACY_MARKERS:
            if marker in text:
                hits.append(f"{path.relative_to(_repo_root())}: {marker}")

    assert not hits, "Legacy identifiers must not remain in the live surface:\n" + "\n".join(hits)
