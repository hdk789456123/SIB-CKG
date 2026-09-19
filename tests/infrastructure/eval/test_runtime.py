from __future__ import annotations

from backend.infrastructure.eval.runtime import EvalRuntimeState


def test_eval_runtime_state_starts_idle() -> None:
    state = EvalRuntimeState()

    assert state.status() == {"status": "idle", "error": ""}
    assert state.report() is None


def test_eval_runtime_state_rejects_second_start_until_finished() -> None:
    state = EvalRuntimeState()

    assert state.try_start() is True
    assert state.try_start() is False

    state.finish(report={"faithfulness": 0.8})

    assert state.status() == {"status": "done", "error": ""}
    assert state.report() == {"faithfulness": 0.8}


def test_eval_runtime_state_records_failure() -> None:
    state = EvalRuntimeState()

    assert state.try_start() is True

    state.fail(error="boom")

    assert state.status() == {"status": "error", "error": "boom"}
    assert state.report() is None


def test_eval_runtime_state_clears_previous_report_when_restarting() -> None:
    state = EvalRuntimeState()

    assert state.try_start() is True
    state.finish(report={"faithfulness": 0.8})

    assert state.try_start() is True

    assert state.status() == {"status": "running", "error": ""}
    assert state.report() is None


def test_eval_runtime_state_clears_previous_report_when_rerun_fails() -> None:
    state = EvalRuntimeState()

    assert state.try_start() is True
    state.finish(report={"faithfulness": 0.8})

    assert state.try_start() is True
    state.fail(error="boom")

    assert state.status() == {"status": "error", "error": "boom"}
    assert state.report() is None
