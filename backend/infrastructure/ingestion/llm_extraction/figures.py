"""Figure understanding for cathode papers with a vision-language model (plan v2, R2b).

Replaces CLIP image similarity (trained on natural photos; cannot tell XRD from CV curves) by
a structured, text-searchable description: figure type, axes, series and a few observations,
each tied to the figure id, caption and image hash. Values read off a figure are flagged
``source=figure`` with a reading confidence and are never mixed with text-derived measurements.

Pipeline: parse MinerU markdown -> (image, caption) pairs -> VLM call (cached by image hash) ->
validated ``FigureRecord`` -> text documents for the index.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend.infrastructure.ingestion.llm_extraction.cache import ResponseCache, cache_key
from backend.infrastructure.ingestion.llm_extraction.client import CompletionBackend, call_json
from backend.infrastructure.ingestion.llm_extraction.runner import PROMPT_DIR
from backend.infrastructure.ingestion.text_normalization import normalize_scientific_text

FIGURE_PROMPT_VERSION = "figure_v1"
FigureType = Literal["xrd", "gcd", "cv", "eis", "rate", "cycling", "sem", "tem", "xps", "xas", "schematic", "dsc_tga", "other"]
FIGURE_TYPES: tuple[str, ...] = get_args(FigureType)

_IMAGE = re.compile(r"!\[[^\]]*\]\(([^)\s]+)\)")
_CAPTION = re.compile(r"^(fig(?:ure)?\.?\s*(\d+[a-z]?))", re.IGNORECASE)
_MIN_BYTES, _MAX_BYTES = 4_000, 8_000_000  # skip icons / logos and oversized scans
_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}


@dataclass(frozen=True)
class FigureRef:
    paper_id: str
    image_path: Path
    caption: str
    figure_id: str
    sha256: str


class Axis(BaseModel):
    model_config = ConfigDict(extra="ignore")
    label: str | None = None
    unit: str | None = None


class Observation(BaseModel):
    model_config = ConfigDict(extra="ignore")
    text: str
    value: float | None = None
    unit: str | None = None
    series: str | None = None
    x_at_value: float | None = None


class FigureDescription(BaseModel):
    model_config = ConfigDict(extra="ignore")
    figure_type: FigureType = "other"
    x_axis: Axis = Field(default_factory=Axis)
    y_axis: Axis = Field(default_factory=Axis)
    series: list[str] = Field(default_factory=list)
    observations: list[Observation] = Field(default_factory=list)
    reading_confidence: Literal["high", "medium", "low"] = "low"


class FigureRecord(BaseModel):
    paper_id: str
    figure_id: str
    image_path: str
    image_sha256: str
    caption: str
    description: FigureDescription
    model: str = ""
    prompt_version: str = FIGURE_PROMPT_VERSION
    source: Literal["figure"] = "figure"

    def to_text(self) -> str:
        """Searchable description: what the figure is, what it plots, what it shows."""
        d = self.description
        axes = "; ".join(
            f"{name}: {axis.label}{f' ({axis.unit})' if axis.unit else ''}"
            for name, axis in (("x", d.x_axis), ("y", d.y_axis))
            if axis.label
        )
        seen = " ".join(
            o.text + (f" [{o.value:g} {o.unit or ''}, read from figure]" if o.value is not None else "")
            for o in d.observations
        )
        parts = [f"{self.figure_id} ({d.figure_type}). {self.caption}".strip(), axes, f"Series: {', '.join(d.series)}" if d.series else "", seen]
        return "\n".join(part for part in parts if part)


_PANEL_LABEL = re.compile(r"^(?:\(?[a-zA-Z]\)?[\s,]*)+$")  # "(a)", "(c) (d)", bare "d"


def _split_block(block: str) -> tuple[list[str], str]:
    """(image paths, residual text) of one markdown block."""
    return _IMAGE.findall(block), _IMAGE.sub("", block).strip()


def parse_figure_refs(paper_id: str, markdown: str, base_dir: Path) -> list[FigureRef]:
    """Group the panels of a figure and attach its caption.

    Observed MinerU layout: a multi-panel figure is several image blocks, possibly separated
    by stray panel labels ("(a)", "(c) (d)"), and the "Fig. N. ..." caption either follows in
    its own paragraph or sits in the same block as the last image. Every panel shares the
    caption and gets the id ``Fig. N#k`` (``image-N`` when no caption is found).
    """
    blocks = [block.strip() for block in re.split(r"\n\s*\n", markdown) if block.strip()]
    refs: list[FigureRef] = []
    index = 0
    while index < len(blocks):
        if not _IMAGE.search(blocks[index]):
            index += 1
            continue
        group: list[str] = []
        caption_text = ""
        while index < len(blocks):
            images, residual = _split_block(blocks[index])
            if images:
                group += images
                # a caption glued to the image block ends the figure
                glued = normalize_scientific_text(residual)
                if _CAPTION.match(glued):
                    caption_text = glued
                    index += 1
                    break
            elif not _PANEL_LABEL.match(residual):
                break
            index += 1
        if not caption_text:
            for candidate in blocks[index : index + 3]:
                text = normalize_scientific_text(candidate)
                if _CAPTION.match(text):
                    caption_text = text
                    break
        match = _CAPTION.match(caption_text) if caption_text else None
        figure_id = f"Fig. {match.group(2)}" if match else ""
        usable = []
        for relative in group:
            path = (base_dir / relative).resolve()
            if path.is_file() and path.suffix.lower() in _MIME and _MIN_BYTES <= path.stat().st_size <= _MAX_BYTES:
                usable.append(path)
        for position, path in enumerate(usable, start=1):
            label = figure_id or f"image-{len(refs) + 1}"
            if figure_id and len(usable) > 1:
                label = f"{figure_id}#{position}"
            refs.append(FigureRef(paper_id, path, caption_text[:1500], label, hashlib.sha256(path.read_bytes()).hexdigest()))
    return refs


def build_messages(ref: FigureRef, system_prompt: str) -> list[dict]:
    data = base64.b64encode(ref.image_path.read_bytes()).decode()
    url = f"data:{_MIME[ref.image_path.suffix.lower()]};base64,{data}"
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": [
            {"type": "text", "text": f"Caption: {ref.caption or '(none)'}"},
            {"type": "image_url", "image_url": {"url": url}},
        ]},
    ]


def validate_description(payload: dict) -> FigureDescription | None:
    try:
        return FigureDescription.model_validate(payload)
    except ValidationError:
        return None


class FigureDescriber:
    def __init__(self, backend: CompletionBackend, *, model: str, cache: ResponseCache | None = None) -> None:
        self._backend = backend
        self._model = model
        self._cache = cache
        self._system = (PROMPT_DIR / f"{FIGURE_PROMPT_VERSION}.md").read_text(encoding="utf-8")
        self.stats: Counter[str] = Counter()

    async def describe(self, ref: FigureRef) -> FigureRecord | None:
        key = cache_key(self._model, FIGURE_PROMPT_VERSION, self._system, ref.sha256, ref.caption)
        cached = self._cache.get(key) if self._cache else None
        if cached is not None:
            self.stats["cache_hits"] += 1
            payload = json.loads(cached[0])
        else:
            try:
                # the shared backend ignores message typing, so multimodal content passes through
                payload, content, usage = await call_json(_MessagesBackend(self._backend, build_messages(ref, self._system)), "", "")
            except Exception:  # noqa: BLE001 - one bad figure must not stop a paper
                self.stats["failed"] += 1
                return None
            self.stats["api_calls"] += 1
            self.stats["prompt_tokens"] += usage.get("prompt_tokens", 0)
            if not payload:
                self.stats["invalid"] += 1
                return None
            if self._cache is not None:
                self._cache.put(key, content, usage, model=self._model, prompt_version=FIGURE_PROMPT_VERSION)
        description = validate_description(payload)
        if description is None:
            self.stats["invalid"] += 1
            return None
        return FigureRecord(
            paper_id=ref.paper_id, figure_id=ref.figure_id, image_path=str(ref.image_path),
            image_sha256=ref.sha256, caption=ref.caption, description=description,
            model=self._model,
        )


class _MessagesBackend:
    """Adapter: ``call_json`` builds text messages; the figure call needs image content."""

    def __init__(self, backend: CompletionBackend, messages: list[dict]) -> None:
        self._backend, self._messages = backend, messages

    async def complete(self, messages: list[dict]) -> tuple[str, dict[str, int]]:
        # retries append the assistant/user repair turns to the original multimodal messages
        return await self._backend.complete(self._messages + messages[2:])


def figure_type_accuracy(predicted: dict[str, str], gold: dict[str, str]) -> dict[str, object]:
    """Score all gold images; missing predictions are incorrect.

    Extra prediction keys retain the helper's historical ignored-key behavior. The strict
    offline evaluation CLI separately rejects predictions outside its frozen gold set.
    """
    shared = [key for key in gold if key in predicted]
    confusion = Counter((gold[k], predicted.get(k, "<missing>")) for k in gold)
    correct = sum(predicted[key] == gold[key] for key in shared)
    return {
        "n": len(gold),
        "accuracy": round(correct / len(gold), 4) if gold else 0.0,
        "present_n": len(shared),
        "coverage": round(len(shared) / len(gold), 4) if gold else 0.0,
        "present_only_accuracy": round(correct / len(shared), 4) if shared else None,
        "confusion": {f"{g}->{p}": count for (g, p), count in sorted(confusion.items()) if g != p},
    }
