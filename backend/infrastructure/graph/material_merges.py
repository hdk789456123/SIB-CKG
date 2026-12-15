"""Offline, source-bound material merge proposals and explicit human approval gates."""
from __future__ import annotations

import hashlib
import json
import math
from collections import Counter
from collections.abc import Callable
from copy import deepcopy
from datetime import datetime
from numbers import Real
from typing import Any

from backend.infrastructure.graph.entity_linking import _valid_matrix
from backend.infrastructure.graph.kg_builder import GraphData
from backend.infrastructure.graph.source_measurements import (
    SOURCE_MEASUREMENT_IDENTITY,
    SOURCE_MEASUREMENT_ONTOLOGY,
)

MERGE_SCHEMA = "source_material_merge_v1"


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode()).hexdigest()


def graph_fingerprint(graph: GraphData) -> str:
    """Bind every original node and edge, independently of dictionary insertion order."""
    h = hashlib.sha256()
    for key, value in sorted(graph.nodes.items()):
        h.update((_canonical(["node", key, value]) + "\n").encode())
    for key, value in sorted(graph.edges.items()):
        h.update((_canonical(["edge", key, value]) + "\n").encode())
    return h.hexdigest()


def _validate_graph(graph: GraphData) -> None:
    for node in graph.nodes.values():
        if node.get("_label") == "Material" and node.get("ontology") != SOURCE_MEASUREMENT_ONTOLOGY:
            raise ValueError("material merges require the source-row graph ontology")
        if node.get("_label") == "Measurement" and node.get("measurement_identity") != SOURCE_MEASUREMENT_IDENTITY:
            raise ValueError("material merges require source-row measurement identity")
    if any(source not in graph.nodes or target not in graph.nodes for source, _, target in graph.edges):
        raise ValueError("graph edge endpoint is missing")


def material_text(node: dict[str, Any]) -> str:
    """Encode existing identity descriptions, never measured outcomes or paper IDs."""
    fields = ("label", "formula", "family", "structure_type")
    if any(node.get(field) is not None and not isinstance(node[field], str) for field in fields):
        raise ValueError("material identity fields must be strings or null")
    return "\n".join(f"{field}: {node.get(field) or ''}" for field in fields)


def _materials(graph: GraphData) -> list[dict[str, Any]]:
    result = []
    for key, node in sorted(graph.nodes.items()):
        if node.get("_label") == "Material":
            text = material_text(node)
            result.append({"id": key, "node": deepcopy(node), "node_sha256": _digest(node),
                           "text": text, "text_sha256": hashlib.sha256(text.encode()).hexdigest()})
    return result


def _parameters(threshold: float, top_k: int) -> None:
    if (isinstance(threshold, bool) or not isinstance(threshold, Real)
            or not math.isfinite(threshold) or not 0 < threshold <= 1):
        raise ValueError("threshold must be finite and in (0, 1]")
    if type(top_k) is not int or not 1 <= top_k <= 100:
        raise ValueError("top_k must be an integer in [1, 100]")


def _candidate_id(row: dict[str, Any], graph_sha: str) -> str:
    return "merge:" + _digest({"schema": MERGE_SCHEMA, "graph_sha256": graph_sha,
        **{k: row[k] for k in ("source_id", "target_id", "source_node_sha256", "target_node_sha256", "score")}})


