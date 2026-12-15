"""Conservative identities for unverified, paper-scoped observation sidecars."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def stable_id(*parts: str) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()[:24]


def sample_key(paper_id: str, mention: str) -> str:
    """Only normalize whitespace; punctuation, case and variant suffixes carry identity.

    Empty labels do not identify a sample and must never create measurement associations.
    Evaluation's relaxed mention normalization is deliberately unsuitable for this key.
    """
    normalized = " ".join(mention.split())
    return stable_id(paper_id, normalized) if paper_id.strip() and normalized else ""


def observation_id(paper_id: str, batch_id: str, kind: str, index: int, payload: dict[str, Any]) -> str:
    return stable_id(paper_id, batch_id, kind, str(index), json.dumps(payload, sort_keys=True, ensure_ascii=False))


def legacy_observation(row: dict[str, Any]) -> dict[str, Any]:
    """Keep every merged legacy row unverified, without inventing field provenance."""
    return {
        "observation_id": stable_id("legacy", json.dumps(row, sort_keys=True, ensure_ascii=False)),
        "paper_id": row["paper_id"],
        "sample_key": sample_key(row["paper_id"], row.get("mention", "")),
        "mention": row.get("mention", ""),
        "formula": row.get("formula"),
        "family": row.get("family") or "unknown",
        "structure_type": row.get("structure_type"),
        "proposed_dopants": [part.strip() for part in (row.get("dopants") or "").split(";") if part.strip()],
        "synthesis_method": row.get("synthesis_method"),
        "evidence_quote": row.get("evidence_quote") or "",
        "source_match_status": "unavailable_legacy",
        "claim_status": "legacy_unverified",
        "dopant_support_status": "not_assessed",
        "source": row.get("source") or "",
    }
