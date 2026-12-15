"""Deterministic offline retrieval over the v2 Measurement/Evidence JSONL graph.

This is an opt-in sidecar, independent of Neo4j. Material anchors
use the existing alias/formula linker; adjacent measurement/evidence nodes supply values,
conditions and quotations, and their FROM edge supplies the original publication.
Optional query-side vector recall selects existing Material IDs without changing graph
identity or evidence. It is lazy and never replaces an explicit constraint.
"""

from __future__ import annotations

import json
import re
from collections import OrderedDict, defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from langchain_core.documents import Document

from backend.domain.cathode_taxonomy import CATHODE_FAMILY_ALIASES
from backend.infrastructure.diagnostics import report_degradation
from backend.infrastructure.graph.entity_linking import (
    DEFAULT_VECTOR_THRESHOLD,
    LinkedQuery,
    VectorMaterialLinker,
    link_query,
    normalize_material_query,
    parse_material_formula,
)
from backend.infrastructure.graph.entity_resolution import AliasTable
from backend.infrastructure.graph.source_measurements import SOURCE_MEASUREMENT_IDENTITY
from backend.infrastructure.ingestion.llm_extraction.schemas import CONDITION_FIELDS
from backend.infrastructure.retrieval.graph_entity_linking import EmbedderFactory, TextEmbedder

_FAMILIES = {
    "layered oxide": "layered_oxide",
    "polyanionic compound": "polyanion",
    "prussian blue analog": "pba",
}
_EXPLICIT_SOURCE = re.compile(
    r"(?<!\w)P(?:\d+|_[A-Za-z0-9]+)(?!\w)|\b10\.\d{4,9}/\S+", re.IGNORECASE
)
_SOURCE_OR_FAMILY = re.compile(
    r"\b(?:paper|publication|article|study|doi|nasicon|olivine|spinel|perovskite)\b|论文|文献",
    re.IGNORECASE,
)
_MATERIAL_DESCRIPTION = re.compile(
    r"\b(?:vanadium|iron|manganese|nickel|cobalt|copper|titanium|magnesium|zinc|"
    r"phosphate|fluorophosphate|cyanide|hexacyanoferrate|ferricyanide|ferrocyanide|"
    r"rhombohedral|monoclinic|tunnel|framework)\b|钒|锰|镍|钴|铁|铜|磷酸|氰|框架|单斜|隧道",
    re.IGNORECASE,
)


@dataclass
class _VectorCandidates:
    linker: VectorMaterialLinker
    material_ids: dict[str, str]
    source: object  # retains injected callable identity while its id participates in a key


@dataclass
class GraphSnapshot:
    nodes: dict[str, dict[str, Any]]
    outgoing: dict[str, list[dict[str, Any]]]
    incoming: dict[str, list[dict[str, Any]]]
    aliases: AliasTable
    identity: tuple[object, ...]
    source_samples: dict[str, set[str]] = field(default_factory=dict)
    vector_cache: OrderedDict[object, _VectorCandidates] = field(default_factory=OrderedDict)


def _stamp(path: Path) -> tuple[int, int]:
    stat = path.stat()
    return stat.st_mtime_ns, stat.st_size


