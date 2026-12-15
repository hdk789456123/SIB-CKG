"""Separate paper-scoped R4b provenance ontology.

The v2.0 ontology and its shared ``DOPED_WITH`` semantics stay unchanged. Every edge in
this extension represents a candidate observation; graph presence never means verified.
"""

ONTOLOGY_VERSION_R4B = "kg-r4b-v2.1"

R4B_NODE_LABELS: dict[str, str] = {
    "MaterialObservation": "observation_id",
    "ControlObservation": "observation_id",
}

R4B_RELATIONSHIPS: dict[str, tuple[str, str]] = {
    "ABOUT_MATERIAL": ("MaterialObservation", "Material"),
    "OBSERVED_IN": ("MaterialObservation", "Publication"),
    "PROPOSED_DOPANT": ("MaterialObservation", "Element"),
    "LOCATED_IN": ("MaterialObservation", "Evidence"),
    "ASSOCIATED_WITH_MEASUREMENT": ("MaterialObservation", "Measurement"),
    "CONTROL_ABOUT_MATERIAL": ("ControlObservation", "Material"),
    "CONTROL_OBSERVED_IN": ("ControlObservation", "Publication"),
    "CONTROL_LOCATED_IN": ("ControlObservation", "Evidence"),
    "CONTROL_ASSOCIATED_WITH_MEASUREMENT": ("ControlObservation", "Measurement"),
}

