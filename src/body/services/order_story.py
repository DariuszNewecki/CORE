# src/body/services/order_story.py
"""The story of an order, told from what CORE recorded (CORE-REQ-002, CORE-REQ-004).

Pure: the entries of one goal run, the governance chain of its proposal and the
answer about the running release go in, the story comes out. Nothing is guessed.
Every part says whether it is recorded, not there yet, never happened, or not
recorded, and every empty field has a note that says why.

The patch, the test's code and the answers of the AIs that wrote them are left
out: what was submitted is behind the proposal.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal


RECORDED = "recorded"
NOT_YET = "not yet"
DID_NOT_HAPPEN = "did not happen"
NOT_RECORDED = "not recorded"

NO_OUTCOME = "no outcome recorded"
_ORDER_MODE = "create_proposal_only"
_MISSING = "This order's record does not hold it."
_ENDED_BEFORE = "The order ended before this step."
_EMPTY: tuple[Any, ...] = (None, "", [], {})

# What the word for the whole story is, by the status of the order's proposal.
_PROPOSAL_STATES = {
    "pending": "waiting for approval",
    "approved": "approved",
    "executing": "being carried out",
    "finalizing": "being carried out",
    "completed": "completed",
    "failed": "failed",
    "rejected": "rejected",
}
_UNSOLVED_STATES = {
    "declined_by_governor": "declined",
    "no_answer_from_governor": "not answered",
}
_OUTCOME_STATES = {"not_started": "not started", "could_not_solve": "could not solve"}

# Reasons of `will.autonomy.order_run` and the goal worker that end an order
# early. A reason that is missing here reads as "not recorded", never as a guess.
_BEFORE_THE_ADVICE = {
    "daily_limit_reached",
    "does_not_fit_the_model",
    "workflow_cannot_become_proposal",
}
_BEFORE_THE_TEST = {"planning_failed", "plan_refused", "uncommitted_changes"}
_BEFORE_THE_CODE = _BEFORE_THE_TEST | {
    "order_cannot_be_tested",
    "test_author_failed",
    "no_usable_test",
    "test_not_checked",
    "test_not_run",
}

_NEVER_RECORDED = [
    {
        "what": "who gave the order",
        "why": "CORE does not record which person or program gave an order.",
    },
    {
        "what": "when it went live",
        "why": "CORE can tell whether the commit is in the running release, not "
        "since when.",
    },
    {
        "what": "whether it repeats an earlier order",
        "why": "CORE does not link an order to an earlier one with the same text.",
    },
]


@dataclass(frozen=True)
# ID: e00161a1-b3d3-4585-91b0-1e8fd0305fef
class ReleaseCheck:
    """Whether a commit is in the running release. ``no`` means only that it is
    not in that release; ``unknown`` means it could not be looked up."""

    answer: Literal["yes", "no", "unknown"]
    release_commit: str | None
    reason: str


# ID: 2c50c607-d625-4637-a123-ed61363264f1
def is_order(parts: dict[str, Any]) -> bool:
    """A goal run that asked for advice, or that had to end in a proposal."""
    outcome = parts.get("outcome") or {}
    return "advice" in parts or outcome.get("mode") == _ORDER_MODE


# ID: 73a65715-554b-4064-b702-af93ef73bc93
def order_parts(run_id: str, entries: list[dict[str, Any]]) -> dict[str, Any]:
    """The payloads of a run's entries by the last part of their subject, and the
    planner's decisions in order. A later entry replaces an earlier one."""
    prefix = f"goal_run.{run_id}."
    parts: dict[str, Any] = {}
    decisions: list[dict[str, Any]] = []
    for entry in entries:
        name = str(entry["subject"]).removeprefix(prefix)
        if name.startswith("decision."):
            decisions.append(entry)
        else:
            parts[name] = entry["payload"]
    parts["decisions"] = sorted(
        decisions, key=lambda entry: int(entry["payload"].get("index") or 0)
    )
    return parts


