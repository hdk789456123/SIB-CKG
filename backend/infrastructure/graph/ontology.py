"""Knowledge-graph ontology v2 (plan v2, R3 / ADR-4).

Measurements are reified as nodes because a performance value is an n-ary fact:
(material, property, value, current density / C-rate, voltage window, cycle, temperature,
evidence). Storing it as a material attribute would lose every condition.

    (Material)-[:HAS_MEASUREMENT]->(Measurement)-[:SUPPORTED_BY]->(Evidence)-[:FROM]->(Publication)
    (Material)-[:REPORTED_IN]->(Publication)
    (Material)-[:CONTAINS {amount}]->(Element)
    (Material)-[:DOPED_WITH]->(Element)
    (Material)-[:BELONGS_TO]->(Family)
    (Material)-[:SYNTHESIZED_BY]->(Method)
"""

from __future__ import annotations

ONTOLOGY_VERSION = "kg-v2.0"

NODE_LABELS: dict[str, str] = {
    "Publication": "pub_id",
    "Material": "material_id",
    "Measurement": "measurement_id",
    "Evidence": "evidence_id",
    "Element": "symbol",
    "Family": "name",
    "Method": "method_id",
}

RELATIONSHIPS: dict[str, tuple[str, str]] = {
    "HAS_MEASUREMENT": ("Material", "Measurement"),
    "SUPPORTED_BY": ("Measurement", "Evidence"),
    "FROM": ("Evidence", "Publication"),
    "REPORTED_IN": ("Material", "Publication"),
    "CONTAINS": ("Material", "Element"),
    "DOPED_WITH": ("Material", "Element"),
    "BELONGS_TO": ("Material", "Family"),
    "SYNTHESIZED_BY": ("Material", "Method"),
}

CONSTRAINTS: tuple[str, ...] = tuple(
    f"CREATE CONSTRAINT {label.lower()}_{key} IF NOT EXISTS FOR (n:{label}) REQUIRE n.{key} IS UNIQUE"
    for label, key in NODE_LABELS.items()
) + (
    "CREATE INDEX measurement_property IF NOT EXISTS FOR (x:Measurement) ON (x.property)",
    "CREATE INDEX material_family IF NOT EXISTS FOR (m:Material) ON (m.family)",
    "CREATE INDEX material_canonical IF NOT EXISTS FOR (m:Material) ON (m.canonical)",
)


def schema_description() -> str:
    """Compact schema text for Text2Cypher prompts (R4)."""
    lines = ["Node labels (key property):"]
    lines += [f"  (:{label} {{{key}}})" for label, key in NODE_LABELS.items()]
    lines += [
        "Measurement properties: property (specific_capacity | capacity_retention | average_voltage |",
        "  initial_coulombic_efficiency | energy_density | diffusion_coefficient), value, unit,",
        "  current_density_mA_g, c_rate, voltage_low_V, voltage_high_V, cycle_number, temperature_C,",
        "  grounding_status, confidence, claim_support, data_origin, training_eligible,",
        "  measurement_identity, source_input_sha256, source_line_number, source_record_sha256",
        "  material_mention, sample_key, source_record_json (raw source row; not a validated scientific claim)",
        "Material properties: label, formula, canonical, family (layered_oxide | polyanion | pba | ...),",
        "  structure_type, resolution, mentions",
        "Evidence properties: quotes (aggregate list for a chunk), modality (text | table | caption), chunk_id",
        "SUPPORTED_BY relationship property: quote (the original quote for this measurement)",
        "Material matching MUST JOIN (m:Material)-[:HAS_MEASUREMENT]->(x:Measurement).",
        "Match m.label / m.formula / m.canonical / m.mentions, never x.material_mention.",
        "material_mention is legacy source metadata only; absent in v2.0; not a query field.",
        "Publication properties: title, doi, year",
        "Relationships:",
    ]
    lines += [f"  (:{a})-[:{name}]->(:{b})" for name, (a, b) in RELATIONSHIPS.items()]
    return "\n".join(lines)