def rank_candidates(
    materials: list[dict[str, Any]], vectors: Any, graph_sha: str, *, threshold: float, top_k: int,
) -> list[dict[str, Any]]:
    """Rank saved normalized vectors; also used when validating a reviewed package."""
    import numpy as np

    _parameters(threshold, top_k)
    matrix = np.asarray(vectors)
    if (matrix.ndim != 2 or matrix.shape[0] != len(materials) or matrix.dtype.kind not in "fi"
            or (len(materials) and matrix.shape[1] == 0) or not np.isfinite(matrix).all()):
        raise ValueError("invalid embedding matrix")
    if len(materials) and not np.allclose(np.linalg.norm(matrix, axis=1), 1, rtol=0, atol=1e-10):
        raise ValueError("embedding vectors must be normalized")
    targets = [i for i, row in enumerate(materials)
               if row["node"].get("resolution") in {"formula", "alias"} and row["node"].get("canonical")]
    result = []
    # Bounded blocks avoid an all-material square matrix while retaining exact cosine.
    for start in range(0, len(materials), 64):
        scores = matrix[start:start + 64] @ matrix[targets].T
        for offset, score_row in enumerate(scores):
            source = materials[start + offset]
            node = source["node"]
            if node.get("resolution") != "paper_scoped" or node.get("canonical"):
                continue
            family = node.get("family") or "unknown"
            compatible = [(max(-1.0, min(1.0, float(score))), materials[target])
                          for target, score in zip(targets, score_row, strict=True)
                          if family == "unknown" or family == materials[target]["node"].get("family")]
            compatible.sort(key=lambda pair: (-pair[0], pair[1]["id"]))
            for rank, (score, target) in enumerate(compatible[:top_k], 1):
                row = {"source_id": source["id"], "target_id": target["id"],
                       "source_node": deepcopy(node), "target_node": deepcopy(target["node"]),
                       "source_node_sha256": source["node_sha256"], "target_node_sha256": target["node_sha256"],
                       "score": score, "rank": rank, "meets_threshold": score >= threshold,
                       "required_review": False, "human_review_status": "pending"}
                row["candidate_id"] = _candidate_id(row, graph_sha)
                result.append(row)
    result.sort(key=lambda row: (-row["score"], row["source_id"], row["target_id"]))
    for row in [r for r in result if r["meets_threshold"]][:100]:
        row["required_review"] = True
    return result


def propose_merges(
    graph: GraphData, embed: Callable[[list[str]], list[list[float]]], *, threshold: float = 0.90, top_k: int = 3,
) -> dict[str, Any]:
    """Create proposals only. No graph mutation, human decision or formula inference."""
    import numpy as np

    _parameters(threshold, top_k)
    _validate_graph(graph)
    fingerprint = graph_fingerprint(graph)
    materials = _materials(graph)
    matrix = _valid_matrix(embed([row["text"] for row in materials]), len(materials)) if materials else []
    if materials and matrix is None:
        raise ValueError("invalid embedding matrix")
    vectors = matrix if materials else np.empty((0, 0), dtype=float)
    candidates = rank_candidates(materials, vectors, fingerprint, threshold=threshold, top_k=top_k)
    if graph_fingerprint(graph) != fingerprint:
        raise ValueError("graph changed during embedding")
    return {"schema": MERGE_SCHEMA, "graph_sha256": fingerprint, "threshold": threshold, "top_k": top_k,
            "materials": materials, "vectors": vectors, "candidates": candidates,
            "quality_certified": False, "human_review_performed": False}


def _review_identity(row: dict[str, str]) -> None:
    if not isinstance(row.get("reviewer"), str) or not row["reviewer"].strip():
        raise ValueError("completed review requires a reviewer")
    try:
        reviewed = datetime.fromisoformat(row.get("reviewed_at", ""))
    except (TypeError, ValueError) as error:
        raise ValueError("completed review requires an ISO review time") from error
    if reviewed.tzinfo is None or reviewed.utcoffset() is None:
        raise ValueError("review time must include its timezone")


