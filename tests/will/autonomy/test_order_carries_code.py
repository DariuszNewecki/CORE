# tests/will/autonomy/test_order_carries_code.py
"""An order ends in a proposal that carries the code CORE wrote (#1728).

Another AI writes the test that decides, before the code (#1774).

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
from shared.infrastructure.llm.answer_keeper import record_answer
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
from will.test_generation.sandbox import PytestSandboxRunner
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
_TESTER_TEST = '''```python
import app


def test_new_the_answer_is_42():
    """The answer is 42."""
    assert app.answer() == 42


def test_stays_a_whole_number():
    """The answer is still a whole number."""
    assert isinstance(app.ANSWER, int)
```'''
_TESTER_FILE = "tests/app/test_order_r-1.py"
_NEW_TEST = "import app\n\n\ndef test_answer():\n    assert app.answer() == 42\n"
# It works, but ruff refuses the unused variable, and nothing takes that out.
_REFUSED = "ANSWER = 42\n\n\ndef answer():\n    unused = 1\n    return ANSWER\n"


class _StandInAI:
    """Answers by role and by the file the step is about; keeps the prompts.
    What the author of the independent test was sent is kept apart."""

    def __init__(
        self,
        source: str = _NEW_SOURCE,
        test: str = _NEW_TEST,
        tester: tuple[str, ...] = (_TESTER_TEST,),
        tester_model: str = "tester-model",
    ) -> None:
        self.source, self.test = source, test
        self.tester, self.tester_model = list(tester), tester_model
        self.prompts: list[tuple[str, str]] = []
        self.tester_prompts: list[str] = []
        self.builder_was_sent = ""

    async def make_request_with_system_async(
        self,
        *,
        prompt: str,
        system_prompt: str,
        cognitive_role: str,
        user_id: str,
        max_tokens: int,
        **_: Any,
    ) -> str:
        if user_id == "order_test":
            assert (cognitive_role, max_tokens) == ("Planner", 16000)
            self.tester_prompts.append(prompt)
            answer = self.tester.pop(0)
            record_answer(answer, "stop", self.tester_model)
            return answer
        self.prompts.append((cognitive_role, prompt))
        if cognitive_role == "Planner":
            return json.dumps({"plan": _STEPS})
        self.builder_was_sent += system_prompt + prompt
        answer = self.test if _STEPS[0]["step"] in prompt else self.source
        record_answer(answer, "stop", "builder-model")
        return answer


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
    # The author of the test wrote it; CORE chose where it goes.
    assert f"+++ b/{_TESTER_FILE}" in sent["patch"]
    assert "+def test_new_the_answer_is_42():" in sent["patch"]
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
    answers = ((_TESTER_TEST, "stop"), (_NEW_SOURCE, "stop"), (bad, "length"))
    ai = LLMClient(_Provider(*answers), config)  # type: ignore[arg-type]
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


# The existing test of the project expects 41, so it goes with the change; here
# the plan changes the source alone and leaves ANSWER as the old test wants it.
_ONLY_SOURCE = "ANSWER = 41\n\n\ndef answer():\n    return 42\n"


async def test_a_plan_without_a_test_step_is_accepted(project: Path) -> None:
    ai = _StandInAI(source=_ONLY_SOURCE)
    result, submit = await _solve(project, ai, plan=_plan()[1:])
    assert result.proposal_id == "p-1", result
    assert _TESTER_FILE in submit.await_args.kwargs["patch"]
    assert len(ai.prompts) == 1


async def test_the_approver_sees_both_authors_and_every_sentence(
    project: Path,
) -> None:
    result, submit = await _solve(project, _StandInAI())
    note = submit.await_args.kwargs["tests_note"]
    assert note.splitlines() == [
        f"Independent test {_TESTER_FILE}, written by tester-model before the "
        "code; the code was written by builder-model",
        "New: failed before, passes now - The answer is 42.",
        "Stays as it was - The answer is still a whole number.",
    ]
    assert result.tried["test"]["written_by"] == "tester-model"


async def test_the_same_model_for_both_is_said_and_goes_on(project: Path) -> None:
    ai = _StandInAI(tester_model="builder-model")
    result, submit = await _solve(project, ai)
    assert result.proposal_id == "p-1", result
    assert (
        "The same model wrote the test and the code"
        in (submit.await_args.kwargs["tests_note"])
    )


async def test_wrong_code_ends_the_order_with_the_sentence_it_did_not_meet(
    project: Path,
) -> None:
    ai = _StandInAI(source=_ONLY_SOURCE.replace("42", "43"))
    result, submit = await _solve(project, ai, plan=_plan()[1:])

    submit.assert_not_awaited()
    assert result.reason == "checks_failed"
    checks = result.tried["checks"]
    assert [name for name, ok in checks.items() if not ok] == ["tests"]
    assert result.tried["test"]["not_met"] == ["The answer is 42."]
    assert result.detail.startswith(
        "the independent test was not met:\n- The answer is 42.\n"
    )
    # Test, draft and patch are kept.
    assert "test_new_the_answer_is_42" in result.tried["test"]["code"]
    assert "return 43" in result.tried["patch"]
    assert (project / result.tried["drafts"]).is_dir()


async def test_code_on_which_the_test_cannot_even_run_says_so(project: Path) -> None:
    ai = _StandInAI(source="raise RuntimeError('broken')\n")
    result, _ = await _solve(project, ai, plan=_plan()[1:])
    assert result.tried["test"]["not_met"] == [
        "none of it could be run on the changed code: The answer is 42.",
        "none of it could be run on the changed code: The answer is still a whole number.",
    ]


async def test_the_builder_is_told_that_a_test_exists_and_nothing_of_it(
    project: Path,
) -> None:
    ai = _StandInAI()
    await _solve(project, ai)
    sent = ai.builder_was_sent
    assert "An independent test of this order exists" in sent
    for secret in (
        "test_order_",
        "test_new_",
        "test_stays_",
        "The answer is 42.",
        "still a whole number",
        "isinstance(app.ANSWER",
    ):
        assert secret not in sent, secret


async def test_the_tester_gets_the_order_and_today_s_code_but_not_the_plan(
    project: Path,
) -> None:
    ai = _StandInAI()
    await _solve(project, ai)
    [asked] = ai.tester_prompts
    assert asked.startswith(f"# The order\n{_GOAL}\n")
    assert "## src/app.py\n```python\nANSWER = 41\n" in asked
    assert asked.endswith("(none)\n")
    for step in _STEPS:
        assert step["step"] not in asked


_FAILS_NOWHERE = _TESTER_TEST.replace("app.answer() == 42", "app.ANSWER == 41")
_STAYS_FAILS = _TESTER_TEST.replace("isinstance(app.ANSWER, int)", "app.ANSWER == 7")
_BAD_TESTS = {
    "not_python": ("```python\ndef test_new_x(:\n```", "not valid Python"),
    "no_block": ("I would test it by hand.", "no ```python block"),
    "does_not_import": (
        # Used, or ruff would take the import out.
        _TESTER_TEST.replace("import app\n", "import app\nimport gone\n").replace(
            "app.answer()", "gone.answer()"
        ),
        "pytest ran no test in it",
    ),
    "nothing_fails": (_FAILS_NOWHERE, "no test_new_... test fails on today's code"),
    "stays_fails": (_STAYS_FAILS, "fails on today's code: test_stays_a_whole_number"),
    "no_sentence": (
        _TESTER_TEST.replace('    """The answer is 42."""\n', ""),
        "no docstring that says what it checks: test_new_the_answer_is_42",
    ),
    "other_name": (_TESTER_TEST.replace("test_stays_", "test_"), "not named"),
    "left_out": (
        _TESTER_TEST.replace(
            "def test_stays", "@pytest.mark.integration\ndef test_stays"
        ).replace("import app\n", "import app\nimport pytest\n"),
        "was not run: test_stays_a_whole_number",
    ),
}


@pytest.mark.parametrize(("bad", "why"), _BAD_TESTS.values(), ids=_BAD_TESTS.keys())
async def test_a_test_that_cannot_be_used_gets_one_more_try(
    project: Path, bad: str, why: str
) -> None:
    ai = _StandInAI(tester=(bad, _TESTER_TEST))
    result, _ = await _solve(project, ai)
    assert result.proposal_id == "p-1", result
    first, second = ai.tester_prompts
    assert second.startswith(first.rstrip("\n"))
    assert "Your test cannot be used yet." in second
    assert bad in second and why in second

    ai = _StandInAI(tester=(bad, bad, _TESTER_TEST))
    result, submit = await _solve(project, ai)
    submit.assert_not_awaited()
    assert result.reason == "no_usable_test"
    assert why in result.detail
    assert [t["answer"] for t in result.tried["test"]["tries"]] == [bad, bad]
    assert ai.prompts == []


# Run 06fa44c3: ruff calls the fix for this unsafe, so nothing takes it out.
_UNUSED_UNPACKED = _TESTER_TEST.replace(
    "    assert app.answer() == 42\n",
    "    calls, got = divmod(app.answer(), 100)\n    assert got == 42\n",
)
# Ruff sorts these imports itself; that is no reason to ask again.
_SAFELY_FIXED = _TESTER_TEST.replace("import app\n", "import os\nimport app\n")


@pytest.fixture
def strict_project(project: Path) -> Path:
    """The project's own ruff settings decide, not ruff's defaults."""
    with (project / "pyproject.toml").open("a") as settings:
        settings.write('\n[tool.ruff.lint]\nselect = ["F", "I", "RUF059"]\n')
    _git(project, "add", "pyproject.toml")
    _git(project, "commit", "-q", "-m", "strict")
    return project


async def test_a_style_fault_in_the_test_goes_back_to_its_author(
    strict_project: Path,
) -> None:
    ai = _StandInAI(tester=(_UNUSED_UNPACKED, _TESTER_TEST))
    result, submit = await _solve(strict_project, ai)

    assert result.proposal_id == "p-1", result
    assert "calls" not in submit.await_args.kwargs["patch"]
    _, second = ai.tester_prompts
    assert "RUF059 Unpacked variable `calls` is never used" in second
    first_try, second_try = result.tried["test"]["tries"]
    assert "RUF059" in first_try["problem"]
    assert "problem" not in second_try


async def test_the_author_hears_of_style_and_of_the_run_in_one_answer(
    strict_project: Path,
) -> None:
    both = _UNUSED_UNPACKED.replace("isinstance(app.ANSWER, int)", "app.ANSWER == 7")
    ai = _StandInAI(tester=(both, _TESTER_TEST))
    await _solve(strict_project, ai)
    assert "RUF059" in ai.tester_prompts[1]
    assert "fails on today's code: test_stays_a_whole_number" in ai.tester_prompts[1]


async def test_the_same_style_fault_twice_ends_the_order_before_the_builder(
    strict_project: Path,
) -> None:
    ai = _StandInAI(tester=(_UNUSED_UNPACKED, _UNUSED_UNPACKED, _TESTER_TEST))
    result, submit = await _solve(strict_project, ai)

    submit.assert_not_awaited()
    assert result.reason == "no_usable_test"
    assert "RUF059" in result.detail
    assert len(ai.tester_prompts) == 2
    assert ai.prompts == []


async def test_what_ruff_fixes_safely_costs_no_second_try(
    strict_project: Path,
) -> None:
    # As in an order that fails later, the record keeps the test that was run.
    ai = _StandInAI(
        source=_ONLY_SOURCE.replace("42", "43"), tester=(_SAFELY_FIXED, _TESTER_TEST)
    )
    ran: list[str] = []
    real_run = PytestSandboxRunner.run

    async def run(self: PytestSandboxRunner, code: str, *a: Any, **kw: Any) -> Any:
        ran.append(code)
        return await real_run(self, code, *a, **kw)

    with patch.object(PytestSandboxRunner, "run", new=run):
        result, _ = await _solve(strict_project, ai, plan=_plan()[1:])

    assert len(ai.tester_prompts) == 1
    checks = result.tried["checks"]
    assert [name for name, ok in checks.items() if not ok] == ["tests"]
    kept = result.tried["test"]["code"]
    assert "import os" not in kept  # unused: a safe fix
    assert ran[0] == kept
    in_patch = result.tried["patch"].split(f"+++ b/{_TESTER_FILE}\n", 1)[1]
    in_patch = in_patch.split("diff --git", 1)[0]
    added = [line[1:] for line in in_patch.splitlines() if line.startswith("+")]
    assert added == kept.splitlines()


async def test_ruff_that_cannot_run_is_not_held_against_the_test(
    project: Path,
) -> None:
    with (project / "pyproject.toml").open("a") as settings:
        settings.write('\n[tool.ruff.lint]\nselect = ["NO-SUCH-RULE"]\n')
    _git(project, "add", "pyproject.toml")
    _git(project, "commit", "-q", "-m", "broken settings")
    ai = _StandInAI(tester=(_TESTER_TEST, _TESTER_TEST))
    result, submit = await _solve(project, ai)

    submit.assert_not_awaited()
    assert result.reason == "test_not_checked"
    assert "ruff could not run" in result.detail
    assert "NO-SUCH-RULE" in result.detail
    assert len(ai.tester_prompts) == 1
    assert ai.prompts == []


async def test_a_question_instead_of_a_test_ends_the_order(project: Path) -> None:
    ai = _StandInAI(tester=("CANNOT TEST\nWhich answer, 42 or 43?",))
    result, submit = await _solve(project, ai)
    submit.assert_not_awaited()
    assert result.reason == "order_cannot_be_tested"
    assert result.detail.endswith("Question: Which answer, 42 or 43?")
    assert ai.prompts == []


async def test_a_run_that_did_not_happen_is_not_held_against_the_test(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "will.test_generation.sandbox.run_in_sandbox",
        AsyncMock(side_effect=OSError("no sandbox here")),
    )
    ai = _StandInAI(tester=(_TESTER_TEST, _TESTER_TEST))
    result, _ = await _solve(project, ai)
    assert result.reason == "test_not_run"
    assert "no sandbox here" in result.detail
    assert len(ai.tester_prompts) == 1
    assert ai.prompts == []


async def test_a_plan_that_only_changes_tests_does_not_ask_the_tester(
    project: Path,
) -> None:
    ai = _StandInAI(
        test="import app\n\n\ndef test_answer():\n    assert 41 == app.ANSWER\n"
    )
    result, submit = await _solve(project, ai, plan=_plan()[:1])
    assert result.proposal_id == "p-1", result
    assert submit.await_args.kwargs["tests_note"] is None
    assert ai.tester_prompts == []
    assert "independent test" not in ai.builder_was_sent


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
    async with ProposalService.open() as service:
        shown = (await service.get(pid)).risk.risk_factors
    assert "New: failed before, passes now - The answer is 42." in shown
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
    test_file = next(path for path in changed if "test_order_" in path)
    assert changed == ["src/app.py", test_file, "tests/test_app.py"]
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