# ID: 14a085b5-8971-4a57-9a2d-6796b7af399d
def order_state(outcome: dict[str, Any] | None, proposal_status: str | None) -> str:
    """One word for the whole story. Without an outcome a running order and one
    that crashed look the same, so neither is claimed."""
    if not outcome:
        return NO_OUTCOME
    if outcome.get("proposal_id"):
        if proposal_status is None:
            return "proposal not found"
        return _PROPOSAL_STATES.get(proposal_status, proposal_status)
    if outcome.get("instrument_result") == "unavailable":
        return "not started"
    return _UNSOLVED_STATES.get(
        str(outcome.get("reason")),
        _OUTCOME_STATES.get(str(outcome.get("outcome")), "ended without a proposal"),
    )


# ID: f369a341-fa8b-408e-93e5-104ba4dc8292
def commit_to_look_for(chain: dict[str, Any] | None) -> str | None:
    """CORE's commit for the proposal. None when there is none: a change that
    altered nothing records the commit that was there already."""
    consequence = (chain or {}).get("consequence") or {}
    sha = consequence.get("post_execution_sha")
    return sha if sha and sha != consequence.get("pre_execution_sha") else None


# ID: 2c9062eb-b6a8-4905-bc6f-53ef0f65ad5e
def order_summary(
    *,
    run_id: str,
    order: str | None,
    started_at: str | None,
    outcome: dict[str, Any] | None,
    proposal_status: str | None,
) -> dict[str, Any]:
    """One line of the list of orders."""
    cost = (outcome or {}).get("ai_cost")
    proposal_id = (outcome or {}).get("proposal_id")
    notes = {}
    if order is None:
        notes["order"] = _MISSING
    if started_at is None:
        notes["started_at"] = _MISSING
    if not cost:
        notes["ai_cost"] = _MISSING
    elif incomplete := _incomplete(cost):
        notes["ai_cost"] = incomplete
    if proposal_id is None:
        notes["proposal_id"] = (
            "The order ended without a proposal."
            if outcome
            else "No proposal is recorded so far."
        )
    return {
        "run_id": run_id,
        "order": order,
        "started_at": started_at,
        "state": order_state(outcome, proposal_status),
        "ai_cost": _cost(cost) if cost else None,
        "proposal_id": proposal_id,
        "notes": notes,
    }


# ID: 29bedabc-ab08-4639-854e-43e6be57ef80
def tell_order_story(
    run_id: str,
    entries: list[dict[str, Any]],
    chain: dict[str, Any] | None,
    release: ReleaseCheck | None,
) -> dict[str, Any] | None:
    """The story of the order *run_id*, or None when the run is not an order.

    *entries* are the run's blackboard entries in posting order, *chain* is the
    governance chain of its proposal, *release* the answer about the commit."""
    parts = order_parts(run_id, entries)
    if not is_order(parts):
        return None
    outcome = parts.get("outcome")
    commit = _commit(outcome, chain)
    story = {
        "asked": _asked(parts.get("start")),
        "advice": _advice(parts.get("advice"), outcome),
        "governor_answer": _governor_answer(parts, outcome),
        "plan": _plan(parts["decisions"], outcome),
        "independent_test": _independent_test(outcome),
        "result": _result(outcome),
        "ai_cost": _ai_cost(outcome),
        "proposal": _proposal(outcome, chain),
        "commit": commit,
        "in_running_release": _in_running_release(commit, release),
    }
    status = ((chain or {}).get("proposal") or {}).get("status")
    return {
        "run_id": run_id,
        "state": order_state(outcome, status),
        **story,
        "not_recorded": _not_recorded(story, status),
    }


def _part(status: str, reason: str) -> dict[str, Any]:
    return {"status": status, "reason": reason, "value": None, "notes": {}}


