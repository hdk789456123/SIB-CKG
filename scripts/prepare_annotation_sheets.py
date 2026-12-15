"""Generate per-paper annotation sheets for the gold standard (plan v2, R0).

For every paper in ``data/gold/papers.csv`` this writes ``data/gold/sheets/<paper_id>.md``
containing only what an annotator needs to look at:

* every table (HTML converted to Markdown rows), numbered ``T1, T2 ...``;
* every figure caption, numbered ``F1, F2 ...``;
* every body paragraph that contains a quantity with a unit of interest, numbered ``¶n``;

all in normalized form (LaTeX stripped, units unified) and with the reference list removed.
The sheet is a reading aid only: annotators must still confirm values against the PDF,
and ``evidence_quote`` must be copied from the sheet text (that is what grounding checks).

Usage:
    python scripts/prepare_annotation_sheets.py
    python scripts/prepare_annotation_sheets.py --paper P004 --paper P005
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.ingestion.text_normalization import (  # noqa: E402
    normalize_scientific_text,
)

_REFERENCES = re.compile(r"^#+\s*(?:references|acknowledg)", re.IGNORECASE | re.MULTILINE)
_TABLE = re.compile(r"<table>.*?</table>", re.DOTALL | re.IGNORECASE)
_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_CAPTION_START = re.compile(r"^(?:fig(?:ure)?\.?\s*\d+|table\s*\d+)", re.IGNORECASE)
_QUANTITY = re.compile(
    r"\d+(?:\.\d+)?\s*(?:mAh/g|mA/g|A/g|Wh/kg|cm2/s|%|V\b|C\b|cycles?\b|°C)", re.IGNORECASE
)


class _TableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self._cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "tr":
            self.rows.append([])
        elif tag in {"td", "th"}:
            self._cell = []

    def handle_endtag(self, tag: str) -> None:
        if tag in {"td", "th"} and self._cell is not None:
            if not self.rows:
                self.rows.append([])
            self.rows[-1].append(" ".join("".join(self._cell).split()))
            self._cell = None

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)


def table_to_markdown(html: str) -> str:
    parser = _TableParser()
    parser.feed(html)
    rows = [row for row in parser.rows if any(cell for cell in row)]
    if not rows:
        return ""
    width = max(len(row) for row in rows)
    lines = []
    for index, row in enumerate(rows):
        cells = [normalize_scientific_text(cell) for cell in row] + [""] * (width - len(row))
        lines.append("| " + " | ".join(cells) + " |")
        if index == 0:
            lines.append("|" + "---|" * width)
    return "\n".join(lines)


def build_sheet(paper_id: str, title: str, markdown: str) -> tuple[str, dict[str, int]]:
    reference_match = _REFERENCES.search(markdown)
    body = markdown[: reference_match.start()] if reference_match else markdown

    tables: list[str] = []

    def _stash_table(match: re.Match[str]) -> str:
        tables.append(table_to_markdown(match.group(0)))
        return f"\n\n[[TABLE {len(tables)}]]\n\n"

    body = _TABLE.sub(_stash_table, body)
    body = _IMAGE.sub("", body)

    captions: list[str] = []
    paragraphs: list[tuple[int, str]] = []
    for index, block in enumerate(re.split(r"\n\s*\n", body), start=1):
        text = normalize_scientific_text(block.strip())
        if not text or text.startswith("[[TABLE"):
            continue
        if _CAPTION_START.match(text):
            captions.append(text)
        elif _QUANTITY.search(text):
            paragraphs.append((index, text))

    out = [
        f"# {paper_id} 标注辅助表",
        "",
        f"**题名**：{title}",
        "",
        "> 仅为阅读辅助：数值必须与 PDF 原文核对；`evidence_quote` 请从本表逐字复制。",
        "> 编号说明：T = 表格，F = 图注，¶ = 正文段落（编号即 full.md 中的段落序号）。",
        "",
        f"## 表格（{len(tables)}）",
    ]
    for number, table in enumerate(tables, start=1):
        out += ["", f"### T{number}", "", table or "_（表格为空或无法解析，请看 PDF）_"]
    out += ["", f"## 图注（{len(captions)}）"]
    for number, caption in enumerate(captions, start=1):
        out += ["", f"**F{number}.** {caption}"]
    out += ["", f"## 含数值的正文段落（{len(paragraphs)}）"]
    for index, text in paragraphs:
        out += ["", f"**¶{index}.** {text}"]
    stats = {"tables": len(tables), "captions": len(captions), "paragraphs": len(paragraphs)}
    return "\n".join(out) + "\n", stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--papers", default=str(PROJECT_ROOT / "data/gold/papers.csv"))
    parser.add_argument("--out-dir", default=str(PROJECT_ROOT / "data/gold/sheets"))
    parser.add_argument("--paper", action="append", default=[], help="only these paper ids")
    args = parser.parse_args(argv)

    with open(args.papers, encoding="utf-8-sig", newline="") as handle:
        papers = list(csv.DictReader(handle))
    if args.paper:
        papers = [row for row in papers if row["paper_id"] in set(args.paper)]

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for row in papers:
        markdown = (PROJECT_ROOT / row["md_path"]).read_text(encoding="utf-8", errors="replace")
        sheet, stats = build_sheet(row["paper_id"], row.get("title", ""), markdown)
        (out_dir / f"{row['paper_id']}.md").write_text(sheet, encoding="utf-8")
        print(f"{row['paper_id']}: {stats}")
    print(f"wrote {len(papers)} sheets -> {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