@lru_cache(maxsize=2)
def _load_snapshot(
    directory: str,
    nodes_stamp: tuple[int, int],
    edges_stamp: tuple[int, int],
    aliases_path: str,
    aliases_stamp: tuple[int, int] | None,
) -> GraphSnapshot:
    identity = (directory, nodes_stamp, edges_stamp, aliases_path, aliases_stamp)
    graph_dir = Path(directory)
    nodes = {
        str(row["id"]): row
        for line in (graph_dir / "nodes.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip() and isinstance(row := json.loads(line), dict)
    }
    outgoing: dict[str, list[dict[str, Any]]] = defaultdict(list)
    incoming: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for line in (graph_dir / "edges.jsonl").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        edge = json.loads(line)
        if edge["source"] not in nodes or edge["target"] not in nodes:
            continue
        outgoing[edge["source"]].append(edge)
        incoming[edge["target"]].append(edge)
    samples: dict[str, set[str]] = defaultdict(set)
    for node_id, node in nodes.items():
        if (
            node.get("_label") == "Measurement"
            and node.get("measurement_identity") == SOURCE_MEASUREMENT_IDENTITY
        ):
            mention = " ".join(str(node.get("material_mention") or "").split())
            if mention:
                samples[mention].add(node_id)
    return GraphSnapshot(
        nodes,
        dict(outgoing),
        dict(incoming),
        AliasTable.load(Path(aliases_path)),
        identity,
        dict(samples),
    )


def _vector_material(
    snapshot: GraphSnapshot,
    query: str,
    *,
    embedder: TextEmbedder | None,
    factory: EmbedderFactory | None,
    config_key: object | None,
    threshold: float,
) -> tuple[str, float] | None:
    source = embedder if embedder is not None else factory
    if source is None:
        return None
    key = (snapshot.identity, config_key if config_key is not None else id(source), threshold)
    try:
        candidates = snapshot.vector_cache.get(key)
        if candidates is None:
            # A repeated display label cannot choose an identity. Do not collapse or
            # broaden multiple graph materials by their labels or compositions.
            by_label: dict[str, list[tuple[str, str]]] = defaultdict(list)
            for node_id, node in snapshot.nodes.items():
                if node.get("_label") != "Material":
                    continue
                label = str(node.get("label") or node.get("formula") or "").strip()
                if label:
                    by_label[label.casefold()].append((label, node_id))
            material_ids = {rows[0][0]: rows[0][1] for rows in by_label.values() if len(rows) == 1}
            if not material_ids:
                return None
            encoder = embedder if embedder is not None else factory()  # type: ignore[misc]
            if encoder is None:
                report_degradation("graph_entity_linker", "encoder_unavailable")
                return None
            candidates = _VectorCandidates(
                VectorMaterialLinker(
                    material_ids,
                    encoder,
                    threshold=threshold,
                    max_labels=max(5000, len(material_ids)),
                ),
                material_ids,
                source,
            )
            snapshot.vector_cache[key] = candidates
            while len(snapshot.vector_cache) > 2:
                snapshot.vector_cache.popitem(last=False)
        snapshot.vector_cache.move_to_end(key)
        selected = candidates.linker.link(query)
        if selected is not None and selected.mention in candidates.material_ids:
            return candidates.material_ids[selected.mention], selected.score
    except Exception as error:  # noqa: BLE001 - unavailable optional model leaves deterministic retrieval intact
        report_degradation("graph_entity_linker", "vector_fallback_failed", error)
        return None
    return None


def _contains_term(query: str, term: str) -> bool:
    # Alphanumeric boundaries avoid NVP matching NVPMO; Chinese suffixes remain valid.
    return bool(term.strip()) and bool(
        re.search(
            rf"(?<![A-Za-z0-9]){re.escape(term.strip())}(?![A-Za-z0-9])", query, re.IGNORECASE
        )
    )


def _material_matches(
    query: str,
    node: dict[str, Any],
    terms: list[str],
    families: set[str],
    compositions: list[dict[str, float]],
    aliases: AliasTable,
) -> bool:
    labels = [str(node.get(name) or "") for name in ("label", "formula", "canonical")]
    labels += [str(mention) for mention in node.get("mentions", [])]
    if compositions:
        # A complete composition is an explicit material constraint. Legacy substring
        # matching would let the canonical element "Na" match every Na-containing
        # formula, so neither short mentions nor family hints may broaden this branch.
        parsed = [
            value
            for name in ("formula", "canonical")
            if (value := parse_material_formula(str(node.get(name) or ""))) is not None
        ]
        if not parsed:
            parsed = [
                value
                for label in labels
                if (value := parse_material_formula(aliases.lookup(label) or label)) is not None
            ]
        return any(
            set(expected) == set(actual.composition)
            and all(
                abs(expected[element] - actual.composition[element]) <= 0.02 for element in expected
            )
            for expected in compositions
            for actual in parsed
        )
    if any(_contains_term(query, label) for label in labels):
        return True
    if any(_contains_term(label, term) for term in terms for label in labels if label):
        return True
    return node.get("family") in families


def _property_intents(query: str) -> list[str]:
    """Resolve requested measurement types before the graph's file order applies top_k."""
    patterns = (
        ("capacity_retention", r"\b(?:capacity[\s_-]+)?retention\b|容量保持率|保持率"),
        ("initial_coulombic_efficiency", r"\bcoulombic\s+efficiency\b|\bICE\b|库仑效率"),
        ("energy_density", r"\benergy[\s_-]+density\b|能量密度"),
        ("diffusion_coefficient", r"\bdiffusion(?:\s+coefficient)?\b|扩散系数"),
        ("specific_capacity", r"\b(?:specific[\s_-]+)?capacit(?:y|ies)\b|mAh/g|比容量|容量"),
        ("average_voltage", r"\b(?:average\s+(?:discharge\s+)?)?voltage\b|平均(?:放电)?电压|电压"),
    )
    matches = [
        (name, match)
        for name, pattern in patterns
        if (match := re.search(pattern, query, re.IGNORECASE)) is not None
    ]
    retention = next((match for name, match in matches if name == "capacity_retention"), None)
    selected = []
    for name, match in matches:
        if (
            name == "specific_capacity"
            and retention
            and retention.start() <= match.start() < retention.end()
        ):
            continue  # "capacity retention" asks for retention, not specific capacity.
        coordinated = re.search(
            r"(?:\band|\bor|和|与|、)\s*$", query[: match.start()], re.IGNORECASE
        ) or re.match(r"\s*(?:and\b|or\b|和|与|、)", query[match.end() :], re.IGNORECASE)
        if (
            name == "average_voltage"
            and len(matches) > 1
            and not re.search(r"average|平均", match.group(), re.IGNORECASE)
            and not coordinated
        ):
            continue  # "high voltage capacity" uses voltage as context, not the target.
        selected.append((match.start(), name))
    return [name for _, name in sorted(selected)]


def _publication_ids(snapshot: GraphSnapshot, query: str) -> set[str]:
    matched: set[str] = set()
    for node_id, node in snapshot.nodes.items():
        if node.get("_label") != "Publication":
            continue
        if any(
            _contains_term(query, str(node.get(name) or "")) for name in ("_key", "title", "doi")
        ):
            matched.add(node_id)
    return matched


def _unknown_explicit_source(snapshot: GraphSnapshot, query: str) -> bool:
    known = {
        str(node.get(name) or "").strip().casefold()
        for node in snapshot.nodes.values()
        if node.get("_label") == "Publication"
        for name in ("_key", "doi")
    }
    return any(
        match.group().rstrip(".,;:?!，。；：？！").casefold() not in known
        for match in _EXPLICIT_SOURCE.finditer(query)
    )


def _source_sample_constraints(
    snapshot: GraphSnapshot,
    query: str,
    publications: set[str],
    *,
    entity_resolution_enabled: bool = True,
) -> tuple[set[str] | None, str, bool]:
    """Exact source labels precede global aliases, without merging sample identities.

    Chemical formulas remain composition queries. Lowercase labels (e.g. pristine)
    require a publication or explicit quotes. Case/punctuation are significant, as in
    the source sample key. A shorter label inside a known longer label is not selected;
    unknown slash/hyphen suffixes cannot silently resolve to the unmodified sample.
    """
    matches: list[tuple[int, int, str]] = []
    partial: list[tuple[int, int]] = []
    family_terms = {
        term.casefold()
        for name, aliases in CATHODE_FAMILY_ALIASES.items()
        for term in (name, *aliases)
    }
    for mention in snapshot.source_samples:
        if mention not in query or not any(char.isalpha() for char in mention):
            continue
        if mention.casefold() in family_terms:
            continue
        alias_in_label = entity_resolution_enabled and any(
            re.search(rf"(?<![A-Za-z0-9]){re.escape(alias)}(?![A-Za-z0-9])", mention, re.IGNORECASE)
            for alias in snapshot.aliases.aliases
        )
        if not alias_in_label and parse_material_formula(mention) is not None:
            continue
        if (
            not publications
            and mention.islower()
            and not any(f"{quote}{mention}{quote}" in query for quote in ('"', "'"))
        ):
            continue
        for match in re.finditer(rf"(?<![A-Za-z0-9]){re.escape(mention)}(?![A-Za-z0-9])", query):
            start, end = match.span()
            before, after = query[start - 1 : start] if start else "", query[end : end + 1]
            continuation = after in {"/", "_", "+", "-"} or before in {"/", "_", "+", "-"}
            continuation |= after == "." and bool(
                re.match(r"[A-Za-z0-9]", query[end + 1 : end + 2])
            )
            if continuation:
                partial.append((start, end))
            else:
                matches.append((start, end, mention))
    # A partial short label within a complete longer one is expected (NMO/1CeO2).
    if any(
        not any(left <= start and end <= right for left, right, _ in matches)
        for start, end in partial
    ):
        return None, query, True
    if not matches:
        return None, query, False
    matches = [
        (start, end, mention)
        for start, end, mention in matches
        if not any(
            left <= start and end <= right and (left, right) != (start, end)
            for left, right, _ in matches
        )
    ]
    selected = set().union(*(snapshot.source_samples[mention] for _, _, mention in matches))
    if publications:
        papers = {str(snapshot.nodes[node]["_key"]) for node in publications}
        selected = {
            node_id for node_id in selected if snapshot.nodes[node_id].get("paper_id") in papers
        }
    chars = list(query)
    for start, end, _ in matches:
        chars[start:end] = " " * (end - start)
    return selected, "".join(chars), False


def _measurement_documents(
    snapshot: GraphSnapshot,
    material_id: str,
    graph_dir: Path,
    publication_filter: set[str] | None,
    measurement_filter: set[str] | None = None,
) -> list[Document]:
    material = snapshot.nodes[material_id]
    documents: list[Document] = []
    for relation in snapshot.outgoing.get(material_id, []):
        if relation["relation"] != "HAS_MEASUREMENT":
            continue
        measurement_id = relation["target"]
        if measurement_filter is not None and measurement_id not in measurement_filter:
            continue
        measurement = snapshot.nodes[measurement_id]
        if measurement.get("_label") != "Measurement":
            continue
        for support in snapshot.outgoing.get(measurement_id, []):
            if support["relation"] != "SUPPORTED_BY":
                continue
            evidence_id = support["target"]
            evidence = snapshot.nodes[evidence_id]
            if evidence.get("_label") != "Evidence":
                continue
            # The relation quote belongs to this measurement. Node quotes can include
            # several different measurements from the same chunk and must not be mixed.
            quote = str(support.get("quote") or evidence.get("quote") or "").strip()
            if not quote and len(evidence.get("quotes", [])) == 1:
                quote = str(evidence["quotes"][0]).strip()
            if not quote:
                continue
            for source in snapshot.outgoing.get(evidence_id, []):
                if source["relation"] != "FROM":
                    continue
                publication_id = source["target"]
                publication = snapshot.nodes[publication_id]
                if publication.get("_label") != "Publication" or (
                    publication_filter is not None and publication_id not in publication_filter
                ):
                    continue
                paper_id = str(
                    measurement.get("paper_id")
                    or evidence.get("paper_id")
                    or publication.get("_key")
                    or ""
                )
                title = str(publication.get("title") or paper_id)
                conditions = {
                    field: measurement[field]
                    for field in CONDITION_FIELDS
                    if measurement.get(field) is not None
                }
                condition_text = (
                    "; ".join(f"{name}={value}" for name, value in conditions.items()) or "未记录"
                )
                value = measurement.get("value")
                property_name = str(measurement.get("property") or "")
                unit = str(measurement.get("unit") or "")
                source_row = measurement.get("measurement_identity") == SOURCE_MEASUREMENT_IDENTITY
                label = str(
                    (measurement.get("material_mention") if source_row else None)
                    or material.get("label")
                    or material.get("formula")
                    or material_id
                )
                formula = material.get("formula")
                sample_text = ""
                if source_row:
                    # The shared node's normalized composition can omit a coating
                    # suffix. Preserve the source formula instead of attributing the
                    # shared node's display formula to every sample.
                    original = json.loads(measurement.get("source_record_json") or "{}")
                    formula = original.get("formula")
                    if formula:
                        sample_text += f"化学式: {formula}\n"
                    if material.get("formula") and material["formula"] != formula:
                        sample_text += f"图谱归一化成分: {material['formula']}\n"
                    sample_text += f"原始记录行: {measurement['source_line_number']}\n"
                content = (
                    f"材料: {label}\n{sample_text}测量: {property_name}={value} {unit}\n条件: {condition_text}\n"
                    f"原文引文: {quote}\n文献: {title} [paper_id={paper_id}]"
                )
                doi = publication.get("doi")
                if doi:
                    content += f"\nDOI: {doi}"
                documents.append(
                    Document(
                        page_content=content,
                        metadata={
                            "source": str(graph_dir),
                            "source_name": title,
                            "modality": "graph_context",
                            "graph_schema": measurement.get("ontology")
                            or material.get("ontology")
                            or "kg-v2.0",
                            "graph_version": measurement.get("graph_version")
                            or material.get("graph_version"),
                            "material_id": material_id,
                            "material": label,
                            "material_formula": formula,
                            "material_composition": material.get("formula"),
                            "measurement_id": measurement_id,
                            "evidence_id": evidence_id,
                            "publication_id": publication_id,
                            "paper_id": paper_id,
                            "title": title,
                            "doi": doi,
                            "year": publication.get("year"),
                            "chunk_id": evidence.get("chunk_id", ""),
                            "evidence_quote": quote,
                            "evidence_modality": evidence.get("modality", ""),
                            "property": property_name,
                            "value": value,
                            "unit": unit,
                            "conditions": conditions,
                            "grounding_status": measurement.get("grounding_status", ""),
                            "confidence": measurement.get("confidence"),
                            "extraction_run_id": measurement.get("extraction_run_id", ""),
                            **{
                                key: measurement[key]
                                for key in (
                                    "sample_key",
                                    "material_mention",
                                    "measurement_identity",
                                    "source_input_sha256",
                                    "source_line_number",
                                    "source_record_sha256",
                                    "claim_support",
                                )
                                if measurement.get(key) is not None
                            },
                        },
                    )
                )
    return documents


def _literal_entity_match(query: str, term: str) -> bool:
    """Match a literal material surface string without alias/formula normalization."""
    term = " ".join(term.split())
    if not term:
        return False
    formula_like = parse_material_formula(term) is not None
    for match in re.finditer(rf"(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9])", query):
        before = query[match.start() - 1 : match.start()]
        after = query[match.end() : match.end() + 1]
        if formula_like and (before in {"/", "_", "+", "-"} or after in {"/", "_", "+", "-"}):
            continue
        if (
            formula_like
            and after == "."
            and re.match(r"[A-Za-z0-9]", query[match.end() + 1 : match.end() + 2])
        ):
            continue
        return True
    return False


def _literal_material_matches(query: str, node: dict[str, Any]) -> bool:
    terms = [str(node.get(key) or "") for key in ("label", "formula")]
    mentions = node.get("mentions", [])
    if isinstance(mentions, list):
        terms.extend(mention for mention in mentions if isinstance(mention, str))
    return any(_literal_entity_match(query, term) for term in terms)


def _literal_constraints_match(query: str, node: dict[str, Any], constraints: list[str]) -> bool:
    terms = [str(node.get(key) or "") for key in ("label", "formula")]
    return all(
        any(term == constraint and _literal_entity_match(query, term) for term in terms if term)
        for constraint in constraints
    )


def graph_v2_retrieve(
    query: str,
    *,
    graph_dir: Path,
    aliases_path: Path | None = None,
    top_k: int = 5,
    figure_evidence_path: Path | None = None,
    vector_embedder: TextEmbedder | None = None,
    vector_embedder_factory: EmbedderFactory | None = None,
    vector_cache_key: object | None = None,
    vector_threshold: float = DEFAULT_VECTOR_THRESHOLD,
    entity_resolution_enabled: bool = True,
) -> tuple[list[Document], list[str], list[str]]:
    if not query.strip() or top_k <= 0:
        return [], [], []
    graph_dir = graph_dir.resolve()
    aliases_path = aliases_path or graph_dir.parent / "aliases.csv"
    snapshot = _load_snapshot(
        str(graph_dir),
        _stamp(graph_dir / "nodes.jsonl"),
        _stamp(graph_dir / "edges.jsonl"),
        str(aliases_path.resolve()),
        _stamp(aliases_path) if aliases_path.is_file() else None,
    )
    query = " ".join(query.split())
    publications = _publication_ids(snapshot, query)
    if _unknown_explicit_source(snapshot, query):
        return [], [], []
    sample_ids, linking_query, invalid_sample = _source_sample_constraints(
        snapshot,
        query,
        publications,
        entity_resolution_enabled=entity_resolution_enabled,
    )
    if invalid_sample:
        return [], [], []
    if entity_resolution_enabled:
        query = normalize_material_query(query)
    # In the ablation, formulas remain literal query constraints; there is no alias
    # lookup or normalized-composition matching.
    linked = (
        link_query(linking_query, snapshot.aliases) if entity_resolution_enabled else LinkedQuery()
    )
    if linked.invalid_formula:
        return [], [], []
    literal_constraints = []
    if not entity_resolution_enabled:
        for match in re.finditer(
            r"(?<![A-Za-z0-9])(?:Na|Li)[A-Za-z0-9_()[\]./·•*+?\-]*", linking_query
        ):
            term = match.group().rstrip(".,;:?")
            while term.endswith(")") and term.count(")") > term.count("("):
                term = term[:-1]
            literal_constraints.append(term)
    terms = linked.terms if entity_resolution_enabled else []
    compositions = (
        [entity.composition for entity in linked.entities if entity.composition is not None]
        if entity_resolution_enabled
        else []
    )
    families = {
        family
        for canonical, aliases in CATHODE_FAMILY_ALIASES.items()
        if any(_contains_term(query, alias) for alias in (canonical, *aliases))
        and (family := _FAMILIES.get(canonical))
    }
    for constraint in linked.formula_constraints if entity_resolution_enabled else []:
        if not any(
            node.get("_label") == "Material"
            and _material_matches(
                query,
                node,
                [],
                set(),
                [constraint.composition],
                snapshot.aliases,
            )
            for node in snapshot.nodes.values()
        ):
            return [], [], []
    if not entity_resolution_enabled:
        if sample_ids is not None:
            candidates = sorted(
                {
                    edge["source"]
                    for node_id in sample_ids
                    for edge in snapshot.incoming.get(node_id, [])
                    if edge["relation"] == "HAS_MEASUREMENT"
                }
            )
            materials = [
                node_id
                for node_id in candidates
                if _literal_constraints_match(
                    linking_query, snapshot.nodes[node_id], literal_constraints
                )
            ]
        else:
            materials = [
                node_id
                for node_id, node in snapshot.nodes.items()
                if node.get("_label") == "Material"
                and (
                    _literal_material_matches(query, node)
                    or not literal_constraints
                    and families
                    and node.get("family") in families
                )
                and _literal_constraints_match(linking_query, node, literal_constraints)
            ]
        if not materials and sample_ids is None and publications and not literal_constraints:
            materials = list(
                dict.fromkeys(
                    edge["source"]
                    for publication in publications
                    for edge in snapshot.incoming.get(publication, [])
                    if edge["relation"] == "REPORTED_IN"
                    and snapshot.nodes[edge["source"]].get("_label") == "Material"
                )
            )
        if families:
            materials = [
                node_id
                for node_id in materials
                if snapshot.nodes[node_id].get("family") in families
            ]
    elif sample_ids is not None:
        sample_materials = {
            edge["source"]
            for node_id in sample_ids
            for edge in snapshot.incoming.get(node_id, [])
            if edge["relation"] == "HAS_MEASUREMENT"
        }
        materials = [
            node_id
            for node_id in sample_materials
            if (
                not compositions
                or _material_matches(
                    "",
                    snapshot.nodes[node_id],
                    [],
                    set(),
                    compositions,
                    snapshot.aliases,
                )
            )
            and (not families or snapshot.nodes[node_id].get("family") in families)
        ]
        materials.sort()  # deterministic across Python hash seeds
    else:
        materials = [
            node_id
            for node_id, node in snapshot.nodes.items()
            if node.get("_label") == "Material"
            and _material_matches(query, node, terms, families, compositions, snapshot.aliases)
        ]
    if (
        entity_resolution_enabled
        and sample_ids is None
        and not materials
        and publications
        and not compositions
    ):
        materials = list(
            dict.fromkeys(
                edge["source"]
                for publication in publications
                for edge in snapshot.incoming.get(publication, [])
                if edge["relation"] == "REPORTED_IN"
                and snapshot.nodes[edge["source"]].get("_label") == "Material"
            )
        )
    vector_match = None
    if (
        entity_resolution_enabled
        and sample_ids is None
        and not materials
        and not linked.entities
        and not families
        and not publications
        and not _SOURCE_OR_FAMILY.search(query)
        and _MATERIAL_DESCRIPTION.search(query)
    ):
        vector_match = _vector_material(
            snapshot,
            query,
            embedder=vector_embedder,
            factory=vector_embedder_factory,
            config_key=vector_cache_key,
            threshold=vector_threshold,
        )
        if vector_match is not None:
            materials = [vector_match[0]]
    documents: list[Document] = []
    for material_id in materials:
        documents.extend(
            _measurement_documents(
                snapshot, material_id, graph_dir, publications or None, sample_ids
            )
        )
    if vector_match is not None:
        for document in documents:
            document.metadata.update(entity_link_method="vector", entity_link_score=vector_match[1])
    properties = _property_intents(query)
    if properties:
        documents = [doc for doc in documents if doc.metadata["property"] in properties]
        documents.sort(key=lambda doc: properties.index(doc.metadata["property"]))
    entities = list(dict.fromkeys(str(doc.metadata["material"]) for doc in documents[:top_k]))
    # Figure sidecars have publication anchors, but no source sample identity. They
    # cannot be appended to an exact source-sample result without widening its scope.
    if figure_evidence_path is not None and sample_ids is None:
        from backend.infrastructure.retrieval.figure_evidence import search_figure_evidence

        figures = search_figure_evidence(query, figure_evidence_path, top_k=top_k)
        publications_by_paper = {
            str(node.get("_key")): node
            for node in snapshot.nodes.values()
            if node.get("_label") == "Publication"
        }
        for figure in figures:
            publication = publications_by_paper.get(str(figure.metadata["paper_id"]))
            if publication is None or (publications and publication["id"] not in publications):
                continue
            title = str(publication.get("title") or figure.metadata["paper_id"])
            figure.metadata.update(
                {
                    "source_name": title,
                    "title": title,
                    "doi": publication.get("doi"),
                    "year": publication.get("year"),
                    "publication_id": publication["id"],
                }
            )
            figure.page_content = figure.page_content.rsplit("\n文献: ", 1)[0] + f"\n文献: {title}"
        if publications:
            figures = [
                figure
                for figure in figures
                if figure.metadata.get("publication_id") in publications
            ]
        visual_intent = re.search(
            r"\b(?:fig(?:ure)?s?|xrd|gcd|cv|eis|sem|tem|xps|xas|dsc|tga|chart|plot|diffraction|voltammetry)\b|图|衍射|伏安|谱",
            query,
            re.IGNORECASE,
        )
        documents = [*figures, *documents] if visual_intent else [*documents, *figures]
    documents = documents[:top_k]
    return documents, entities, []
