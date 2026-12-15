"""Prepare a deterministic, unlabelled figure-type sample without any model calls."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.ingestion.llm_extraction.figures import FIGURE_TYPES, parse_figure_refs
from backend.infrastructure.ingestion.text_normalization import normalize_scientific_text

FAMILY_QUOTAS = {"layered_oxide": 40, "polyanion": 30, "pba": 30}
TITLE_SIGNAL = re.compile(r"sodium|\bNa(?:\b|\+)|prussian|hexacyano|ferrocyan|cathode|batter", re.I)
SODIUM_SIGNAL = re.compile(r"sodium|\bNa(?:\b|\+)|prussian\s+blue", re.I)
FIELDS = ["image_sha256", "paper_id", "figure_id", "image_path", "caption", "human_type",
          "sample_id", "family", "paper_title", "md_path", "width", "height", "annotator", "notes"]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def title_suspects(entries: list[dict]) -> list[dict]:
    """Flag metadata only; a suspect title does not adjudicate paper relevance."""
    suspects = []
    for entry in entries:
        if entry.get("duplicate_of") or entry.get("parse_status") != "done" or entry.get("screen_label") != "cathode_research":
            continue
        if entry.get("screen_family") not in FAMILY_QUOTAS or TITLE_SIGNAL.search(entry.get("title", "")):
            continue
        suspects.append({key: entry.get(key, "") for key in (
            "paper_id", "screen_family", "title", "file_name", "screen_source", "screen_reason", "md_path",
        )} | {"reason": "metadata title lacks cathode-domain signal; possible cover/template contamination",
             "status": "suspect_not_adjudicated; excluded from figure sample only"})
    return suspects


def caption_in_source(caption: str, markdown: str) -> bool:
    """Match the parser's paragraph-local normalization, including glued image captions.

    Normalizing a whole paper at once can pair escaped dollar signs across paragraphs
    and change text differently from the figure parser; use each original block instead.
    """
    expected = " ".join(caption.split())
    for block in re.split(r"\n\s*\n", markdown):
        residual = re.sub(r"!\[[^\]]*\]\([^)\s]+\)", "", block).strip()
        normalized = " ".join(normalize_scientific_text(residual).split())
        if normalized.startswith(expected):
            return True
    return False


def sample_figures(
    root: Path, entries: list[dict], *, seed: int, quotas: dict[str, int], max_per_paper: int = 2,
) -> tuple[list[dict], dict]:
    suspects = {row["paper_id"] for row in title_suspects(entries)}
    randomizer = random.Random(seed)
    selected, used_hashes, skipped = [], set(), Counter()
    papers_inspected = Counter()
    for family, target in quotas.items():
        candidates = sorted((entry for entry in entries if not entry.get("duplicate_of")
                             and entry.get("parse_status") == "done" and entry.get("screen_label") == "cathode_research"
                             and entry.get("screen_family") == family), key=lambda e: e["paper_id"])
        randomizer.shuffle(candidates)
        family_count = 0
        for entry in candidates:
            if family_count >= target:
                break
            if entry["paper_id"] in suspects:
                skipped["suspect_metadata_title"] += 1
                continue
            md = Path(entry.get("md_path") or "")
            md = md if md.is_absolute() else root / md
            if not md.is_file():
                skipped["missing_markdown"] += 1
                continue
            text = md.read_text(encoding="utf-8", errors="replace")
            body = text[:20000]
            if not SODIUM_SIGNAL.search(body) or not re.search(r"cathode|batter", body, re.I):
                skipped["body_topic_not_confirmed"] += 1
                continue
            papers_inspected[family] += 1
            refs = sorted(parse_figure_refs(entry["paper_id"], text, md.parent),
                          key=lambda ref: (ref.figure_id, str(ref.image_path)))
            randomizer.shuffle(refs)
            paper_count = 0
            for ref in refs:
                if paper_count >= max_per_paper or family_count >= target:
                    break
                if not ref.caption.strip():
                    skipped["missing_caption"] += 1
                    continue
                if not caption_in_source(ref.caption, text):
                    skipped["caption_source_not_confirmed"] += 1
                    continue
                if ref.sha256 in used_hashes:
                    skipped["duplicate_image_sha256"] += 1
                    continue
                try:
                    with Image.open(ref.image_path) as image:
                        width, height = image.size
                        image.verify()
                    if min(width, height) < 64:
                        skipped["tiny_image"] += 1
                        continue
                except (OSError, ValueError):
                    skipped["invalid_image"] += 1
                    continue
                selected.append({
                    "image_sha256": ref.sha256, "paper_id": ref.paper_id, "figure_id": ref.figure_id,
                    "image_path": str(ref.image_path), "caption": ref.caption, "human_type": "",
                    "sample_id": f"F{len(selected) + 1:03d}", "family": family,
                    "paper_title": entry.get("title", ""), "md_path": str(md),
                    "width": width, "height": height, "annotator": "", "notes": "",
                })
                used_hashes.add(ref.sha256)
                paper_count += 1
                family_count += 1
        if family_count != target:
            raise ValueError(f"not enough eligible, captioned, unique valid images for {family}: {family_count}/{target}")
    return selected, {"papers_inspected_by_family": dict(papers_inspected), "skipped_candidates": dict(skipped)}


def contact_sheet(rows: list[dict], path: Path) -> None:
    columns, cell_w, cell_h = 10, 240, 210
    sheet = Image.new("RGB", (columns * cell_w, ((len(rows) + columns - 1) // columns) * cell_h), "white")
    draw = ImageDraw.Draw(sheet)
    for index, row in enumerate(rows):
        with Image.open(row["image_path"]) as source:
            thumb = ImageOps.contain(source.convert("RGB"), (cell_w - 12, cell_h - 42))
        x, y = (index % columns) * cell_w, (index // columns) * cell_h
        sheet.paste(thumb, (x + (cell_w - thumb.width) // 2, y + 36))
        draw.text((x + 5, y + 4), f"{row['sample_id']} {row['paper_id']} {row['family']}", fill="black")
        draw.text((x + 5, y + 19), row["figure_id"], fill="black")
    sheet.save(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=20261212)
    parser.add_argument("--out", type=Path, default=PROJECT_ROOT / "data/gold/figure_types.csv")
    parser.add_argument("--audit-dir", type=Path, default=PROJECT_ROOT / "outputs/audit/20261212-figures")
    args = parser.parse_args(argv)
    if args.out.exists():
        print(f"refusing to overwrite existing human annotation sheet: {args.out}")
        return 1
    registry_path = PROJECT_ROOT / "data/processed/corpus_registry.jsonl"
    entries = [json.loads(line) for line in registry_path.read_text().splitlines() if line.strip()]
    rows, stats = sample_figures(PROJECT_ROOT, entries, seed=args.seed, quotas=FAMILY_QUOTAS)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    args.audit_dir.mkdir(parents=True, exist_ok=True)
    suspects = title_suspects(entries)
    with (args.audit_dir / "title_suspects.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(suspects[0]) if suspects else ["paper_id", "reason", "status"])
        writer.writeheader()
        writer.writerows(suspects)
    manifest = {
        "seed": args.seed, "sampling": "seeded paper and figure shuffle within fixed family order; at most two images per paper; image-SHA deduplication",
        "registry_sha256": sha256(registry_path), "sampler_sha256": sha256(Path(__file__)),
        "figure_parser_sha256": sha256(PROJECT_ROOT / "backend/infrastructure/ingestion/llm_extraction/figures.py"),
        "parsed_primary_papers": sum(not e.get("duplicate_of") and e.get("parse_status") == "done" for e in entries),
        "family_quotas": FAMILY_QUOTAS, "actual_families": dict(Counter(row["family"] for row in rows)),
        "sample_rows": len(rows), "papers": len({row["paper_id"] for row in rows}),
        "max_images_per_paper": max(Counter(row["paper_id"] for row in rows).values()),
        "unique_image_sha256": len({row["image_sha256"] for row in rows}),
        "human_labels_filled": 0, "human_type_vocabulary": FIGURE_TYPES,
        "annotation_sheet": str(args.out), "annotation_sheet_sha256": sha256(args.out),
        "screening_scope": "machine-labelled original research/families; no human screening certification",
        "title_suspects": len(suspects), "type_gold_status": "unlabelled_pending_human_annotation",
        "title_suspects_interpretation": "broad conservative metadata-title/domain-signal review candidates; not confirmed off-topic or incorrect metadata. Excluded only from this sample.",
        "validated_image_decodes": len(rows), "validated_caption_source_matches": len(rows),
        "caption_provenance": "paragraph-local normalized source blocks, matching parse_figure_refs",
        "api_calls": 0, **stats, "samples": rows,
    }
    (args.audit_dir / "sample_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    contact_sheet(rows, args.audit_dir / "contact_sheet.png")
    (args.audit_dir / "README.md").write_text(
        "# 图类型人工标注样本\n\n100张图，40层状/30聚阴离子/30PBA，按机器筛选家族分层，每篇最多2张。\n"
        "human_type、annotator、notes留空，由人查看原图片后填；未调用视觉模型，也未生成AI类型标签。\n"
        "可用类型：" + ", ".join(FIGURE_TYPES) + "。分类准确率必须等待人工标签完成后测量。\n"
        "title_suspects.csv仅记录元数据异常，未修改语料或筛选标签；封面模板可能污染题名。\n", encoding="utf-8"
    )
    print(f"prepared {len(rows)} unlabelled figures: {manifest['actual_families']} -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