def _recorded(value: dict[str, Any], **notes: str) -> dict[str, Any]:
    """A recorded part. A field that is empty keeps the note given for it, or the
    plain one that the record does not hold it."""
    empty = {name: _MISSING for name, held in value.items() if held in _EMPTY}
    kept = {name: note for name, note in notes.items() if note}
    return {
        "status": RECORDED,
        "reason": None,
        "value": value,
        "notes": {**empty, **kept},
    }


def _not_recorded(
    story: dict[str, dict[str, Any]], proposal_status: str | None
) -> list[dict[str, str]]:
    missing = list(_NEVER_RECORDED)
    if proposal_status == "rejected":
        missing.append(
            {
                "what": "who rejected the proposal, and when",
                "why": "CORE records the reason of a rejection, not the person or "
                "the time.",
            }
        )
    for name, part in story.items():
        label = name.replace("_", " ")
        if part["status"] == NOT_RECORDED:
            missing.append({"what": label, "why": part["reason"]})
        missing += [
            {"what": f"{label}: {field.replace('_', ' ')}", "why": note}
            for field, note in part["notes"].items()
            if note == _MISSING
        ]
    return missing


def _never_started(outcome: dict[str, Any] | None) -> bool:
    outcome = outcome or {}
    return (
        outcome.get("outcome") == "not_started"
        or outcome.get("instrument_result") == "unavailable"
    )


def _tried(outcome: dict[str, Any]) -> dict[str, Any]:
    """What was done: beside the rest in a solved order, apart in another."""
    return outcome if outcome.get("ok") else outcome.get("tried") or {}


def _asked(start: dict[str, Any] | None) -> dict[str, Any]:
    if start is None:
        return _part(NOT_RECORDED, "The start of this order is not recorded.")
    return _recorded(
        {"order": start.get("goal"), "started_at": start.get("started_at")}
    )


def _advice(
    advice: dict[str, Any] | None, outcome: dict[str, Any] | None
) -> dict[str, Any]:
    if advice is None:
        if (outcome or {}).get("reason") in _BEFORE_THE_ADVICE:
            return _part(DID_NOT_HAPPEN, _ENDED_BEFORE)
        return _part(
            NOT_RECORDED, "No advice is recorded. Orders before #1751 had none."
        )
    none_given = advice.get("no_advice")
    why = f"There was no advice: {none_given}" if none_given else ""
    return _recorded(
        {
            "facts": advice.get("facts") or [],
            "outcome": advice.get("outcome"),
            "answer": advice.get("answer"),
            "model": advice.get("model"),
            "cost_usd": advice.get("usd"),
        },
        **_for_empty(
            advice,
            {
                "facts": why if "facts" not in advice else "CORE found no facts.",
                "outcome": why or "The answer names no clear outcome.",
                "answer": why,
                "model": why,
                "usd": why,
            },
            rename={"usd": "cost_usd"},
        ),
    )


def _for_empty(
    record: dict[str, Any], notes: dict[str, str], rename: dict[str, str] | None = None
) -> dict[str, str]:
    """The *notes* of the fields that *record* leaves empty."""
    names = rename or {}
    return {
        names.get(field, field): note
        for field, note in notes.items()
        if record.get(field) in _EMPTY
    }


def _governor_answer(
    parts: dict[str, Any], outcome: dict[str, Any] | None
) -> dict[str, Any]:
    answer, advice = parts.get("governor_answer"), parts.get("advice")
    if answer is not None:
        return _recorded(
            {
                "answer": answer.get("answer"),
                "answered_at": answer.get("answered_at"),
                "detail": answer.get("detail"),
            },
            **_for_empty(answer, {"detail": "Nothing went wrong when CORE asked."}),
        )
    if advice is None:
        same = _advice(None, outcome)
        if same["status"] == DID_NOT_HAPPEN:
            return same
        return _part(
            NOT_RECORDED,
            "No answer is recorded. Orders before #1751 did not ask for one.",
        )
    if "facts" not in advice:
        return _part(
            DID_NOT_HAPPEN, f"Nobody was asked ({advice.get('no_advice') or _MISSING})."
        )
    return _part(
        NOT_RECORDED,
        "No answer is recorded."
        if outcome
        else "No answer is recorded: CORE may still wait for it, or it stopped.",
    )


