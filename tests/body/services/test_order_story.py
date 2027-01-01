# tests/body/services/test_order_story.py
"""The story of an order, from payloads in the shape CORE writes them (taken from
recorded runs, with the texts shortened)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from api.v1.schemas import OrderStoryResponse
from body.services.order_story import (
    ReleaseCheck,
    commit_to_look_for,
    order_summary,
    tell_order_story,
)


RID = "03710f41-421a-48f3-b106-3b397a9ab8f9"
PID = "ad832ceb-4739-4078-807f-70ac844e7e84"
GOAL = "Fix one fault: the check never reports a file."
PRE, POST, RELEASE = "a" * 40, "b" * 40, "c" * 40
SRC = "src/mind/checks/ruff_format.py"
COST = {"calls": 10, "unpriced": 0, "usd": 0.050187}
CHECKS = {"patch_applies": True, "ruff": True, "tests": True}
SECRETS = ("SECRET-PATCH", "SECRET-TEST-CODE", "SECRET-ANSWER")


def _entry(name: str, payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "subject": f"goal_run.{RID}.{name}",
        "payload": {"run_id": RID, **payload},
        "created_at": "2027-01-01T13:03:16.116873+00:00",
    }


START = _entry(
    "start",
    {
        "goal": GOAL,
        "workflow_type": "code_modification",
        "write": True,
        "task_id": None,
        "started_at": "2027-01-01T13:01:50.009659+00:00",
    },
)
ADVICE = _entry(
    "advice",
    {
        "order": GOAL,
        "facts": [f"{SRC}: used by 1 file"],
        "answer": "WHY\n- Problem: it reports nothing",
        "outcome": "ask",
        "no_advice": None,
        "model": "claude-sonnet-5-5",
        "usd": 0.038732,
        "left_out": [],
        "could_not_read": [],
    },
)


def _answer(answer: str) -> dict[str, Any]:
    return _entry(
        "governor_answer",
        {
            "answer": answer,
            "detail": "",
            "answered_at": "2027-01-01T13:03:12.099833+00:00",
        },
    )


def _decision(index: int) -> dict[str, Any]:
    return _entry(
        f"decision.{index}",
        {
            "index": index,
            "agent": "PlannerAgent",
            "chosen_action": f"step {index}",
            "timestamp": "2027-01-01T14:03:16.115032",
        },
    )


STEPS = [{"action": "file.edit", "file": SRC, "step": "Fix the check"}]
SOLVED = _entry(
    "outcome",
    {
        "ok": True,
        "mode": "create_proposal_only",
        "goal": GOAL,
        "proposal_id": PID,
        "approval_required": True,
        "ai_cost": COST,
        "steps": STEPS,
        "test": {
            "path": "tests/mind/checks/test_order_03710f41.py",
            "tries": [{"answer": "SECRET-ANSWER", "why_the_ai_stopped": "end_turn"}],
            "written_by": "claude-sonnet-5-5",
        },
        "drafts": "work/code_generation/20270101_fix",
        "code_written_by": ["deepseek-flash"],
        "checks": CHECKS,
        "scope_files": [SRC],
    },
)


def _unsolved(outcome: str, reason: str, **fields: Any) -> dict[str, Any]:
    return _entry(
        "outcome",
        {
            "ok": False,
            "outcome": outcome,
            "mode": "create_proposal_only",
            "goal": GOAL,
            "reason": reason,
            "detail": "why",
            "tried": {},
            "ai_cost": COST,
            **fields,
        },
    )


def _chain(status: str, *, post: str | None = None, **fields: Any) -> dict[str, Any]:
    approved = status not in ("pending", "rejected")
    return {
        "proposal": {
            "proposal_id": PID,
            "status": status,
            "approved_by": "governor" if approved else None,
            "approved_at": "2027-01-01T13:08:23.696491+00:00" if approved else None,
            "failure_reason": None,
            **fields,
        },
        "consequence": {
            "pre_execution_sha": PRE,
            "post_execution_sha": post,
            "files_changed": [{"path": SRC, "change_type": "modified"}],
            "recorded_at": "2027-01-01T13:12:00+00:00",
        }
        if post
        else None,
    }


YES = ReleaseCheck("yes", RELEASE, "The running release contains this commit.")


def _tell(
    *entries: dict[str, Any],
    chain: dict[str, Any] | None = None,
    release: ReleaseCheck | None = None,
) -> dict[str, Any]:
    story = tell_order_story(RID, list(entries), chain, release)
    assert story is not None
    OrderStoryResponse.model_validate(story)
    _no_empty_field_without_a_reason(story)
    told = json.dumps(story)
    assert not [secret for secret in SECRETS if secret in told]
    return story


def _no_empty_field_without_a_reason(story: dict[str, Any]) -> None:
    for name, part in story.items():
        if not isinstance(part, dict):
            continue
        assert (part["value"] is None) == bool(part["reason"]), name
        for field, held in (part["value"] or {}).items():
            assert held not in (None, "", [], {}) or part["notes"].get(field), (
                f"{name}.{field} is empty and nothing says why"
            )


def _whats(story: dict[str, Any]) -> list[str]:
    return [item["what"] for item in story["not_recorded"]]


def test_an_approved_order_in_the_running_release() -> None:
    chain = _chain("completed", post=POST)
    story = _tell(
        START, ADVICE, _answer("go"), _decision(2), _decision(1), SOLVED,
        chain=chain, release=YES,
    )  # fmt: skip

    assert commit_to_look_for(chain) == POST
    assert story["state"] == "completed"
    assert story["asked"]["value"]["order"] == GOAL
    assert story["advice"]["value"]["outcome"] == "ask"
    assert story["governor_answer"]["value"]["answer"] == "go"
    plan = story["plan"]["value"]["decisions"]
    assert [decision["index"] for decision in plan] == [1, 2]
    assert plan[0]["record"] == {"agent": "PlannerAgent", "chosen_action": "step 1"}
    assert story["independent_test"]["value"]["tries"] == 1
    assert story["independent_test"]["notes"] == {"not_met": "Every test passed."}
    assert story["result"]["value"]["files"] == [SRC]
    assert story["result"]["value"]["code_written_by"] == ["deepseek-flash"]
    assert story["ai_cost"] == {
        "status": "recorded", "reason": None, "value": COST, "notes": {},
    }  # fmt: skip
    assert story["proposal"]["value"]["approved_by"] == "governor"
    assert story["commit"]["value"]["sha"] == POST
    assert story["commit"]["value"]["files_changed"] == [SRC]
    assert story["in_running_release"]["value"]["answer"] == "yes"
    assert _whats(story) == [
        "who gave the order",
        "when it went live",
        "whether it repeats an earlier order",
    ]


def test_waiting_for_approval_reads_as_not_yet() -> None:
    story = _tell(
        START, ADVICE, _answer("go"), _decision(1), SOLVED, chain=_chain("pending")
    )
    assert story["state"] == "waiting for approval"
    assert story["commit"]["status"] == "not yet"
    assert story["in_running_release"]["status"] == "not yet"
    assert story["proposal"]["notes"]["approved_by"].startswith("Not yet")
    assert len(story["not_recorded"]) == 3


def test_not_solved_with_the_independent_test_not_met() -> None:
    outcome = _unsolved(
        "could_not_solve",
        "checks_failed",
        tried={
            "steps": STEPS,
            "patch": "SECRET-PATCH",
            "test": {
                "path": "tests/mind/checks/test_order_03710f41.py",
                "code": "SECRET-TEST-CODE",
                "tries": [{"answer": "SECRET-ANSWER"}, {"answer": "SECRET-ANSWER"}],
                "written_by": "claude-sonnet-5-5",
                "not_met": ["it reports both files"],
            },
            "drafts": "work/code_generation/20270101_fix",
            "code_written_by": ["deepseek-flash"],
            "checks": CHECKS | {"tests": False},
        },
    )
    story = _tell(START, ADVICE, _answer("go"), _decision(1), outcome)
    assert story["state"] == "could not solve"
    assert story["independent_test"]["value"]["not_met"] == ["it reports both files"]
    assert story["independent_test"]["value"]["tries"] == 2
    assert story["result"]["value"]["reason"] == "checks_failed"
    assert story["result"]["value"]["checks"]["tests"] is False
    assert "no change was submitted" in story["result"]["notes"]["files"]
    assert story["proposal"]["status"] == "did not happen"
    assert story["commit"]["status"] == "did not happen"


def test_declined_by_the_governor() -> None:
    outcome = _unsolved("not_started", "declined_by_governor")
    story = _tell(START, ADVICE, _answer("no"), outcome)
    assert story["state"] == "declined"
    assert story["governor_answer"]["value"]["answer"] == "no"
    for part in ("plan", "independent_test", "proposal", "commit"):
        assert story[part]["status"] == "did not happen", part


def test_without_an_outcome_nothing_is_claimed() -> None:
    story = _tell(START, ADVICE)
    assert story["state"] == "no outcome recorded"
    assert story["result"]["status"] == "not recorded"
    assert "cannot tell which" in story["result"]["reason"]
    assert {"result", "ai cost", "proposal"} <= set(_whats(story))


def test_an_old_order_without_advice_test_or_cost() -> None:
    old = _entry(
        "outcome",
        {
            "ok": True,
            "mode": "create_proposal_only",
            "goal": GOAL,
            "proposal_id": PID,
            "approval_required": False,
            "risk": "safe",
            "scope_files": [SRC],
        },
    )
    story = _tell(START, old, chain=_chain("rejected", failure_reason="not needed"))
    assert story["state"] == "rejected"
    for part in ("advice", "governor_answer", "plan", "independent_test", "ai_cost"):
        assert story[part]["status"] == "not recorded", part
        assert part.replace("_", " ") in _whats(story)
    assert story["proposal"]["value"]["failure_reason"] == "not needed"
    assert story["commit"]["status"] == "did not happen"
    assert "who rejected the proposal, and when" in _whats(story)


def test_a_goal_run_that_is_not_an_order() -> None:
    evaluation = _entry("outcome", {"ok": True, "mode": "evaluation", "goal": GOAL})
    assert tell_order_story(RID, [START, evaluation], None, None) is None
    assert tell_order_story(RID, [START], None, None) is None
    assert tell_order_story(RID, [], None, None) is None


def test_a_commit_the_clone_does_not_know() -> None:
    unknown = ReleaseCheck("unknown", RELEASE, "CORE's clone could not compare")
    story = _tell(
        START, ADVICE, _answer("go"), _decision(1), SOLVED,
        chain=_chain("completed", post=POST), release=unknown,
    )  # fmt: skip
    assert story["in_running_release"]["value"] == {
        "answer": "unknown",
        "release_commit": RELEASE,
        "reason": "CORE's clone could not compare",
    }


def test_a_change_that_altered_nothing_has_no_commit() -> None:
    chain = _chain("completed", post=PRE)
    assert commit_to_look_for(chain) is None
    story = _tell(START, ADVICE, _answer("go"), _decision(1), SOLVED, chain=chain)
    assert story["commit"]["status"] == "did not happen"
    assert "altered nothing" in story["commit"]["reason"]


def test_a_proposal_that_core_no_longer_holds() -> None:
    story = _tell(START, ADVICE, _answer("go"), _decision(1), SOLVED, chain=None)
    assert story["state"] == "proposal not found"
    assert PID in story["proposal"]["reason"]
    assert story["in_running_release"]["value"]["answer"] == "unknown"


def test_no_advice_says_why() -> None:
    nobody = _entry("advice", {"no_advice": "no advice: nobody to ask"})
    story = _tell(START, nobody, _decision(1), SOLVED, chain=_chain("pending"))
    assert "nobody to ask" in story["advice"]["notes"]["answer"]
    assert story["governor_answer"]["status"] == "did not happen"


@pytest.mark.parametrize(
    "reason", ["daily_limit_reached", "does_not_fit_the_model"]
)  # fmt: skip
def test_an_order_refused_before_the_advice(reason: str) -> None:
    story = _tell(START, _unsolved("not_started", reason))
    assert story["state"] == "not started"
    assert story["advice"]["status"] == "did not happen"
    assert story["governor_answer"]["status"] == "did not happen"


def test_no_answer_of_the_ai_that_writes_the_test() -> None:
    outcome = _unsolved(
        "could_not_solve",
        "test_author_failed",
        tried={"steps": STEPS, "test": {"path": "tests/test_order_1.py", "tries": []}},
    )
    story = _tell(START, ADVICE, _answer("go"), _decision(1), outcome)
    test = story["independent_test"]
    assert test["value"]["tries"] == 0
    assert test["notes"]["written_by"] == "No AI gave an answer."
    assert story["result"]["notes"]["drafts"] == "The order ended before this step."


def test_an_unpriced_call_makes_the_sum_incomplete() -> None:
    cost = {"usd": 0.01, "calls": 4, "unpriced": 2}
    outcome = _unsolved("could_not_solve", "plan_refused", ai_cost=cost)
    story = _tell(START, ADVICE, _answer("go"), _decision(1), outcome)
    said = "The sum is incomplete: 2 of 4 calls have no known price."
    assert story["ai_cost"]["notes"]["usd"] == said
    line = order_summary(
        run_id=RID,
        order=GOAL,
        started_at="2027-01-01T13:01:50+00:00",
        outcome=outcome["payload"],
        proposal_status=None,
    )
    assert line["notes"]["ai_cost"] == said
    assert line["state"] == "could not solve"
    assert line["notes"]["proposal_id"] == "The order ended without a proposal."


def test_a_line_of_the_list_without_an_outcome() -> None:
    line = order_summary(
        run_id=RID, order=GOAL, started_at=None, outcome=None, proposal_status=None
    )
    assert line["state"] == "no outcome recorded"
    assert set(line["notes"]) == {"started_at", "ai_cost", "proposal_id"}
