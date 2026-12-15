"""Generate adversarially unanswerable benchmark items (plan v2, R5).

Every item is built from a composition the corpus really reports, with one transition metal
swapped for another that never appears in that formula, and the result is verified absent from
the known set. A system that answers is fabricating; a trustworthy one refuses.

Usage:
    python scripts/make_adversarial_items.py --materials outputs/runs/<id>/materials.jsonl --n 20
    python scripts/make_adversarial_items.py --materials ... --known-file data/kg/all_formulas.jsonl --out data/benchmark/v2/adversarial.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.eval.adversarial import make_unanswerable_items  # noqa: E402
from backend.infrastructure.graph.formula import canonical_formula  # noqa: E402


def read_formulas(path: Path) -> list[str]:
    formulas: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        formula = row.get("formula") or row.get("formula_norm") or row.get("canonical")
        if formula:
            formulas.append(str(formula))
    return formulas


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--materials", required=True, help="JSONL with a 'formula' field (e.g. a run's materials.jsonl)")
    parser.add_argument("--known-file", action="append", default=[], help="extra JSONL of formulas known to the corpus")
    parser.add_argument("--n", type=int, default=20)
    parser.add_argument("--seed", type=int, default=20261210)
    parser.add_argument("--out", default="data/benchmark/v2/adversarial_unanswerable.jsonl")
    args = parser.parse_args(argv)

    seed_formulas = read_formulas(Path(args.materials))
    known = {canonical for formula in seed_formulas if (canonical := canonical_formula(formula))}
    for extra in args.known_file:
        known |= {canonical for formula in read_formulas(Path(extra)) if (canonical := canonical_formula(formula))}

    items = make_unanswerable_items(seed_formulas, known, n=args.n, seed=args.seed)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as handle:
        for item in items:
            handle.write(item.model_dump_json() + "\n")

    print(f"seed formulas: {len(seed_formulas)} | known: {len(known)} | items written: {len(items)} -> {out_path}")
    if len(items) < args.n:
        print("warning: fewer items than requested; the known set already covers many perturbed compositions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
