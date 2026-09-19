from backend.domain.evaluation import EvalReport, EvalRow


def test_eval_domain_keeps_summary_and_rows() -> None:
    report = EvalReport(
        faithfulness=0.8,
        answer_relevancy=0.9,
        context_precision=0.7,
        context_recall=0.6,
        total_questions=1,
        llm_used=False,
        mode="hybrid",
        elapsed_total_s=1.2,
        rows=[
            EvalRow(
                question="q",
                answer="a",
                ground_truth="g",
                faithfulness=0.8,
                answer_relevancy=0.9,
                context_precision=0.7,
                context_recall=0.6,
                elapsed_s=1.2,
            )
        ],
    )

    assert report.total_questions == 1
    assert report.rows[0].question == "q"