def _plan(
    decisions: list[dict[str, Any]], outcome: dict[str, Any] | None
) -> dict[str, Any]:
    if not decisions:
        if _never_started(outcome):
            return _part(DID_NOT_HAPPEN, _ENDED_BEFORE)
        return _part(NOT_RECORDED, "No decision of the planner is recorded.")
    # The planner's own timestamp names no time zone; the entry's does.
    return _recorded(
        {
            "decisions": [
                {
                    "index": entry["payload"].get("index"),
                    "recorded_at": entry["created_at"],
                    "record": {
                        key: held
                        for key, held in entry["payload"].items()
                        if key not in ("run_id", "index", "timestamp")
                    },
                }
                for entry in decisions
            ]
        }
    )


def _independent_test(outcome: dict[str, Any] | None) -> dict[str, Any]:
    if not outcome:
        return _part(NOT_RECORDED, "No test is recorded so far.")
    tried = _tried(outcome)
    test = tried.get("test")
    if not test:
        if _never_started(outcome) or outcome.get("reason") in _BEFORE_THE_TEST:
            return _part(DID_NOT_HAPPEN, _ENDED_BEFORE)
        return _part(
            NOT_RECORDED,
            "No independent test is recorded. Orders before #1774 had none, and an "
            "order that only changes tests has none.",
        )
    passed = (tried.get("checks") or {}).get("tests")
    if passed:
        not_met = "Every test passed."
    elif passed is None:
        not_met = "The changed code was not tested."
    else:
        not_met = "Tests failed, but the record names no sentence of this test."
    return _recorded(
        {
            "path": test.get("path"),
            "written_by": test.get("written_by"),
            "tries": len(test.get("tries") or []),
            "not_met": test.get("not_met") or [],
        },
        **_for_empty(test, {"not_met": not_met, "written_by": "No AI gave an answer."}),
    )


def _result(outcome: dict[str, Any] | None) -> dict[str, Any]:
    if not outcome:
        return _part(
            NOT_RECORDED,
            "No outcome is recorded: the order still runs, or it stopped without "
            "one. CORE cannot tell which.",
        )
    tried, ok, reason = _tried(outcome), outcome.get("ok"), outcome.get("reason")
    planned = [step["file"] for step in tried.get("steps") or [] if step.get("file")]
    notes: dict[str, str] = {}
    if ok:
        notes = {"reason": "The order was solved.", "detail": "The order was solved."}
    elif _never_started(outcome) or reason in _BEFORE_THE_CODE:
        notes = dict.fromkeys(("checks", "drafts", "code_written_by"), _ENDED_BEFORE)
    elif tried:
        notes = {
            "checks": "The checks gave no result."
            if "checks" in tried
            else "The order ended before the checks."
        }
    value = {
        "ok": ok,
        "reason": reason,
        "detail": outcome.get("detail"),
        "files": tried.get("scope_files") or planned,
        "checks": tried.get("checks") or {},
        "drafts": tried.get("drafts"),
        "code_written_by": tried.get("code_written_by") or [],
    }
    notes = _for_empty(value, notes)
    if not tried.get("scope_files"):
        if planned:
            notes["files"] = "The files the plan names; no change was submitted."
        elif _never_started(outcome) or reason == "planning_failed":
            notes["files"] = _ENDED_BEFORE
    return _recorded(value, **notes)


def _cost(cost: dict[str, Any]) -> dict[str, Any]:
    return {name: cost.get(name) for name in ("usd", "calls", "unpriced")}


def _incomplete(cost: dict[str, Any]) -> str:
    unpriced = cost.get("unpriced") or 0
    if not unpriced:
        return ""
    return (
        f"The sum is incomplete: {unpriced} of {cost.get('calls')} calls have no "
        "known price."
    )