def apply_reviewed_merges(
    graph: GraphData, proposal: dict[str, Any], reviews: list[dict[str, str]], *,
    human_review_authorized: bool = False, support_texts: dict[str, str] | None = None,
) -> tuple[GraphData, list[dict[str, Any]]]:
    """Apply explicit reviewed identities to a copy, preserving all nonmaterial nodes."""
    if human_review_authorized is not True:
        raise PermissionError("human review and merge application are not authorized")
    _validate_graph(graph)
    if proposal.get("schema") != MERGE_SCHEMA or graph_fingerprint(graph) != proposal.get("graph_sha256"):
        raise ValueError("review proposal does not bind the current graph")
    if proposal["materials"] != _materials(graph):
        raise ValueError("proposal material nodes differ from graph")
    ranked = rank_candidates(proposal["materials"], proposal["vectors"], proposal["graph_sha256"],
                             threshold=proposal["threshold"], top_k=proposal["top_k"])
    if ranked != proposal["candidates"]:
        raise ValueError("candidate rankings or source bindings changed")
    candidates = {row["candidate_id"]: row for row in ranked}
    reviewed = {}
    for row in reviews:
        identifier = row.get("candidate_id")
        if identifier not in candidates:
            raise ValueError("unknown review candidate")
        if identifier in reviewed:
            raise ValueError("duplicate review candidate")
        reviewed[identifier] = row
    if any(reviewed.get(row["candidate_id"], {}).get("decision") not in {"accept", "reject"}
           for row in ranked if row["required_review"]):
        raise ValueError("required first-100 review is incomplete")
    mappings = {}
    approvals = {}
    for identifier, row in reviewed.items():
        if not row.get("decision"):
            if any(row.get(k) for k in ("same_material", "reviewer", "reviewed_at", "support_quote", "support_paper_id")):
                raise ValueError("partial review must be completed before application")
            continue
        _review_identity(row)
        if row["decision"] == "reject" and row.get("same_material") == "no":
            continue
        if row["decision"] != "accept" or row.get("same_material") != "yes":
            raise ValueError("review decision must explicitly accept/yes or reject/no")
        candidate = candidates[identifier]
        if not candidate["meets_threshold"]:
            raise ValueError("subthreshold candidate cannot be accepted")
        source, target = candidate["source_id"], candidate["target_id"]
        paper = row.get("support_paper_id", "")
        if (source, "REPORTED_IN", "Publication:" + paper) not in graph.edges:
            raise ValueError("review support must come from the source material's paper")
        quote = row.get("support_quote", "")
        if not isinstance(quote, str) or not quote.strip() or quote not in (support_texts or {}).get(paper, ""):
            raise ValueError("review support quote must occur verbatim in the bound source text")
        if source in mappings:
            raise ValueError("source material has conflicting accepted targets")
        mappings[source] = target
        approvals[source] = deepcopy(row)
    if set(mappings) & set(mappings.values()):
        raise ValueError("chained or cyclic material merges are not supported")
    output = deepcopy(graph)
    output.edges = {}
    audit = [{"source_id": source, "target_id": target, "source_node": deepcopy(graph.nodes[source]),
              "target_node_before": deepcopy(graph.nodes[target]), "review": approvals[source],
              "changed_edges": []} for source, target in sorted(mappings.items())]
    by_source = {row["source_id"]: row for row in audit}
    for key, props in graph.edges.items():
        source, relation, target = key
        new_key = (mappings.get(source, source), relation, mappings.get(target, target))
        if new_key in output.edges and output.edges[new_key] != props:
            raise ValueError("redirected edge attribute conflict")
        output.edges[new_key] = deepcopy(props)
        for endpoint in (source, target):
            if endpoint in by_source:
                by_source[endpoint]["changed_edges"].append({"before": list(key), "after": list(new_key),
                                                            "properties": deepcopy(props)})
    for source, target in sorted(mappings.items()):
        original = output.nodes.pop(source)
        target_node = output.nodes[target]
        target_node.setdefault("reviewed_material_merges", []).append({"source_id": source,
            "source_node_sha256": _digest(original), "review": approvals[source], "schema": MERGE_SCHEMA})
        # Target composition/structure fields are retained; raw source properties live in audit.
    for key, node in graph.nodes.items():
        if node.get("_label") != "Material" and output.nodes.get(key) != node:
            raise ValueError("nonmaterial source record changed")
    output.stats = Counter(graph.stats)
    return output, audit
