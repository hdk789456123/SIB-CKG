"""语料收尾：应用 Crossref 标题回填 + 删除损坏条目 P0121。

用法：
    python scripts/finalize_corpus.py --dry-run
    python scripts/finalize_corpus.py --apply
    python scripts/finalize_corpus.py --apply --skip-titles   # 只删条目，不回填标题

做三件事：
    1. 把 data/processed/title_backfill.jsonl 里的标题写回注册表
       （原值保留在 title_raw，title_source 标记为 crossref）
    2. 从注册表移除 P0121（PDF 损坏、无 DOI、标题为空、无可分类内容）
    3. 首次写入前生成 data/processed/corpus_registry.backup.jsonl

删除 P0121 前会校验：没有其他条目把它当作 duplicate_of 目标，且没有其他条目共享同一 sha256。
"""

from __future__ import annotations

import json
import pathlib
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
REG = ROOT / "data/processed/corpus_registry.jsonl"
SIDE = ROOT / "data/processed/title_backfill.jsonl"
BAK = ROOT / "data/processed/corpus_registry.backup.jsonl"
DROP_ID = "P0121"


def load_registry() -> list[dict]:
    return [json.loads(line) for line in REG.read_text(encoding="utf-8").splitlines() if line.strip()]


def main() -> int:
    dry = "--apply" not in sys.argv
    # Title backfill and the P0121 drop are independent; both touch the registry, but a
    # caller may only want one of them.
    skip_titles = "--skip-titles" in sys.argv

    entries = load_registry()
    before = len(entries)

    rows: dict[str, dict] = {}
    if SIDE.exists() and not skip_titles:
        rows = {
            r["paper_id"]: r
            for r in (json.loads(line) for line in SIDE.read_text(encoding="utf-8").splitlines() if line.strip())
        }

    # --- 1. 标题回填 ---
    retitled = 0
    for entry in entries:
        row = rows.get(entry["paper_id"])
        if not row or not row.get("new_title"):
            continue
        if row["new_title"] == entry.get("title"):
            continue
        retitled += 1
        if dry:
            print(f"  [title] {entry['paper_id']}: {entry.get('title', '')[:44]!r} -> {row['new_title'][:44]!r}")
        else:
            entry.setdefault("title_raw", entry.get("title"))
            entry["title"] = row["new_title"]
            entry["title_source"] = "crossref"

    # --- 2. 删除 P0121（先做引用校验）---
    target = next((e for e in entries if e["paper_id"] == DROP_ID), None)
    dropped = False
    if target is not None:
        referenced = [e["paper_id"] for e in entries if e.get("duplicate_of") == DROP_ID]
        same_sha = [e["paper_id"] for e in entries if e.get("sha256") == target.get("sha256") and e["paper_id"] != DROP_ID]
        if referenced or same_sha:
            print(f"中止：{DROP_ID} 仍被引用 referenced={referenced} same_sha256={same_sha}")
            return 1
        dropped = True
        if dry:
            print(f"  [drop] {DROP_ID} （PDF 损坏，无 DOI，标题为空）")
        else:
            entries = [e for e in entries if e["paper_id"] != DROP_ID]

    after = before - (1 if dropped else 0)
    print(f"标题回填 {retitled} 条，删除 {1 if dropped else 0} 条，条目 {before} -> {after}")
    if dry:
        print("dry-run，未写入。加 --apply 执行。")
        return 0

    if not BAK.exists():
        shutil.copy2(REG, BAK)
        print(f"已备份 -> {BAK}")

    REG.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in entries) + "\n", encoding="utf-8")
    print(f"已写入 {REG}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
