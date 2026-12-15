from __future__ import annotations

import asyncio
import json
from pathlib import Path

from backend.infrastructure.ingestion.llm_extraction.cache import ResponseCache
from backend.infrastructure.ingestion.llm_extraction.figures import (
    FIGURE_TYPES,
    FigureDescriber,
    build_messages,
    figure_type_accuracy,
    parse_figure_refs,
)

MARKDOWN = """# Title

![](images/a.jpg)

Figure 3. Galvanostatic charge-discharge curves of NMCP at C/20.

![](images/icon.png)

Some paragraph.

![](images/missing.jpg)

![](images/b.png)

![](images/c.jpg)

Fig. 4 XRD patterns.
"""


def _make(tmp_path: Path) -> Path:
    images = tmp_path / "images"
    images.mkdir()
    (images / "a.jpg").write_bytes(b"A" * 5000)
    (images / "icon.png").write_bytes(b"I" * 100)  # too small: logo / icon
    (images / "b.png").write_bytes(b"B" * 6000)
    (images / "c.jpg").write_bytes(b"C" * 7000)
    return tmp_path


def test_parse_pairs_captions_and_skips_icons_and_missing_files(tmp_path: Path) -> None:
    refs = parse_figure_refs("P1", MARKDOWN, _make(tmp_path))
    # b.png and c.jpg are consecutive panels of one figure: both share the "Fig. 4" caption
    assert [(r.figure_id, r.image_path.name) for r in refs] == [
        ("Fig. 3", "a.jpg"), ("Fig. 4#1", "b.png"), ("Fig. 4#2", "c.jpg"),
    ]
    assert refs[0].caption.startswith("Figure 3. Galvanostatic")
    assert refs[1].caption == refs[2].caption == "Fig. 4 XRD patterns."
    assert len({r.sha256 for r in refs}) == 3


def test_images_without_caption_get_stable_fallback_ids(tmp_path: Path) -> None:
    base = _make(tmp_path)
    refs = parse_figure_refs("P1", "text\n\n![](images/a.jpg)  \n\nplain paragraph\n", base)
    assert [(r.figure_id, r.caption) for r in refs] == [("image-1", "")]


def test_messages_embed_image_as_data_url(tmp_path: Path) -> None:
    ref = parse_figure_refs("P1", MARKDOWN, _make(tmp_path))[0]
    messages = build_messages(ref, "sys")
    assert messages[1]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert "Figure 3" in messages[1]["content"][0]["text"]


class _Backend:
    def __init__(self, replies: list[str]) -> None:
        self.replies = list(replies)
        self.calls: list[list[dict]] = []

    async def complete(self, messages):  # type: ignore[no-untyped-def]
        self.calls.append(messages)
        return self.replies.pop(0), {"prompt_tokens": 50, "completion_tokens": 10}


GOOD = json.dumps({
    "figure_type": "gcd", "x_axis": {"label": "Capacity", "unit": "mAh/g"}, "y_axis": {"label": "Voltage", "unit": "V"},
    "series": ["1st", "2nd"], "reading_confidence": "medium",
    "observations": [{"text": "first discharge plateau near 3.4 V", "value": 3.4, "unit": "V"}],
})


def test_describe_validates_caches_and_renders_text(tmp_path: Path) -> None:
    ref = parse_figure_refs("P1", MARKDOWN, _make(tmp_path))[0]
    cache = ResponseCache(tmp_path / "c.sqlite3")
    backend = _Backend([GOOD])
    describer = FigureDescriber(backend, model="vlm", cache=cache)
    record = asyncio.run(describer.describe(ref))
    assert record is not None and record.description.figure_type == "gcd" and record.source == "figure"
    text = record.to_text()
    assert "Fig. 3 (gcd)" in text and "x: Capacity (mAh/g)" in text and "read from figure" in text
    again = asyncio.run(FigureDescriber(_Backend([]), model="vlm", cache=cache).describe(ref))
    assert again is not None and again.description == record.description  # served from cache, no call


def test_bad_json_is_repaired_once_with_the_image_kept_and_invalid_type_is_dropped(tmp_path: Path) -> None:
    ref = parse_figure_refs("P1", MARKDOWN, _make(tmp_path))[0]
    backend = _Backend(["not json", GOOD])
    assert asyncio.run(FigureDescriber(backend, model="vlm").describe(ref)) is not None
    retry = backend.calls[1]
    assert retry[1]["content"][1]["type"] == "image_url" and retry[-1]["content"] == "Return one valid JSON object only."
    invalid = json.dumps({"figure_type": "banana"})
    describer = FigureDescriber(_Backend([invalid]), model="vlm")
    assert asyncio.run(describer.describe(ref)) is None and describer.stats["invalid"] == 1


def test_type_accuracy_and_vocabulary() -> None:
    assert "xrd" in FIGURE_TYPES and "other" in FIGURE_TYPES
    result = figure_type_accuracy({"a": "cv", "b": "gcd", "c": "xrd"}, {"a": "cv", "b": "cv", "z": "sem"})
    assert result["n"] == 3 and result["accuracy"] == 0.3333
    assert result["present_n"] == 2 and result["coverage"] == 0.6667
    assert result["present_only_accuracy"] == 0.5
    assert result["confusion"] == {"cv->gcd": 1, "sem-><missing>": 1}


def test_type_accuracy_empty_and_complete_predictions_remain_compatible() -> None:
    assert figure_type_accuracy({"extra": "cv"}, {})["accuracy"] == 0.0
    missing = figure_type_accuracy({}, {"a": "cv"})
    assert missing["n"] == 1 and missing["accuracy"] == missing["coverage"] == 0.0
    assert missing["present_only_accuracy"] is None
    complete = figure_type_accuracy({"a": "cv", "extra": "sem"}, {"a": "cv"})
    assert complete["n"] == 1 and complete["accuracy"] == complete["coverage"] == 1.0
    assert complete["confusion"] == {}


def test_panel_labels_and_glued_caption_match_real_mineru_layout(tmp_path: Path) -> None:
    base = _make(tmp_path)
    markdown = (
        "(e)  \n![](images/a.jpg)  \n(c)  \n(d)\n\n(a)  \n![](images/b.png)\n\n"
        "![](images/c.jpg)  \nFig. 1. (Color online) Crystal structure of NMZMO. (a) XRD.\n\n## Next section\n"
    )
    refs = parse_figure_refs("P1", markdown, base)
    assert [r.figure_id for r in refs] == ["Fig. 1#1", "Fig. 1#2", "Fig. 1#3"]
    assert all(r.caption.startswith("Fig. 1. (Color online) Crystal structure") for r in refs)
