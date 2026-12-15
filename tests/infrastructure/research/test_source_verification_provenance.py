from __future__ import annotations

import json
from copy import deepcopy
from types import SimpleNamespace

import pytest
from langchain_core.documents import Document

from backend.infrastructure.research.verification import (
    RegistryJudgeAdapter,
    RegistrySelfRAGAdapter,
    _format_documents,
)


def _source_document(number=1):
    quote = "Same paragraph context. " * 40 + f"Sample {number} spans 1e-12 to 1e-11 cm2/s."
    return Document(page_content="Shared display prefix. " * 50 + quote, metadata={
        "source_name": "A cathode study", "paper_id": "P0594", "publication_id": "Publication:P0594",
        "measurement_id": f"Measurement:source:{number}", "evidence_id": "Evidence:shared",
        "chunk_id": "shared", "material": f"NMO-{number}", "material_mention": f"NMO-{number}",
        "material_formula": "Na0.67MnO2/CeO2", "material_composition": "Na0.67MnO2",
        "sample_key": f"sample-{number}", "property": "diffusion_coefficient", "value": 1e-11,
        "unit": "cm2/s", "conditions": {"temperature_C": 0}, "grounding_status": "pass",
        "evidence_quote": quote, "source_input_sha256": "a" * 64, "source_line_number": number,
        "source_record_sha256": str(number) * 64, "measurement_identity": "source_row_measurement_v1",
        "graph_schema": "kg-source-measurements-v2.2", "graph_version": "source-fixture",
        "claim_support": "not_assessed", "numeric_use_allowed": False,
    })


def test_verifier_preserves_full_quote_and_unassessed_source_metadata():
    doc = _source_document()
    before = deepcopy(doc)
    rendered = _format_documents([doc])
    payload = json.loads(rendered.split("Structured evidence metadata: ", 1)[1])
    for key, value in doc.metadata.items():
        if key != "source_name":
            assert payload.get(key) == value, key
    assert doc == before
    assert payload["evidence_quote"].endswith("Sample 1 spans 1e-12 to 1e-11 cm2/s.")


@pytest.mark.parametrize("adapter", ["judge", "reflection"])
def test_model_adapter_gets_separate_source_records_and_explicit_review_limits(adapter):
    calls = []

    class Registry:
        def is_configured(self, role):
            return True

        def get(self, role, **options):
            def invoke(messages):
                calls.append(messages)
                return SimpleNamespace(content=json.dumps({
                    **({"score": 0, "reason": "Evidence is ambiguous", "evidence_ids": [1]}
                       if adapter == "judge" else {"unsupported_claims": [], "revised_answer": "unchanged"}),
                }))
            return SimpleNamespace(invoke=invoke)

    docs = [_source_document(1), _source_document(2)]
    if adapter == "judge":
        RegistryJudgeAdapter(Registry()).verify(answer="unchanged", documents=docs)
    else:
        RegistrySelfRAGAdapter(Registry()).reflect(query="Compare samples", answer="unchanged", documents=docs)
    assert len(calls) == 1
    system, prompt = (message.content for message in calls[0])
    if adapter == "judge":
        payload = json.loads(prompt)
        assert payload["answer"] == "unchanged"
        prompt = payload["evidence"]
    assert "provenance only" in system
    assert "not_assessed" in system
    assert "range endpoints" in system
    assert "does not certify" in system
    for number in (1, 2):
        assert f'"measurement_id": "Measurement:source:{number}"' in prompt
        assert f'"source_line_number": {number}' in prompt
        assert f"Sample {number} spans 1e-12 to 1e-11 cm2/s." in prompt
    assert prompt.count('"evidence_quote":') == 2


def test_legacy_formatter_still_limits_plain_snippets_without_inventing_source_status():
    document = Document(page_content="x" * 800, metadata={"source_name": "Legacy paper"})
    assert _format_documents([document]) == "[1] source=Legacy paper section=root\n" + "x" * 600
    assert _format_documents([]) == "No evidence."


def test_default_evidence_limit_does_not_leak_hidden_records():
    rendered = _format_documents([_source_document(i) for i in range(1, 8)])
    assert rendered.count("Structured evidence metadata:") == 6
    assert '"source_line_number": 7' not in rendered


def test_legacy_adapter_does_not_add_source_row_instructions():
    prompts = []
    registry = SimpleNamespace(
        is_configured=lambda role: True,
        get=lambda role, **options: SimpleNamespace(invoke=lambda messages: (
            prompts.extend(messages) or SimpleNamespace(content='{"score":0,"reason":"Insufficient evidence","evidence_ids":[]}')
        )),
    )
    RegistryJudgeAdapter(registry).verify(answer="unchanged", documents=[Document(page_content="legacy evidence")])
    assert "Source-row evidence" not in prompts[0].content
