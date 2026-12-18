"""AI-reference scoring must not reuse the human-review acceptance contract."""

import pytest

from scripts.score_figure_types import REVIEW_ENTRY, REVIEW_METHOD, score_rows, wilson


def reference(identity="a", sample="F001", family="pba", label="xrd"):
    return {"image_sha256": identity, "sample_id": sample, "family": family,
            "paper_id": "P001", "human_type": label, "annotator": REVIEW_METHOD,
            "notes": f"可见衍射峰。{REVIEW_ENTRY}"}


def prediction(identity="a", label="xrd"):
    return {"image_sha256": identity, "paper_id": "P001", "description": {"figure_type": label}}


def test_missing_is_wrong_with_family_denominator_and_disclosure():
    report = score_rows([reference(), reference("b", "F017", "polyanion")], [prediction()])
    assert report["accuracy"] == report["coverage"] == 0.5
    assert report["present_only_accuracy"] == 1
    assert report["missing_sample_ids"] == ["F017"]
    assert report["by_family"]["polyanion"]["n"] == 1
    assert report["by_family"]["polyanion"]["accuracy"] == 0
    assert report["by_family"]["polyanion"]["present_only_accuracy"] is None
    assert report["quality_certified"] is report["plan_acceptance_claimed"] is False
    assert report["review_method"] == REVIEW_METHOD
    assert report["review_entry"] == REVIEW_ENTRY


def test_wilson_boundary_and_known_sample():
    assert wilson(0, 0) is None
    assert wilson(0, 100) == pytest.approx([0, 0.03699349820698568])
    assert wilson(88, 100) == pytest.approx([0.8018790057328856, 0.9300059356298053])


@pytest.mark.parametrize("rows,preds", [
    ([reference(), reference()], [prediction()]),
    ([reference()], [prediction(), prediction()]),
    ([reference()], [prediction("outside")]),
    ([reference(label="")], [prediction()]),
    ([reference()], [prediction(label="unknown")]),
    ([reference() | {"annotator": "human"}], [prediction()]),
    ([reference() | {"notes": "未登记"}], [prediction()]),
    ([reference()], [prediction() | {"paper_id": "P002"}]),
])
def test_rejects_identity_and_reference_contract_errors(rows, preds):
    with pytest.raises(ValueError):
        score_rows(rows, preds)
