"""Apply the offline material-node hygiene patch and export a new graph version.

Reads a frozen graph directory (nodes/edges JSONL), applies
:func:`backend.infrastructure.graph.material_backfill.backfill_materials`, and writes a
new sibling version directory with the patched graph plus a decision log and manifest.
The source directory is never modified; model calls are zero.

Usage:
    python scripts/backfill_formula_materials.py \
        --source data/kg/v2.3-voltage-backfill-final --out data/kg/v2.4-material-hygiene
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.graph.material_backfill import backfill_materials  # noqa: E402


def _load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    for name in ("nodes.jsonl", "edges.jsonl"):
        if not (args.source / name).is_file():
            raise SystemExit(f"graph not found: {args.source / name}")
    if args.out.exists():
        raise SystemExit(f"output already exists: {args.out}")

    source_hashes = {p.name: _sha(p) for p in args.source.iterdir() if p.is_file()}
    nodes = _load(args.source / "nodes.jsonl")
    edges = _load(args.source / "edges.jsonl")
    patched_nodes, patched_edges, decisions, stats = backfill_materials(nodes, edges)

    args.out.mkdir(parents=True)
    for name, rows in (("nodes.jsonl", patched_nodes), ("edges.jsonl", patched_edges)):
        (args.out / name).write_text(
            "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows),
            encoding="utf-8",
        )
    (args.out / "decisions.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in decisions),
        encoding="utf-8",
    )
    manifest = {
        "version": args.out.name,
        "parent": str(args.source),
        "parent_sha256": source_hashes,
        "model_calls": 0,
        "stats": stats,
        "allowed_changes": [
            "Material.formula/canonical/resolution upgrade for parser-rejected spellings",
            "Material merge into canonical formula twin with edge retargeting",
            "Material.mentions gains whole-cell spellings of the same electrode",
        ],
        "output_sha256": {name: _sha(args.out / name) for name in ("nodes.jsonl", "edges.jsonl")},
        "quality_certified": False,
    }
    (args.out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"stats": stats, "decisions": len(decisions)}, ensure_ascii=False, indent=2))
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
