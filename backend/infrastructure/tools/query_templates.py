"""Parameterized Cypher templates for frequent quantitative intents (plan v2, R4).

These are the fallback when Text2Cypher fails or is rejected by the guard, and the
"template" arm of the Text2Cypher-vs-template comparison in the thesis. All are read-only,
fully parameterized (no string interpolation of user input) and return evidence so the
answer can cite it.
"""

from __future__ import annotations

from dataclasses import dataclass

from backend.infrastructure.tools.graph_statistics import AGGREGATE_SCHEMA

# Shared with the Text2Cypher examples. A chunk may contain several measurements;
# only the support edge identifies the quote belonging to this measurement.
MEASUREMENT_RETURN_EVIDENCE = """
OPTIONAL MATCH (x)-[support:SUPPORTED_BY]->(e:Evidence)
OPTIONAL MATCH (e)-[:FROM]->(p:Publication)
RETURN m.label AS material, m.formula AS formula, m.family AS family,
       m.material_id AS material_id, x.measurement_id AS measurement_id,
       x.property AS property, x.value AS value, x.unit AS unit,
       x.value_raw AS value_raw,
       x.current_density_mA_g AS current_density_mA_g, x.c_rate AS c_rate,
       x.voltage_low_V AS voltage_low_V, x.voltage_high_V AS voltage_high_V,
       x.cycle_number AS cycle_number, x.temperature_C AS temperature_C,
       coalesce(p.pub_id, x.paper_id) AS paper_id, p.pub_id AS publication_id,
       p.title AS paper_title, p.doi AS doi, p.year AS year,
       x.grounding_status AS grounding_status, x.confidence AS confidence,
       x.claim_support AS claim_support, x.data_origin AS data_origin,
       x.training_eligible AS training_eligible,
       x.measurement_identity AS measurement_identity,
       x.material_mention AS material_mention, x.sample_key AS sample_key,
       x.source_record_json AS source_record_json,
       x.source_input_sha256 AS source_input_sha256,
       x.source_line_number AS source_line_number,
       x.source_record_sha256 AS source_record_sha256,
       x.extraction_run_id AS extraction_run_id,
       x.graph_version AS graph_version, x.ontology AS ontology,
       CASE WHEN trim(coalesce(support.quote, '')) <> '' THEN support.quote
            WHEN size(e.quotes) = 1 THEN head(e.quotes)
            ELSE null END AS evidence,
       e.evidence_id AS evidence_id, e.chunk_id AS chunk_id,
       e.modality AS evidence_modality, e.page AS page, e.section AS section,
       e.table_id AS table_id, e.figure_id AS figure_id"""


def _projection_map(projection: str) -> str:
    # Split the fixed RETURN list only at top-level commas; coalesce/CASE expressions
    # contain commas too. This is not a parser for model-generated Cypher.
    body = projection.split("RETURN ", 1)[1]
    expressions, start, depth = [], 0, 0
    for index, character in enumerate(body):
        if character in "([":
            depth += 1
        elif character in ")]":
            depth -= 1
        elif character == "," and depth == 0:
            expressions.append(body[start:index])
            start = index + 1
    expressions.append(body[start:])
    fields = []
    for expression in expressions:
        value, alias = expression.strip().rsplit(" AS ", 1)
        fields.append(f"{alias}: {value}")
    return "{" + ", ".join(fields) + "}"


MEASUREMENT_SOURCE_MAP = _projection_map(MEASUREMENT_RETURN_EVIDENCE)
AGGREGATE_MEMBER_MAP = MEASUREMENT_SOURCE_MAP.replace(
    ", source_record_json: x.source_record_json", ""
)
FAMILY_STATISTICS_QUERY = (
    "MATCH (m:Material)-[:HAS_MEASUREMENT]->(x:Measurement {property: $property}) "
    + MEASUREMENT_RETURN_EVIDENCE.split("RETURN ", 1)[0]
    # Multiple supporting Evidence nodes do not create additional measurements.
    + "WITH m, x, support, e, p ORDER BY e.evidence_id "
    "WITH m, x, head(collect({support: support, e: e, p: p})) AS witness "
    "WITH m, x, witness.support AS support, witness.e AS e, witness.p AS p "
    + "WITH m.family AS family, x.property AS property, x.unit AS unit, "
    "count(x) AS n, avg(x.value) AS mean, min(x.value) AS min, max(x.value) AS max, "
    f"collect({AGGREGATE_MEMBER_MAP}) AS source_rows "
    f"RETURN '{AGGREGATE_SCHEMA}' AS aggregate_schema, family, property, unit, "
    "n, mean, min, max, source_rows ORDER BY family, property, unit LIMIT 50"
)

