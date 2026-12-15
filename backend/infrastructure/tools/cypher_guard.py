"""Safety guard for LLM-generated Cypher (plan v2, R4 / ADR-9).

Defence in depth; each layer is independent:

1. static checks on the query text (this module): single statement, no write / admin
   clauses, no procedure calls except an allow-list, no ``LOAD CSV``, only known labels
   and relationship types, bounded result size (``LIMIT`` injected or capped);
2. the query runs in a READ session with a server-side timeout (``Neo4jGraphStore.read``);
3. in production the database user is read-only.

String literals are blanked before keyword checks so ``WHERE m.label = 'CREATE'`` is fine,
while comments are rejected outright (a common way to smuggle a second clause).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from backend.infrastructure.graph.ontology import NODE_LABELS, RELATIONSHIPS

MAX_LIMIT = 200

_STRING = re.compile(r"'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"")
_COMMENT = re.compile(r"//|/\*")
_WRITE = re.compile(
    r"\b(CREATE|MERGE|DELETE|DETACH|SET|REMOVE|DROP|LOAD\s+CSV|FOREACH|GRANT|REVOKE|DENY|"
    r"ALTER|RENAME|TERMINATE|USE)\b",
    re.IGNORECASE,
)
_CALL = re.compile(r"\bCALL\b\s*([A-Za-z_][\w.]*)?", re.IGNORECASE)
_ALLOWED_PROCEDURES = {"db.labels", "db.relationshiptypes", "db.propertykeys"}
_LABEL = re.compile(r"\(\s*\w*\s*:\s*`?([A-Za-z_]\w*)`?")
_REL_TYPE = re.compile(r"\[\s*\w*\s*:\s*`?([A-Za-z_]\w*)`?")
_LIMIT = re.compile(r"\bLIMIT\s+(\$?\w+)\s*$", re.IGNORECASE)
_RETURN = re.compile(r"\bRETURN\b", re.IGNORECASE)


class CypherRejected(ValueError):
    """Raised when a query fails the guard; the message is safe to show to the model."""


@dataclass(frozen=True)
class GuardedQuery:
    cypher: str
    limit: int


def _blank_strings(cypher: str) -> str:
    return _STRING.sub("''", cypher)


def guard_cypher(
    cypher: str, *, max_limit: int = MAX_LIMIT, trusted_parameters: bool = False
) -> GuardedQuery:
    text = (cypher or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:cypher)?\s*|\s*```$", "", text, flags=re.IGNORECASE).strip()
    if not text:
        raise CypherRejected("empty query")
    if len(text) > 4000:
        raise CypherRejected("query too long")
    if _COMMENT.search(_blank_strings(text)):
        raise CypherRejected("comments are not allowed")
    text = text.rstrip().rstrip(";").rstrip()
    bare = _blank_strings(text)
    if ";" in bare:
        raise CypherRejected("only a single statement is allowed")

    write = _WRITE.search(bare)
    if write:
        raise CypherRejected(f"write or admin clause not allowed: {write.group(1).upper()}")
    for match in _CALL.finditer(bare):
        procedure = (match.group(1) or "").lower()
        if procedure not in _ALLOWED_PROCEDURES:
            raise CypherRejected(f"procedure call not allowed: {match.group(1) or 'CALL {subquery}'}")
    if not _RETURN.search(bare):
        raise CypherRejected("query must RETURN results")

    unknown_labels = {label for label in _LABEL.findall(bare) if label not in NODE_LABELS}
    if unknown_labels:
        raise CypherRejected(f"unknown node label(s): {', '.join(sorted(unknown_labels))}")
    unknown_relations = {rel for rel in _REL_TYPE.findall(bare) if rel not in RELATIONSHIPS}
    if unknown_relations:
        raise CypherRejected(f"unknown relationship type(s): {', '.join(sorted(unknown_relations))}")

    limit_match = _LIMIT.search(bare)
    if limit_match is None:
        return GuardedQuery(f"{text}\nLIMIT {max_limit}", max_limit)
    value = limit_match.group(1)
    if not value.isdigit():
        if trusted_parameters and value.startswith("$"):
            return GuardedQuery(text, max_limit)  # server-side templates bind and validate it
        raise CypherRejected("LIMIT must be a literal integer")
    if int(value) > max_limit:
        # LIMIT is the final token, so it is safe to rewrite it on the original text.
        return GuardedQuery(_LIMIT.sub(f"LIMIT {max_limit}", text), max_limit)
    return GuardedQuery(text, int(value))
