from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol


class ImageSearchGateway(Protocol):
    def search_image(self, *, file_path: Path, runtime: Any, top_k: int) -> list[dict[str, Any]]: ...


@dataclass(slots=True)
class ImageSearchService:
    runtime: Any
    gateway: ImageSearchGateway
    temp_dir: Path | None = None

    def search(self, *, file_bytes: bytes, filename: str, top_k: int) -> list[dict[str, Any]]:
        suffix = Path(filename or "upload.jpg").suffix or ".jpg"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False, dir=self.temp_dir) as tmp:
            tmp.write(file_bytes)
            temp_path = Path(tmp.name)

        try:
            return self.gateway.search_image(file_path=temp_path, runtime=self.runtime, top_k=top_k)
        finally:
            temp_path.unlink(missing_ok=True)