_CONDITION_PARAMETERS = (
    "family",
    "c_rate",
    "current_density_mA_g",
    "voltage_low_V",
    "voltage_high_V",
    "cycle_number",
    "structure_type",
    "min_cycles",
)
_CONDITION_FILTERS = (
    "AND ($family IS NULL OR m.family = $family) "
    "AND ($c_rate IS NULL OR x.c_rate = $c_rate) "
    "AND ($current_density_mA_g IS NULL OR x.current_density_mA_g = $current_density_mA_g) "
    "AND ($voltage_low_V IS NULL OR x.voltage_low_V = $voltage_low_V) "
    "AND ($voltage_high_V IS NULL OR x.voltage_high_V = $voltage_high_V) "
    "AND ($cycle_number IS NULL OR x.cycle_number = $cycle_number) "
    "AND ($min_cycles IS NULL OR x.cycle_number >= $min_cycles) "
    "AND ($structure_type IS NULL OR toLower(m.structure_type) = toLower($structure_type)) "
)


@dataclass(frozen=True)
class QueryTemplate:
    name: str
    description: str
    cypher: str
    parameters: tuple[str, ...]


TEMPLATES: dict[str, QueryTemplate] = {
    template.name: template
    for template in (
        QueryTemplate(
            "source_record_lookup",
            "Source/sample/property lookup with exact requested conditions; unknown fields never match.",
            "MATCH (m:Material)-[:HAS_MEASUREMENT]->(x:Measurement {property: $property}) "
            "WHERE any(alias IN [m.label, m.formula] + coalesce(m.mentions, []) "
            "WHERE toLower(replace(alias, ' ', '')) = $sample) "
            "AND ($material_bindings IS NULL OR any(binding IN $material_bindings WHERE binding.material_id = m.material_id AND binding.paper_id = x.paper_id)) "
            "AND EXISTS { MATCH (x)-[:SUPPORTED_BY]->(:Evidence)-[:FROM]->(pub:Publication) "
            "WHERE toLower(replace(replace(replace(replace(pub.title, ' ', ' '), '‐', '-'), '−', '-'), '–', '-')) = $paper_title } "
            "AND any(condition IN $conditions WHERE "
            "(condition.c_rate IS NULL OR x.c_rate = condition.c_rate) "
            "AND (condition.current_density_mA_g IS NULL OR x.current_density_mA_g = condition.current_density_mA_g) "
            "AND (condition.voltage_low_V IS NULL OR x.voltage_low_V = condition.voltage_low_V) "
            "AND (condition.voltage_high_V IS NULL OR x.voltage_high_V = condition.voltage_high_V) "
            "AND (condition.cycle_number IS NULL OR x.cycle_number = condition.cycle_number) "
            "AND (condition.cycle_number IS NOT NULL OR x.cycle_number IS NULL) "
            "AND (condition.temperature_C IS NULL OR x.temperature_C = condition.temperature_C)) "
            + MEASUREMENT_RETURN_EVIDENCE
            + " ORDER BY measurement_id LIMIT 200",
            ("property", "sample", "paper_title", "conditions", "material_bindings"),
        ),
        QueryTemplate(
            "measurements_of_material",
            "All measurements of one material (by canonical composition or label).",
            "MATCH (m:Material)-[:HAS_MEASUREMENT]->(x:Measurement) "
            "WHERE (m.canonical = $canonical OR toLower(m.label) = toLower($label)) "
            "AND ($property IS NULL OR x.property = $property)"
            + MEASUREMENT_RETURN_EVIDENCE
            + " LIMIT 200",
            ("canonical", "label", "property"),
        ),
        QueryTemplate(
            "filter_by_value_and_condition",
            "Materials whose property exceeds a threshold under optional rate / window limits.",
            "MATCH (m:Material)-[:HAS_MEASUREMENT]->(x:Measurement {property: $property}) "
            "WHERE x.value >= $min_value "
            "AND (coalesce($min_value_inclusive, true) OR x.value > $min_value) "
            + _CONDITION_FILTERS
            + "AND ($min_current_density IS NULL OR x.current_density_mA_g >= $min_current_density) "
            "AND ($max_voltage_high IS NULL OR x.voltage_high_V <= $max_voltage_high)"
            + MEASUREMENT_RETURN_EVIDENCE
            + " ORDER BY value DESC LIMIT $limit",
            (
                "property",
                "min_value",
                "min_value_inclusive",
                *_CONDITION_PARAMETERS,
                "min_current_density",
                "max_voltage_high",
                "limit",
            ),
        ),
        QueryTemplate(
            "top_materials",
            "Best values of a property, optionally within a family and above a cycle count.",
            "MATCH (m:Material)-[:HAS_MEASUREMENT]->(x:Measurement {property: $property}) "
            "WHERE true "
            + _CONDITION_FILTERS
            + MEASUREMENT_RETURN_EVIDENCE
            + " ORDER BY value DESC LIMIT $limit",
            ("property", *_CONDITION_PARAMETERS, "limit"),
        ),
        QueryTemplate(
            "dopant_comparison",
            "Measurements of materials doped with a given element, in a family.",
            "MATCH (m:Material)-[:DOPED_WITH]->(:Element {symbol: $dopant}) "
            "MATCH (m)-[:HAS_MEASUREMENT]->(x:Measurement {property: $property}) "
            "WHERE ($family IS NULL OR m.family = $family)"
            + MEASUREMENT_RETURN_EVIDENCE
            + " LIMIT 200",
            ("dopant", "property", "family"),
        ),
        QueryTemplate(
            "materials_containing_element",
            "Materials containing an element, with their measurements.",
            "MATCH (m:Material)-[:CONTAINS]->(:Element {symbol: $element}) "
            "MATCH (m)-[:HAS_MEASUREMENT]->(x:Measurement) "
            "WHERE ($property IS NULL OR x.property = $property)"
            + MEASUREMENT_RETURN_EVIDENCE
            + " LIMIT 200",
            ("element", "property"),
        ),
        QueryTemplate(
            "family_statistics",
            "All snapshot measurements of one property, grouped by family and unit, with full witnesses.",
            FAMILY_STATISTICS_QUERY,
            ("property",),
        ),
    )
}