def _ai_cost(outcome: dict[str, Any] | None) -> dict[str, Any]:
    cost = (outcome or {}).get("ai_cost")
    if not cost:
        return _part(
            NOT_RECORDED,
            "The cost of the whole order is not recorded."
            if outcome
            else "The cost is recorded with the outcome, and there is none.",
        )
    return _recorded(_cost(cost), usd=_incomplete(cost))


def _without_proposal(
    outcome: dict[str, Any] | None, chain: dict[str, Any] | None
) -> dict[str, Any] | None:
    """Why there is no proposal to read, or None when there is one."""
    if not outcome:
        return _part(NOT_RECORDED, "No proposal is recorded so far.")
    if not outcome.get("proposal_id"):
        return _part(DID_NOT_HAPPEN, "The order ended without a proposal.")
    if chain is None:
        return _part(
            NOT_RECORDED,
            f"The order names proposal {outcome['proposal_id']}, which CORE no "
            "longer holds.",
        )
    return None


def _proposal(
    outcome: dict[str, Any] | None, chain: dict[str, Any] | None
) -> dict[str, Any]:
    if none := _without_proposal(outcome, chain):
        return none
    assert chain is not None
    proposal = chain["proposal"]
    status = proposal["status"]
    notes = {}
    if status == "pending":
        waits = "Not yet: the proposal waits for approval."
        notes = {"approved_by": waits, "approved_at": waits}
    elif status == "rejected":
        refused = "The proposal was rejected, not approved."
        notes = {"approved_by": refused, "approved_at": refused}
    if status not in ("failed", "rejected"):
        notes["failure_reason"] = "It did not fail and was not rejected."
    fields = ("status", "approved_by", "approved_at", "failure_reason")
    return _recorded(
        {
            "proposal_id": proposal["proposal_id"],
            **{field: proposal.get(field) for field in fields},
        },
        **_for_empty(proposal, notes),
    )


def _commit(
    outcome: dict[str, Any] | None, chain: dict[str, Any] | None
) -> dict[str, Any]:
    if none := _without_proposal(outcome, chain):
        return none
    assert chain is not None
    status, consequence = chain["proposal"]["status"], chain.get("consequence") or {}
    if sha := commit_to_look_for(chain):
        return _recorded(
            {
                "sha": sha,
                "files_changed": [
                    changed["path"] if isinstance(changed, dict) else str(changed)
                    for changed in consequence.get("files_changed") or []
                ],
                "recorded_at": consequence.get("recorded_at"),
            }
        )
    if status in ("failed", "rejected"):
        ended = "failed" if status == "failed" else "was rejected"
        return _part(DID_NOT_HAPPEN, f"The proposal {ended}.")
    if consequence.get("post_execution_sha"):
        return _part(DID_NOT_HAPPEN, "The change was carried out and altered nothing.")
    if consequence or status == "completed":
        return _part(
            NOT_RECORDED, "The change was carried out; its commit is not recorded."
        )
    if status == "pending":
        return _part(NOT_YET, "The proposal waits for approval.")
    return _part(NOT_YET, "The proposal is approved and not carried out yet.")


def _in_running_release(
    commit: dict[str, Any], release: ReleaseCheck | None
) -> dict[str, Any]:
    if commit["status"] in (NOT_YET, DID_NOT_HAPPEN):
        return _part(commit["status"], f"There is no commit. {commit['reason']}")
    if commit["status"] == NOT_RECORDED or release is None:
        release = ReleaseCheck(
            "unknown", None, "There is no recorded commit to look for."
        )
    return _recorded(
        {
            "answer": release.answer,
            "release_commit": release.release_commit,
            "reason": release.reason,
        },
        **(
            {}
            if release.release_commit
            else {"release_commit": "The running release was not read."}
        ),
    )
