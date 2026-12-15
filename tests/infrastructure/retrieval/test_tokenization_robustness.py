from __future__ import annotations

import pytest

from backend.infrastructure.retrieval.tokenization import tokenize


@pytest.mark.parametrize("raw", ["V0/0", "Na1/0MnO2", "Na0/0MnO2"])
def test_invalid_fraction_keeps_lexical_token_without_crashing_index(raw):
    tokens = tokenize(raw)
    assert raw.lower() in tokens
    assert not any(token.startswith("chem:") for token in tokens)


def test_failure_token_in_actual_scientific_context_does_not_drop_other_terms():
    tokens = tokenize("voltage V0/0 and capacity 130 mAh/g Na3V2(PO4)3")
    assert "v0/0" in tokens and "capacity" in tokens
    assert "chem:Na3O12P3V2" in tokens
