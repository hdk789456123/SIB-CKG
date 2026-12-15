"""Query-side material entity linking (plan v2, R4).

The build side (:mod:`backend.infrastructure.graph.entity_resolution`) decides which
material a mention in a paper refers to. This module does the same for a *question*:

1. **alias table**: curated abbreviations (``NVP`` -> ``Na3V2(PO4)3``), matched on word
   boundaries so ``NVP`` does not fire inside ``NVPMO``;
2. **formula normalization**: ``Na2/3Ni1/3Mn2/3O2`` and ``Na0.67Ni0.33Mn0.67O2`` resolve to
   the same canonical composition, so a question written either way finds the graph node;
3. **vector fallback** (optional): embed the question and the graph's material labels, keep
   labels above a cosine threshold. Only used when an embedder is supplied — the offline
   default stays deterministic and dependency-free.

The output is a list of surface forms for the legacy matcher plus the parsed compositions,
so :func:`material_matches` can compare by composition instead of string equality.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from itertools import chain
from numbers import Real

from backend.infrastructure.diagnostics import report_degradation
from backend.infrastructure.graph.entity_resolution import AliasTable, family_from_composition
from backend.infrastructure.graph.formula import (
    ELEMENTS,
    ParsedFormula,
    composition_to_string,
    parse_formula,
)
from backend.infrastructure.ingestion.text_normalization import normalize_scientific_text

# A cathode formula starts with Na or Li; the rest may carry parentheses, fractions,
# hydrate dots and composite suffixes (``Na3V2(PO4)3/C``).
_FORMULA_CANDIDATE = re.compile(
    r"(?<![A-Za-z])(?:Na|Li)[A-Za-z0-9_()[\]./·•*+?\-]*",
    re.IGNORECASE,
)
_OTHER_FORMULA_CANDIDATE = re.compile(r"(?<![A-Za-z0-9])[A-Z][A-Za-z0-9_()[\]./·•*+?\-]*")
_TRAILING = ".,;:?，。；：？】"

DEFAULT_VECTOR_THRESHOLD = 0.80


@dataclass(frozen=True)
class LinkedEntity:
    mention: str
    level: str  # "alias" | "formula" | "vector"
    formula: str | None = None
    composition: dict[str, float] | None = None
    family: str = "unknown"
    score: float = 1.0


@dataclass
class LinkedQuery:
    entities: list[LinkedEntity] = field(default_factory=list)
    formula_constraints: list[LinkedEntity] = field(default_factory=list)
    invalid_formula: bool = False

    @property
    def terms(self) -> list[str]:
        """Surface forms to feed string-based graph matching (deduplicated, order kept)."""
        values: list[str] = []
        seen: set[str] = set()
        for entity in self.entities:
            for candidate in (entity.mention, entity.formula):
                if not candidate:
                    continue
                key = candidate.strip()
                if not key or key.lower() in seen:
                    continue
                seen.add(key.lower())
                values.append(key)
        return values


def _alias_regex(alias: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![A-Za-z0-9]){re.escape(alias)}(?![A-Za-z0-9])", re.IGNORECASE)


@lru_cache(maxsize=512)
def _cached_alias_regex(alias: str) -> re.Pattern[str]:
    return _alias_regex(alias)


def _linked_formula(mention: str, formula: str, level: str, score: float = 1.0) -> LinkedEntity:
    parsed = parse_material_formula(formula)
    if parsed is None:
        return LinkedEntity(mention=mention, level=level, formula=formula, score=score)
    return LinkedEntity(
        mention=mention,
        level=level,
        formula=parsed.canonical,
        composition=dict(parsed.composition),
        family=family_from_composition(parsed.composition),
        score=score,
    )


def normalize_material_query(query: str) -> str:
    # Outside math delimiters the scientific normalizer deliberately retains braces;
    # removing only TeX grouping here makes the chemical constraint visible as well.
    normalized = normalize_scientific_text(query)
    normalized = re.sub(r"[_^]\s*\{([^{}]*)\}", r"\1", normalized)
    return normalized.translate(str.maketrans("", "", "{}$"))


def parse_material_formula(text: str) -> ParsedFormula | None:
    try:
        return parse_formula(text)
    except (ArithmeticError, ValueError):
        return None


def _formula_candidates(query: str, aliases: AliasTable) -> list[str]:
    candidates: list[str] = []
    query = normalize_material_query(query)
    for match in chain(_FORMULA_CANDIDATE.finditer(query), _OTHER_FORMULA_CANDIDATE.finditer(query)):
        text = match.group().strip().rstrip(_TRAILING)
        # Trim prose wrapping only; never drop a balanced formula's terminal group.
        while text.endswith(")") and text.count(")") > text.count("("):
            text = text[:-1]
        while text.endswith("]") and text.count("]") > text.count("["):
            text = text[:-1]
        # Curated abbreviations and electrochemical plot types are not unparsed
        # chemical formulas merely because their letters also spell elements.
        if aliases.lookup(text) or text.casefold() in {"nasicon", "cv"}:
            continue
        sodium_or_lithium = text[:2].casefold() in {"na", "li"}
        has_number = any(character.isdigit() for character in text)
        formula_shaped = (sodium_or_lithium and text.casefold() != "nasicon"
                          and any(character.isupper() for character in text[2:]))
        elements = re.findall(r"[A-Z][a-z]?", text)
        other_formula = len(elements) >= 2 and all(element in ELEMENTS for element in elements)
        if text not in candidates and (formula_shaped or other_formula or has_number and sodium_or_lithium):
            candidates.append(text)
    return candidates


def _unit_vector(vector: object) -> list[float] | None:
    if not isinstance(vector, Sequence) or isinstance(vector, str | bytes) or not vector:
        return None
    if any(not isinstance(value, Real) or isinstance(value, bool) or not math.isfinite(value) for value in vector):
        return None
    # Scaling first avoids overflow for large, otherwise valid finite components.
    scale = max(abs(value) for value in vector)
    if not scale:
        return None
    scaled = [float(value / scale) for value in vector]
    norm = math.sqrt(sum(value * value for value in scaled))
    return [value / norm for value in scaled]


def _cosine(left: Sequence[float], right: Sequence[float]) -> float:
    left_unit, right_unit = _unit_vector(left), _unit_vector(right)
    if left_unit is None or right_unit is None or len(left_unit) != len(right_unit):
        return 0.0
    return max(-1.0, min(1.0, sum(a * b for a, b in zip(left_unit, right_unit, strict=True))))


def _valid_matrix(value: object, rows: int) -> list[list[float]] | None:
    if not isinstance(value, Sequence) or isinstance(value, str | bytes) or len(value) != rows:
        return None
    normalized = [_unit_vector(row) for row in value]
    if any(row is None for row in normalized) or not normalized:
        return None
    matrix = [row for row in normalized if row is not None]
    return matrix if len({len(row) for row in matrix}) == 1 else None


class VectorMaterialLinker:
    """Nearest material label above a cosine threshold (third linking level).

    ``embed`` is injected; the optional production adapter only loads an explicit local
    model. Invalid or ambiguous results never become material identities.
    """

    def __init__(
        self,
        labels: Iterable[str],
        embed: Callable[[list[str]], list[list[float]]],
        *,
        threshold: float = DEFAULT_VECTOR_THRESHOLD,
        max_labels: int = 5000,
    ) -> None:
        self._labels = [label for label in dict.fromkeys(labels) if isinstance(label, str) and label.strip()]
        if not isinstance(max_labels, int) or isinstance(max_labels, bool) or not 0 < len(self._labels) <= max_labels:
            self._labels = []
        self._embed = embed
        self._threshold = threshold
        self._matrix: list[list[float]] | None = None
        self._matrix_attempted = False

    def _ensure_matrix(self) -> None:
        if not self._matrix_attempted and self._labels:
            self._matrix_attempted = True
            self._matrix = _valid_matrix(self._embed(self._labels), len(self._labels))

    def link(self, query: str) -> LinkedEntity | None:
        if (not query.strip() or not self._labels or not isinstance(self._threshold, Real)
                or isinstance(self._threshold, bool) or not math.isfinite(self._threshold)
                or not 0 < self._threshold <= 1):
            return None
        try:
            self._ensure_matrix()
            if self._matrix is None:
                return None
            query_matrix = _valid_matrix(self._embed([query]), 1)
        except Exception as error:  # noqa: BLE001 - an optional encoder cannot change deterministic retrieval
            report_degradation("graph_entity_linker", "encoding_failed", error)
            return None
        if query_matrix is None or len(query_matrix[0]) != len(self._matrix[0]):
            return None
        query_vector = query_matrix[0]
        scored = sorted(((_cosine(query_vector, vector), label)
                         for vector, label in zip(self._matrix, self._labels, strict=True)), reverse=True)
        if not scored:
            return None
        score, label = scored[0]
        if score < self._threshold or (len(scored) > 1 and math.isclose(score, scored[1][0], abs_tol=1e-12)):
            return None
        return _linked_formula(label, label, "vector", score=round(score, 4))


def link_query(
    query: str,
    aliases: AliasTable | None = None,
    *,
    vector_linker: VectorMaterialLinker | None = None,
) -> LinkedQuery:
    """Resolve the materials a question mentions, most precise level first."""
    linked = LinkedQuery()
    seen: set[str] = set()

    def _add(entity: LinkedEntity) -> None:
        key = (entity.formula or entity.mention).strip().lower()
        if not key or key in seen:
            return
        seen.add(key)
        linked.entities.append(entity)

    query = normalize_material_query(query)
    table = aliases or AliasTable()
    for alias, formula in table.aliases.items():
        if _cached_alias_regex(alias).search(query):
            _add(_linked_formula(alias, formula, "alias"))

    for text in _formula_candidates(query, table):
        entity = _linked_formula(text, text, "formula")
        if entity.composition is None:
            linked.invalid_formula = True
        else:
            linked.formula_constraints.append(entity)
            _add(entity)

    if vector_linker is not None and not linked.entities and not linked.invalid_formula:
        entity = vector_linker.link(query)
        if entity is not None:
            _add(entity)

    return linked


def link_query_entities(query: str, aliases: AliasTable | None = None) -> list[str]:
    """Surface forms for string-based graph matching (alias expansions + canonical formulas)."""
    return link_query(query, aliases).terms


@lru_cache(maxsize=1024)
def _parsed(text: str) -> ParsedFormula | None:
    return parse_material_formula(text)


def material_matches(entity: str, label: str, *, tolerance: float = 0.02) -> bool:
    """True when a query mention and a node label denote the same material.

    String containment first (cheap and catches abbreviations), then composition identity
    with the same tolerance the build side uses, so ``Na2/3...`` matches ``Na0.67...``.
    """
    if not entity or not label:
        return False
    entity_lower = entity.lower()
    label_lower = label.lower()
    if entity_lower in label_lower or label_lower in entity_lower:
        return True

    left = _parsed(entity)
    right = _parsed(label)
    if left is None or right is None:
        return False
    if set(left.composition) != set(right.composition):
        return False
    return all(
        abs(left.composition[element] - right.composition[element]) <= tolerance
        for element in left.composition
    )


def canonical_or_none(text: str) -> str | None:
    parsed = _parsed(text)
    return composition_to_string(parsed.composition) if parsed else None
