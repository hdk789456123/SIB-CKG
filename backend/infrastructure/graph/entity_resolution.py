"""Material entity resolution for the knowledge graph (plan v2, R3).

Three levels, most precise first:

1. **alias table** (``data/kg/aliases.csv``): curated abbreviations -> formula
   (NVP -> Na3V2(PO4)3). Paper-specific labels (``NMZMO``) are resolved earlier, during
   extraction, through the abbreviations each paper defines.
2. **composition identity**: formulas parsed by :mod:`backend.infrastructure.graph.formula`
   are compared by element amounts (``Na2/3...`` == ``Na0.67...``); the canonical
   composition string is the material id.
3. **unresolved mentions** keep a paper-scoped id (``P0101::sample-a``) so different papers'
   "sample A" are never merged by name alone.

The family of a resolved material is derived from its composition (rules below) and
cross-checked against the LLM's ``family_hint``; disagreements are reported, not hidden.
"""

from __future__ import annotations

import csv
import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

from backend.infrastructure.graph.formula import ParsedFormula, parse_formula

TRANSITION_METALS = frozenset(
    ["Ti", "V", "Cr", "Mn", "Fe", "Co", "Ni", "Cu", "Zn", "Nb", "Mo", "Ru", "Zr", "Sn", "Sb", "W"]
)
POLYANION_CENTERS = frozenset({"P", "S", "Si", "B", "As", "Mo", "W"})


@dataclass(frozen=True)
class ResolvedMaterial:
    material_id: str
    label: str
    formula: str | None
    canonical: str | None
    composition: dict[str, float] | None
    family: str
    resolution: str  # "alias" | "formula" | "paper_scoped"
    composite: tuple[str, ...] = ()


@dataclass
class AliasTable:
    aliases: dict[str, str] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path) -> AliasTable:
        if not path.exists():
            return cls()
        with path.open(encoding="utf-8-sig", newline="") as handle:
            return cls(
                {
                    _alias_key(row["alias"]): row["formula"]
                    for row in csv.DictReader(handle)
                    if row.get("alias")
                }
            )

    def lookup(self, mention: str) -> str | None:
        return self.aliases.get(_alias_key(mention))


def _alias_key(text: str) -> str:
    return re.sub(r"[\s\-_]", "", text or "").lower()


def family_from_composition(composition: dict[str, float]) -> str:
    """Rule-based cathode family from elements only (documented in thesis ch. 4)."""
    elements = set(composition)
    if "Na" not in elements:
        return "other"
    if elements == {"Na", "Mn", "O"} and abs(composition["Na"] - 0.44) <= 0.03:
        return "other_oxide"  # tunnel-type Na0.44MnO2: same elements as layered NaxMnO2
    if {"C", "N"} <= elements and elements & {"Fe", "Mn", "Co", "Ni", "Cu", "Zn", "V", "Cr"}:
        return "pba"  # hexacyanometallates: C and N in ~1:1 cyanide ratio
    if "O" in elements and elements & POLYANION_CENTERS - {"Mo", "W"}:
        return "polyanion"
    if "O" in elements and elements & TRANSITION_METALS:
        oxygen = composition.get("O", 0.0)
        metals = sum(composition[element] for element in elements & TRANSITION_METALS)
        sodium = composition.get("Na", 0.0)
        # NaxTMO2-type: about two oxygens per (TM + Li/Mg/...) site; tolerate dopants.
        if 1.6 <= oxygen <= 2.4 and 0.4 <= metals <= 1.3 and sodium <= 1.3:
            return "layered_oxide"
        return "other_oxide"
    return "other"


def _paper_scoped_id(paper_id: str, mention: str) -> str:
    key = re.sub(r"\s+", " ", mention.strip().lower())
    return f"{paper_id}::{hashlib.sha1(key.encode()).hexdigest()[:10]}"


def _material_id(canonical: str) -> str:
    return "mat:" + canonical


class EntityResolver:
    def __init__(self, aliases: AliasTable | None = None, *, tolerance: float = 0.02) -> None:
        self._aliases = aliases or AliasTable()
        self._tolerance = tolerance
        # element set -> [(composition, material_id)]: tolerance-aware identity, so
        # "Na2/3Ni1/3Mn2/3O2" (0.667) and "Na0.67Ni0.33Mn0.67O2" get the same node.
        self._known: dict[tuple[str, ...], list[tuple[dict[str, float], str]]] = {}
        self.stats: dict[str, int] = {
            "alias": 0,
            "formula": 0,
            "paper_scoped": 0,
            "family_conflict": 0,
        }

    def _identity(self, parsed: ParsedFormula) -> str:
        elements = tuple(sorted(parsed.composition))
        bucket = self._known.setdefault(elements, [])
        for composition, material_id in bucket:
            if all(
                abs(composition[e] - parsed.composition[e]) <= self._tolerance for e in elements
            ):
                return material_id
        material_id = _material_id(parsed.canonical)
        bucket.append((dict(parsed.composition), material_id))
        return material_id

    def resolve(
        self,
        *,
        paper_id: str,
        mention: str,
        formula: str | None = None,
        family_hint: str | None = None,
    ) -> ResolvedMaterial:
        parsed: ParsedFormula | None = None
        resolution = "formula"
        for candidate in (formula, mention):
            if candidate:
                parsed = parse_formula(candidate)
                if parsed is not None:
                    break
        if parsed is None:
            alias_formula = self._aliases.lookup(mention)
            if alias_formula:
                parsed = parse_formula(alias_formula)
                resolution = "alias"
        if parsed is None:
            self.stats["paper_scoped"] += 1
            return ResolvedMaterial(
                material_id=_paper_scoped_id(paper_id, mention or formula or "?"),
                label=mention or formula or "?",
                formula=formula,
                canonical=None,
                composition=None,
                family=family_hint or "unknown",
                resolution="paper_scoped",
            )
        self.stats[resolution] += 1
        family = family_from_composition(parsed.composition)
        if (
            family_hint
            and family_hint not in {"unknown", ""}
            and family not in {family_hint, "other_oxide", "other"}
        ):
            self.stats["family_conflict"] += 1
        return ResolvedMaterial(
            material_id=self._identity(parsed),
            label=parsed.base,
            formula=parsed.base,
            canonical=parsed.canonical,
            composition=parsed.composition,
            family=family,
            resolution=resolution,
            composite=parsed.composite,
        )


class LiteralEntityResolver(EntityResolver):
    """Paper scoped resolver used by the full entity-linking ablation.

    It preserves the original mention/formula as display data but never consults
    aliases, parses composition, derives a family, or merges across paper/sample.
    """

    def __init__(self) -> None:
        super().__init__(AliasTable(), tolerance=0.0)

    def resolve(
        self,
        *,
        paper_id: str,
        mention: str,
        formula: str | None = None,
        family_hint: str | None = None,
    ) -> ResolvedMaterial:
        label = mention or formula or "?"
        paper_scoped = hashlib.sha256(label.encode("utf-8")).hexdigest()[:20]
        return ResolvedMaterial(
            material_id=f"{paper_id}::literal:{paper_scoped}",
            label=label,
            formula=formula,
            canonical=None,
            composition=None,
            family="unknown",
            resolution="paper_scoped_literal",
        )
