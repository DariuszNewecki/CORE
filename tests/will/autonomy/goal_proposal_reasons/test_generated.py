from __future__ import annotations

from will.autonomy.goal_proposal_reasons import goal_run_ref


# ID: 1f1bea9c-3e7a-40a8-916f-0d4206f6342b
def test_goal_run_ref():
    assert goal_run_ref("abc123") == "goal_run.abc123"
