"""Opt-in, lazy CPU embedding for query-side graph material recall.

Only an explicit existing absolute model directory is accepted. Importing this module or
constructing the callable never imports sentence-transformers or loads model weights.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any

TextEmbedder = Callable[[list[str]], list[list[float]]]
EmbedderFactory = Callable[[], TextEmbedder | None]
ModelIdentity = tuple[str, tuple[tuple[str, int, int], ...]]


def local_graph_model_identity(model_path: str | Path | None) -> ModelIdentity | None:
    """Read small file metadata only; no weight hashing, imports or downloads."""
    if model_path is None:
        return None
    path = Path(model_path)
    try:
        if not path.is_absolute() or not path.is_dir():
            return None
        path = path.resolve()
        root = path.stat()
        entries = [(".", root.st_size, root.st_mtime_ns)]
        for child in sorted(path.rglob("*")):
            stat = child.stat()
            entries.append((str(child.relative_to(path)), stat.st_size, stat.st_mtime_ns))
        return str(path), tuple(entries)
    except OSError:
        return None


@lru_cache(maxsize=2)
def _load_local_model(model_path: str, files: tuple[tuple[str, int, int], ...]) -> Any:
    del files  # file metadata forms the bounded model-cache key
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(
        model_path, device="cpu", local_files_only=True, trust_remote_code=False,
    )


def build_local_graph_embedder(model_path: str | Path | None) -> TextEmbedder | None:
    """Return a lazy encoder, or None for remote IDs, URLs and missing directories."""
    identity = local_graph_model_identity(model_path)
    if identity is None:
        return None

    def embed(texts: list[str]) -> list[list[float]]:
        if local_graph_model_identity(identity[0]) != identity:
            raise ValueError("graph entity model changed after the embedder was bound")
        model = _load_local_model(*identity)
        rows = model.encode(texts, device="cpu", normalize_embeddings=True,
                            convert_to_numpy=True, show_progress_bar=False)
        return rows.tolist() if hasattr(rows, "tolist") else rows

    return embed