# Exact value/unit lookup returns the original measurement plus Publication fields,
# never an invented citation or a derived aggregate. An omitted cycle count requires
# a NULL cycle count: a baseline request must not silently select an aged measurement.
_RECORD_CONDITIONS = (
    "(condition.c_rate IS NULL OR x.c_rate = condition.c_rate) "
    "AND (condition.current_density_mA_g IS NULL OR x.current_density_mA_g = condition.current_density_mA_g) "
    "AND (condition.voltage_low_V IS NULL OR x.voltage_low_V = condition.voltage_low_V) "
    "AND (condition.voltage_high_V IS NULL OR x.voltage_high_V = condition.voltage_high_V) "
    "AND (condition.cycle_number IS NULL OR x.cycle_number = condition.cycle_number) "
    "AND (condition.cycle_number IS NOT NULL OR x.cycle_number IS NULL) "
    "AND (condition.temperature_C IS NULL OR x.temperature_C = condition.temperature_C)"
)
_MATERIAL_BINDING = (
    "any(binding IN $material_bindings WHERE binding.material_id = m.material_id "
    "AND binding.paper_id = x.paper_id) "
)
TEMPLATES["publication_by_measurement"] = QueryTemplate(
    "publication_by_measurement", "Exact reported value and conditions to publication with raw evidence.",
    "MATCH (m:Material)-[:HAS_MEASUREMENT]->(x:Measurement {property: $property}) "
    "WHERE $sample IS NOT NULL AND " + _MATERIAL_BINDING
    + "AND x.unit = $unit AND abs(x.value - $value) <= $value_tolerance "
    + "AND any(condition IN $conditions WHERE " + _RECORD_CONDITIONS + ") "
    + MEASUREMENT_RETURN_EVIDENCE + " ORDER BY publication_id, measurement_id LIMIT 200",
    ("property", "sample", "conditions", "value", "unit", "value_tolerance", "material_bindings"),
)
TEMPLATES["corpus_record_lookup"] = QueryTemplate(
    "corpus_record_lookup", "One literal formula in the corpus; aliases are never expanded across papers.",
    "MATCH (m:Material)-[:HAS_MEASUREMENT]->(x:Measurement {property: $property}) "
    "WHERE any(alias IN [m.label, m.formula] "
    "WHERE toLower(replace(alias, ' ', '')) = $sample) "
    + "AND any(condition IN $conditions WHERE " + _RECORD_CONDITIONS + ") "
    + MEASUREMENT_RETURN_EVIDENCE + " ORDER BY measurement_id LIMIT 200",
    ("property", "sample", "conditions"),
)
TEMPLATES["source_record_comparison"] = QueryTemplate(
    "source_record_comparison", "Return raw records for both conditions, binding a returning point to its own quote.",
    "UNWIND $conditions AS condition "
    "MATCH (m:Material)-[:HAS_MEASUREMENT]->(x:Measurement {property: $property}) "
    "WHERE $sample IS NOT NULL AND " + _MATERIAL_BINDING
    + "AND " + _RECORD_CONDITIONS + " "
    + MEASUREMENT_RETURN_EVIDENCE.split("RETURN ", 1)[0]
    + "WITH m, x, support, e, p, condition "
    "WHERE toLower(replace(replace(replace(replace(p.title, ' ', ' '), '‐', '-'), '−', '-'), '–', '-')) = $paper_title "
    "AND (condition.returning_rate IS NULL OR support.quote =~ condition.returning_pattern) "
    + "RETURN " + MEASUREMENT_RETURN_EVIDENCE.split("RETURN ", 1)[1]
    + " ORDER BY measurement_id LIMIT 200",
    ("property", "sample", "paper_title", "conditions", "material_bindings"),
)


