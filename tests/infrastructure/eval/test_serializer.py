from backend.domain.evaluation import EvalReport
from backend.infrastructure.eval.runner import RagasSummary
from backend.infrastructure.eval.serializer import serialize_ragas_summary


def test_serialized_api_report_preserves_failure_counts_and_scoring_denominator():
    summary = RagasSummary(
        total_questions=2, successful_questions=1, failed_questions=1,
        rows=[{"question": "failed", "status": "error", "faithfulness": None}],
    )
    payload = EvalReport.model_validate(serialize_ragas_summary(summary)).model_dump()
    assert payload["schema_version"] == 2
    assert payload["successful_questions"] == 1
    assert payload["failed_questions"] == 1
    assert payload["metric_denominator"] == "successful_questions"
    assert payload["rows"][0]["status"] == "error"
    assert payload["rows"][0]["faithfulness"] is None
