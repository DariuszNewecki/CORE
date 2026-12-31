# tests/will/autonomy/test_order_carries_code.py
"""An order ends in a proposal that carries the code CORE wrote (#1728).

The AI is a stand-in that answers with fixed text. Real are: the planner and
the coder around it, the draft run of the test, the one patch, and the checks
on it (hermetic worktree, ruff, the project's own engine and tests in the
local sandbox). The audited project is the tiny one of
``test_solo_mode_change_path``, whose engine always passes.

The first tests replace the database with stand-ins. The last two run the
whole way against core_test: goal, proposal, pre-approval run, approval, and
the change in the file.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from body.atomic.assisted_actions import action_assisted_validate_diff
from body.services.file_service import FileService
from shared.context import CoreContext
from shared.infrastructure.llm.client import LLMClient
from shared.models.execution_models import ExecutionTask, TaskParams
from shared.path_resolver import PathResolver
from will.autonomy import order_run
from will.autonomy.autonomous_developer import develop_from_goal
from will.autonomy.order_run import OrderResult, solve_order
from will.autonomy.pending_proposal_gate import screen_pending_proposals
from will.autonomy.proposal_executor import ProposalExecutor
from will.autonomy.proposal_service import ProposalService
from will.orchestration.decision_tracer import DecisionTracer
from will.workers.violation_executor import ViolationExecutorWorker

from .test_solo_mode_change_path import _context as _install_context
from .test_solo_mode_change_path import _git, install  # noqa: F401


_GOAL = "Make the answer 42 and correct its test"
_STEPS = [
    # The test first: the order must write the source before it all the same.
    {
        "step": "Expect 42 in the test",
        "action": "file.edit",
        "params": {"file_path": "tests/test_app.py"},
    },
    {
        "step": "Set ANSWER to 42, which the test must expect",
        "action": "file.edit",
        "params": {"file_path": "src/app.py"},
    },
]
_NEW_SOURCE = "ANSWER = 42\n\n\ndef answer():\n    return ANSWER\n"
_NEW_TEST = "import app\n\n\ndef test_answer():\n    assert app.answer() == 42\n"
# It works, but ruff refuses the unused variable, and nothing takes that out.
_REFUSED = "ANSWER = 42\n\n\ndef answer():\n    unused = 1\n    return ANSWER\n"


class _StandInAI:
    """Answers by role and by the file the step is about; keeps the prompts."""

    def __init__(self, source: str = _NEW_SOURCE, test: str = _NEW_TEST) -> None:
        self.source, self.test = source, test
        self.prompts: list[tuple[str, str]] = []

    async def make_request_with_system_async(
        self, *, prompt: str, cognitive_role: str, **_: Any
    ) -> str:
        self.prompts.append((cognitive_role, prompt))
        if cognitive_role == "Planner":
            return json.dumps({"plan": _STEPS})
        return self.test if _STEPS[0]["step"] in prompt else self.source


def _context(repo: Path, ai: _StandInAI) -> CoreContext:
    ctx = _install_context(repo)
    ctx.file_service = FileService(repo)
    ctx.path_resolver = PathResolver(repo)
    ctx.cognitive_service = MagicMock(aget_client_for_role=AsyncMock(return_value=ai))
    ctx.auditor_context = MagicMock()
    ctx.context_service_factory = lambda _ctx: MagicMock()
    return ctx


@pytest.fixture
def project(install: Path) -> Iterator[Path]:  # noqa: F811
    """The install, without the search index the coder's context comes from."""
    with (
        patch("will.phases.code_generation_phase.ContextService") as context_service,
        patch("will.agents.coder_agent.get_intent_guard"),
    ):
        context_service.return_value.build_for_task = AsyncMock(
            return_value={"context": []}
        )
        yield install


def _plan() -> list[ExecutionTask]:
    return [
        ExecutionTask(
            step=s["step"], action=s["action"], params=TaskParams(**s["params"])
        )
        for s in _STEPS
    ]


