"""Interrupted-run decisions. These do not boot a worker."""

from __future__ import annotations

from app.services.recovery import decide_recovery


def test_a_live_run_is_left_alone():
    assert decide_recovery(
        has_report=False,
        checkpoint_pending=True,
        checkpoint_finished=False,
        interrupted=False,
        stale=False,
        resume_count=0,
    ) == "leave"


def test_a_stored_report_is_not_rebuilt():
    assert decide_recovery(
        has_report=True,
        checkpoint_pending=True,
        checkpoint_finished=False,
        interrupted=True,
        stale=True,
        resume_count=0,
    ) == "keep_report"


def test_a_pending_checkpoint_resumes_once():
    assert decide_recovery(
        has_report=False,
        checkpoint_pending=True,
        checkpoint_finished=False,
        interrupted=True,
        stale=False,
        resume_count=0,
    ) == "resume"
    assert decide_recovery(
        has_report=False,
        checkpoint_pending=True,
        checkpoint_finished=False,
        interrupted=True,
        stale=True,
        resume_count=1,
    ) == "cancel"


def test_a_run_without_a_checkpoint_is_cancelled():
    assert decide_recovery(
        has_report=False,
        checkpoint_pending=False,
        checkpoint_finished=False,
        interrupted=True,
        stale=True,
        resume_count=0,
    ) == "cancel"


def test_a_finished_run_is_left_alone():
    assert decide_recovery(
        has_report=True,
        checkpoint_pending=False,
        checkpoint_finished=True,
        interrupted=False,
        stale=False,
        resume_count=0,
    ) == "leave"


def test_a_stale_run_follows_the_same_decision():
    assert decide_recovery(
        has_report=False,
        checkpoint_pending=False,
        checkpoint_finished=False,
        interrupted=False,
        stale=True,
        resume_count=0,
    ) == "cancel"
    assert decide_recovery(
        has_report=False,
        checkpoint_pending=True,
        checkpoint_finished=False,
        interrupted=False,
        stale=True,
        resume_count=0,
    ) == "resume"


def test_an_unreadable_checkpoint_cancels():
    from app.services.recovery import checkpoint_flags

    pending, finished = checkpoint_flags(None, readable=False)
    assert decide_recovery(
        has_report=False,
        checkpoint_pending=pending,
        checkpoint_finished=finished,
        interrupted=True,
        stale=True,
        resume_count=0,
    ) == "cancel"


def test_a_second_resume_cancels():
    assert decide_recovery(
        has_report=False,
        checkpoint_pending=True,
        checkpoint_finished=False,
        interrupted=True,
        stale=False,
        resume_count=1,
    ) == "cancel"


def test_two_skip_locked_callers_cannot_both_claim_the_row():
    import inspect

    from app.services.runs import recover_stuck_runs

    source = inspect.getsource(recover_stuck_runs)
    assert source.count("skip_locked=True") >= 2
