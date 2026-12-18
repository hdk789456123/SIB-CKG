"""Text2Cypher tool: question -> guarded read-only Cypher -> rows with evidence (plan v2, R4).

Flow: LLM drafts Cypher from the ontology schema and few-shot examples -> ``guard_cypher``
-> execute in a READ session with timeout. If the draft is rejected or the query errors,
the error is fed back once for a repair attempt; if that fails too, the caller falls back
to a parameterized template (``query_templates``). Every outcome is recorded so the thesis
can report executability and fallback rates.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Protocol

from backend.infrastructure.ai.model_usage import UsagePersistenceError
from backend.infrastructure.graph.ontology import schema_description
from backend.infrastructure.ingestion.llm_extraction.client import CompletionBackend, call_json
from backend.infrastructure.tools.cypher_guard import CypherRejected, guard_cypher
from backend.infrastructure.tools.query_templates import MEASUREMENT_RETURN_EVIDENCE

_EXAMPLE_RETURN = " ".join(MEASUREMENT_RETURN_EVIDENCE.split())
FEW_SHOT = "\n\n".join(
    (
        "Examples:\nQ: Which O3 layered oxides deliver more than 150 mAh/g at 1C?\n"
        + json.dumps(
            {
                "cypher": "MATCH (m:Material {family: 'layered_oxide'})-[:HAS_MEASUREMENT]->"
                "(x:Measurement {property: 'specific_capacity'}) WHERE x.value > 150 AND x.c_rate = 1 "
                "AND toLower(coalesce(m.structure_type, '')) CONTAINS 'o3' "
                + _EXAMPLE_RETURN
                + " ORDER BY value DESC LIMIT 50",
            }
        ),
        "Q: What capacity retention after 1000 cycles has been reported for Ti-doped materials?\n"
        + json.dumps(
            {
                "cypher": "MATCH (m:Material)-[:DOPED_WITH]->(:Element {symbol: 'Ti'}) "
                "MATCH (m)-[:HAS_MEASUREMENT]->(x:Measurement {property: 'capacity_retention'}) "
                "WHERE x.cycle_number >= 1000 " + _EXAMPLE_RETURN + " LIMIT 50",
            }
        ),
    )
)

SYSTEM_PROMPT = f"""You translate questions about sodium-ion battery cathode data into ONE read-only
Cypher query for Neo4j. Use only this schema:

{schema_description()}

Rules:
- Match material through (m:Material)-[:HAS_MEASUREMENT]->(x:Measurement), using
  m.label, m.formula, m.canonical or m.mentions. Never filter x.material_mention.
- Read-only: MATCH / OPTIONAL MATCH / WHERE / WITH / RETURN / ORDER BY / LIMIT only.
- Units are fixed: capacity mAh/g, retention %, voltage V, current density mA/g.
- For each measurement row, return the aliased material, property, value, unit, all six
  condition fields, material_id, measurement_id, paper_id, publication_id, doi,
  evidence_id, chunk_id, grounding_status, confidence, claim_support, data_origin,
  training_eligible and source-row identity fields, as in the examples. Preserve blank,
  null, false and unknown provenance values exactly; they are not permission to mark a
  candidate verified.
- Use the SUPPORTED_BY relationship's quote as evidence. Evidence.quotes aggregates
  different measurements; use it only when the list contains exactly one quote.
- Keep cycle_number and temperature_C as those exact aliases. Missing conditions stay null.
- Aggregate statistics are routed to a fixed source-bearing template outside this model.
  Return {{"cypher": null}} for count/mean/min/max aggregation requests.
- If the question cannot be answered from this schema, return {{"cypher": null}}.
Output a JSON object {{"cypher": "..."}} and nothing else.

{FEW_SHOT}"""


class GraphReader(Protocol):
    def read(
        self, cypher: str, parameters: dict[str, Any] | None = None, *, timeout_s: float = 10.0
    ) -> list[dict[str, Any]]: ...


@dataclass
class Text2CypherResult:
    question: str
    cypher: str | None
    rows: list[dict[str, Any]] = field(default_factory=list)
    status: str = ""  # ok | unanswerable | invalid_output | rejected | error
    attempts: int = 0
    errors: list[str] = field(default_factory=list)


class Text2Cypher:
    def __init__(
        self,
        backend: CompletionBackend,
        reader: GraphReader,
        *,
        max_repairs: int = 1,
        row_validator=None,
    ) -> None:
        self._backend = backend
        self._reader = reader
        self._max_repairs = max_repairs
        self._row_validator = row_validator

    async def run(self, question: str) -> Text2CypherResult:
        result = Text2CypherResult(question=question, cypher=None)
        prompt = f"Q: {question}"
        for _ in range(self._max_repairs + 1):
            result.attempts += 1
            try:
                payload, _, _ = await call_json(self._backend, SYSTEM_PROMPT, prompt)
            except UsagePersistenceError:
                raise
            except Exception as error:  # noqa: BLE001 - same bounded logical repair loop
                result.status = "error"
                result.errors.append(f"{type(error).__name__}: {str(error)[:300]}")
                prompt = f"Q: {question}\nPrevious attempt failed. Return a corrected JSON object."
                continue
            if "cypher" not in payload:
                invalid_reason = "expected a JSON object with a cypher key"
            elif payload["cypher"] is None:
                result.status = "unanswerable"
                result.cypher = None
                result.rows = []
                return result
            elif not isinstance(payload["cypher"], str) or not payload["cypher"].strip():
                invalid_reason = "cypher must be a nonempty string or explicit null"
            else:
                invalid_reason = None
            if invalid_reason:
                result.status = "invalid_output"
                result.errors.append(f"invalid_output: {invalid_reason}")
                return result
            draft = payload["cypher"]
            try:
                guarded = guard_cypher(draft)
                result.cypher = guarded.cypher
                result.rows = self._reader.read(guarded.cypher)
                if self._row_validator is not None:
                    self._row_validator(result.rows)
                result.status = "ok"
                return result
            except CypherRejected as error:
                result.status = "rejected"
                result.errors.append(f"rejected: {error}")
                feedback = f"rejected by the safety guard: {error}"
            except Exception as error:  # noqa: BLE001 - database errors are fed back to the model
                result.status = "error"
                result.errors.append(f"{type(error).__name__}: {str(error)[:300]}")
                feedback = f"database error: {str(error)[:300]}"
            prompt = (
                f"Q: {question}\nYour previous query:\n{json.dumps(str(draft))}\n"
                f"failed ({feedback}). Return a corrected JSON object."
            )
        return result