TEMPLATES["listed_record_lookup"] = QueryTemplate(
    "listed_record_lookup", "Raw rows for each explicitly listed source entry, without derived ranking.",
    "UNWIND $entries AS entry "
    "WITH entry, entry.condition AS condition "
    "MATCH (m:Material)-[:HAS_MEASUREMENT]->(x:Measurement {property: $property}) "
    "WHERE any(binding IN entry.material_bindings WHERE binding.material_id = m.material_id "
    "AND binding.paper_id = x.paper_id) AND " + _RECORD_CONDITIONS + " "
    + MEASUREMENT_RETURN_EVIDENCE.split("RETURN ", 1)[0]
    + "WITH m, x, support, e, p, entry "
    "WHERE toLower(replace(replace(replace(replace(p.title, ' ', ' '), '‐', '-'), '−', '-'), '–', '-')) = entry.paper_title "
    + "RETURN " + MEASUREMENT_RETURN_EVIDENCE.split("RETURN ", 1)[1]
    + " ORDER BY measurement_id LIMIT 200",
    ("property", "entries"),
)


def render_parameters(name: str, **values: object) -> dict[str, object]:
    """Fill every declared parameter (missing ones become NULL = 'no filter')."""
    template = TEMPLATES[name]
    unknown = set(values) - set(template.parameters)
    if unknown:
        raise KeyError(f"unknown parameters for {name}: {sorted(unknown)}")
    parameters: dict[str, object] = {
        parameter: values.get(parameter) for parameter in template.parameters
    }
    if "limit" in parameters:
        requested = parameters["limit"]
        parameters["limit"] = (
            min(int(requested), 200) if isinstance(requested, int) and requested > 0 else 20
        )
    return parameters
