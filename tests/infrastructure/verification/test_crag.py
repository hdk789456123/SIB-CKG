from backend.infrastructure.verification.crag import decide_crag


def test_decide_crag_returns_ambiguous_between_thresholds() -> None:
    result = decide_crag(confidence=0.55, high=0.7, low=0.3, refined_docs_count=2)

    assert result.decision == "ambiguous"
    assert result.refined_docs_count == 2


def test_decide_crag_returns_correct_at_high_boundary() -> None:
    result = decide_crag(confidence=0.7, high=0.7, low=0.3)

    assert result.decision == "correct"


def test_decide_crag_returns_ambiguous_at_low_boundary() -> None:
    result = decide_crag(confidence=0.3, high=0.7, low=0.3)

    assert result.decision == "ambiguous"


def test_decide_crag_treats_none_confidence_as_incorrect() -> None:
    result = decide_crag(confidence=None, high=0.7, low=0.3)

    assert result.decision == "incorrect"