async def _solve(
    repo: Path, ai: _StandInAI, plan: list[ExecutionTask] | None = None
) -> tuple[OrderResult, AsyncMock]:
    """Solve one order; the check run is real, its database row is not."""
    ctx = _context(repo, ai)

    async def check(*, params: dict[str, Any], **_: Any) -> tuple[str, Any]:
        run = action_assisted_validate_diff.__wrapped__
        return "run-1", await run(core_context=ctx, write=True, **params)

    submit = AsyncMock(return_value={"proposal_id": "p-1", "scope_files": ["x"]})
    with (
        patch.object(order_run, "submit_and_persist_fix", new=check),
        patch.object(order_run, "submit_producer_change", new=submit),
        patch.object(DecisionTracer, "save_trace", new=AsyncMock()),
        patch("body.sandbox.repo_tests._persist_result_to_db", new=AsyncMock()),
    ):
        result = await solve_order(
            ctx,
            goal=_GOAL,
            workflow_type="code_modification",
            run_id="r-1",
            plan=_plan() if plan is None else plan,
        )
    return result, submit


async def test_an_order_submits_the_code_it_wrote_as_one_checked_patch(
    project: Path,
) -> None:
    ai = _StandInAI()
    result, submit = await _solve(project, ai)

    assert result.proposal_id == "p-1", result
    sent = submit.await_args.kwargs
    assert sent["validation_run_id"] == "run-1"
    assert sent["anchor_refs"] == [_GOAL, "goal_run.r-1"]
    assert "+ANSWER = 42" in sent["patch"]
    assert "+    assert app.answer() == 42" in sent["patch"]
    # A new public function gets its ID; the audit blocks on one without.
    assert "+# ID: " in sent["patch"]
    assert all(result.tried["checks"].values())
    assert set(result.tried["checks"]) >= {"ruff", "full_audit", "tests"}
    # Nothing in the checkout changes before approval.
    assert (project / "src/app.py").read_text() == "ANSWER = 41\n"
    assert "== 41" in (project / "tests/test_app.py").read_text()


async def test_the_author_sees_the_whole_file_and_what_was_drafted_before(
    project: Path,
) -> None:
    ai = _StandInAI()
    await _solve(project, ai)

    source_prompt, test_prompt = [prompt for _, prompt in ai.prompts]
    assert "ANSWER = 41" in source_prompt
    assert "Return the complete file" in source_prompt
    assert "assert app.ANSWER == 41" in test_prompt
    assert "ANSWER = 42" in test_prompt


async def test_a_draft_its_test_refuses_ends_the_order_after_one_try(
    project: Path,
) -> None:
    ai = _StandInAI(source=_NEW_SOURCE.replace("42", "43"))
    result, submit = await _solve(project, ai)

    submit.assert_not_awaited()
    assert result.proposal_id is None
    assert result.reason == "code_generation_failed"
    assert "tests/test_app.py" in result.detail
    assert len(ai.prompts) == 2


class _Provider:
    """A provider that gives fixed answers, under the real ``LLMClient``."""

    model_name = "stand-in"

    def __init__(self, *answers: tuple[str, str]) -> None:
        self.answers = list(answers)

    async def context_window(self) -> int | None:
        return None

    async def chat_completion(
        self, prompt: str, user_id: str, *, usage_sink: dict[str, Any], **_: Any
    ) -> str:
        text, usage_sink["stop_reason"] = self.answers.pop(0)
        return text


@pytest.mark.parametrize(
    ("bad", "error", "draft"),
    [
        # Run 4751f546: code that is not Python, and nothing of it was kept.
        (
            "```python\nX = 1\nThis ends the file\n```\nDone.",
            "Syntax Error",
            "This ends the file",
        ),
        # No code at all: the author raises.
        ("I cannot do that.", "", None),
    ],
)
async def test_a_failed_draft_and_the_answer_are_kept_and_the_outcome_says_where(
    project: Path, bad: str, error: str, draft: str | None
) -> None:
    config = MagicMock(
        get_rate_limit=AsyncMock(return_value=0), resource_name="stand-in"
    )
    ai = LLMClient(_Provider((_NEW_SOURCE, "stop"), (bad, "length")), config)  # type: ignore[arg-type]
    ai._semaphore = asyncio.Semaphore(1)
    with (
        patch.object(LLMClient, "_log_exchange", new=AsyncMock()),
        patch(
            "body.infrastructure.repositories.refusal_repository."
            "RefusalRepository.record_refusal",
            new=AsyncMock(),
        ),
    ):
        result, submit = await _solve(project, ai)  # type: ignore[arg-type]

    submit.assert_not_awaited()
    assert result.reason == "code_generation_failed"
    assert error in result.detail
    assert "cut off at the token limit (length)" in result.detail
    folder = project / result.tried["drafts"]
    assert str(folder) in result.detail
    kept = {path.name: path.read_text() for path in folder.iterdir()}
    name = "step_02_file_edit_test_app.py"
    assert kept[f"{name}.answer_1.txt"].strip() == bad
    if draft:
        assert draft in kept[f"{name}.failed_draft.txt"]
    # The good draft before it is there too, also when the author raised.
    assert "ANSWER = 42" in kept["step_01_file_edit_app.py"]
    step = json.loads(kept["generation_report.json"])["steps"][1]
    assert step["why_the_ai_stopped"] == ["cut off at the token limit (length)"]


