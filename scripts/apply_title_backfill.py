"""把 title_backfill.jsonl 里回填的标题写回语料注册表。

用法：
    python scripts/apply_title_backfill.py [--dry-run]

数据来源：data/processed/title_backfill.jsonl（Crossref 回填结果）
    paper_id / doi / old_title / new_title / err

行为：
    - 只在 new_title 非空且与现值不同时改写
    - 原值保留到 title_raw，title_source 标记为 crossref
    - 首次写入前生成 data/processed/corpus_registry.backup.jsonl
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


def main() -> int:
    dry = "--dry-run" in sys.argv

    if not SIDE.exists():
        print(f"缺少回填结果文件：{SIDE}")
        return 1

    entries = [json.loads(line) for line in REG.read_text(encoding="utf-8").splitlines() if line.strip()]
    rows = {
        r["paper_id"]: r
        for r in (json.loads(line) for line in SIDE.read_text(encoding="utf-8").splitlines() if line.strip())
    }

    changed = 0
    for entry in entries:
        row = rows.get(entry["paper_id"])
        if not row or not row.get("new_title"):
            continue
        if row["new_title"] == entry.get("title"):
            continue
        if dry:
            print(f"  {entry['paper_id']}: {entry.get('title','')[:50]!r} -> {row['new_title'][:50]!r}")
        else:
            entry.setdefault("title_raw", entry.get("title"))
            entry["title"] = row["new_title"]
            entry["title_source"] = "crossref"
        changed += 1

    print(f"待更新 {changed} 条" + ("（dry-run，未写入）" if dry else ""))
    if dry or changed == 0:
        return 0

    if not BAK.exists():
        shutil.copy2(REG, BAK)
        print(f"已备份 -> {BAK}")

    REG.write_text(
        "\n".join(json.dumps(e, ensure_ascii=False) for e in entries) + "\n",
        encoding="utf-8",
    )
    print("已写入", REG)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