async def test_a_patch_the_checks_refuse_gives_no_proposal_and_the_reason(
    project: Path,
) -> None:
    result, submit = await _solve(project, _StandInAI(source=_REFUSED))

    submit.assert_not_awaited()
    assert result.reason == "checks_failed"
    assert result.tried["checks"]["ruff"] is False
    assert result.tried["validation_run_id"] == "run-1"
    assert "F841" in result.detail
    assert "+ANSWER = 42" in result.tried["patch"]


async def test_a_plan_without_a_test_is_refused_before_the_code_is_paid_for(
    project: Path,
) -> None:
    ai = _StandInAI()
    result, _ = await _solve(project, ai, plan=_plan()[1:])
    assert result.reason == "plan_refused"
    assert "no step for a test" in result.detail
    assert ai.prompts == []


async def test_a_file_with_uncommitted_changes_is_left_alone(project: Path) -> None:
    (project / "src/app.py").write_text("ANSWER = 40\n")
    ai = _StandInAI()
    result, _ = await _solve(project, ai)
    assert result.reason == "uncommitted_changes"
    assert "src/app.py" in result.detail
    assert ai.prompts == []


@pytest.mark.integration
async def test_an_order_from_goal_to_the_change_in_the_file(
    project: Path, db_session: AsyncSession
) -> None:
    ctx = _context(project, _StandInAI())
    ok, message = await develop_from_goal(ctx, _GOAL, "code_modification", write=True)
    assert ok is True, message
    assert "AI cost USD" in message
    pid = message.split()[1]

    daemon = ViolationExecutorWorker(core_context=ctx)
    await daemon._register()
    outcome = await screen_pending_proposals(ctx, daemon._worker_uuid)
    assert outcome.passed == [pid], outcome
    assert (project / "src/app.py").read_text() == "ANSWER = 41\n"

    async with ProposalService.open() as service:
        await service.approve(
            pid, approved_by="governor", approval_authority="principal.governor"
        )
    done = await ProposalExecutor(ctx).execute(
        pid, claimed_by=daemon._worker_uuid, write=True
    )
    assert done["ok"] is True, done
    changed = _git(project, "show", "--name-only", "--format=", "HEAD").splitlines()
    assert changed == ["src/app.py", "tests/test_app.py"]
    assert "ANSWER = 42" in (project / "src/app.py").read_text()


@pytest.mark.integration
async def test_an_order_whose_patch_fails_records_why_and_proposes_nothing(
    project: Path, db_session: AsyncSession
) -> None:
    ctx = _context(project, _StandInAI(source=_REFUSED))
    ok, message = await develop_from_goal(ctx, _GOAL, "code_modification", write=True)
    assert ok is False
    assert "could not solve" in message and "F841" in message

    proposals = await db_session.execute(
        text("SELECT count(*) FROM core.autonomous_proposals")
    )
    assert proposals.scalar_one() == 0
    recorded = await db_session.execute(
        text(
            "SELECT payload FROM core.blackboard_entries "
            "WHERE subject LIKE 'goal_run.%.outcome'"
        )
    )
    outcome = recorded.scalar_one()
    assert outcome["reason"] == "checks_failed"
    assert outcome["tried"]["checks"]["ruff"] is False
