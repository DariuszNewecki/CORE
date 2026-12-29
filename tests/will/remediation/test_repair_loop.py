# tests/will/remediation/test_repair_loop.py
"""The AI repair corrects its own fix, and may not pass by deleting code (#1684).

Real here: the prompt, the loop, the acceptance condition, the loss check, the
staged file, its alignment, and the patch made in a git worktree. Fake: the AI
client and the slow or database-bound checks (canary, assisted.validate_diff,
candidate and proposal submission). The budget is set to three attempts: the
law gives one for now (#1690, #1691), and the loop must keep working for when it
gives more.
"""

from __future__ import annotations

import json
import subprocess
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from body.infrastructure.storage.file_handler import FileHandler
from shared.infrastructure.git_service import GitService
from shared.infrastructure.intent.generation_budget import (
    GenerationBudget,
    TaskBudget,
)
from shared.models import AuditFinding, AuditSeverity
from shared.path_resolver import PathResolver
from will.remediation import ceremony as ceremony_module
from will.remediation.ceremony import RemediationCeremony
from will.remediation.models import _RemediationPlan


_FILE = "src/pkg/mod.py"
_ORIGINAL = '''"""A module."""

from __future__ import annotations


def total(values):
    """Add up."""
    result = 0
    for value in values:
        result += value
    if result < 0:
        raise ValueError(values)
    return result


def report(values):
    lines = []
    for value in values:
        lines.append(str(value))
    print("debug")
    text = ", ".join(lines)
    size = len(text)
    label = "size"
    return f"{text} {label} {size}"
'''
_FIRST = _ORIGINAL.replace('print("debug")', 'print("still here")')
_SECOND = _ORIGINAL.replace('    print("debug")\n', "")
_FINDINGS = [{"id": "f1", "payload": {"rule": "rule.a", "file_path": _FILE}}]


def _reply(code: str) -> str:
    return json.dumps({"code": code, "rationale": "r", "violations_addressed": []})


def _refusal(detail: str = "src/pkg/mod.py:18 [rule.a] print left", **data):
    return SimpleNamespace(
        ok=False,
        data={
            "validation_results": {"patch_applies": True, "tests": False},
            "failure_details": {"audit_rule_cleared:rule.a": detail},
            "checks_not_run": [],
            "error": detail,
            **data,
        },
    )


_OK = SimpleNamespace(ok=True, data={})


class _Run:
    """One ceremony on a real git repository, with what the fakes were asked."""

    def __init__(
        self,
        tmp_path: Path,
        monkeypatch,
        replies,
        verdicts,
        canary=None,
        attempts: int | None = 3,
    ):
        if attempts is not None:  # None: what the law says
            budget = GenerationBudget({"code_modification": TaskBudget(attempts, 600)})
            monkeypatch.setattr(
                "will.agents.prompt_model_iterative_agent.load_generation_budget",
                lambda: budget,
            )
        repo = tmp_path / "repo"
        (repo / "src/pkg").mkdir(parents=True)
        (repo / _FILE).write_text(_ORIGINAL, encoding="utf-8")
        (repo / ".gitignore").write_text("var/\n", encoding="utf-8")
        for args in (
            ["init", "-q"],
            ["add", "-A"],
            ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base"],
        ):
            subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)

        self.prompts: list[str] = []
        self.patches: list[str] = []
        self.candidate_args: dict = {}
        replies, verdicts = iter(replies), iter(verdicts)
        self.canary = canary or [(True, [])]
        self._crates = 0

        async def _ask(*, prompt, **_):
            self.prompts.append(prompt)
            return next(replies)

        git = GitService(repo)
        file_handler = FileHandler(str(repo))
        # A bare repository has no law; IntentGuard would refuse every write.
        file_handler._guard_paths = lambda *a, **k: None  # type: ignore[method-assign]
        client = SimpleNamespace(make_request_with_system_async=_ask)
        ctx = MagicMock(git_service=git, file_handler=file_handler)
        ctx.cognitive_service.aget_client_for_role = AsyncMock(return_value=client)

        async def _execute(action_id, *, payload_files, **_):
            assert action_id == "crate.create"
            self._crates += 1
            crate_id = f"crate-{self._crates}"
            inbox = PathResolver(repo).workflows_dir / "crates" / "inbox"
            for path, content in payload_files.items():
                staged = inbox / crate_id / path
                staged.parent.mkdir(parents=True)
                staged.write_text(content, encoding="utf-8")
            return SimpleNamespace(ok=True, data={"crate_id": crate_id})

        ctx.action_executor.execute = _execute

        class _Canary:
            def __init__(self, _ctx):
                pass

            async def validate_crate_by_id(_self, _crate_id):
                return self.canary.pop(0) if len(self.canary) > 1 else self.canary[0]

        monkeypatch.setattr(
            "body.services.crate_processing_service.CrateProcessingService", _Canary
        )

        async def _validate(*, params, **_):
            self.patches.append(params["patch"])
            return f"run-{len(self.patches)}", next(verdicts)

        for module in ("ceremony", "acceptance"):  # main had it in the ceremony
            (
                monkeypatch.setattr(
                    f"will.remediation.{module}.submit_and_persist_fix",
                    _validate,
                    raising=False,
                )
                if _importable(f"will.remediation.{module}")
                else None
            )

        async def _candidate(**kwargs):
            self.candidate_args = kwargs
            return MagicMock(candidate_id="cand-1", production_set=[_FILE])

        monkeypatch.setattr(ceremony_module, "build_validated_candidate", _candidate)
        monkeypatch.setattr(
            ceremony_module, "build_assisted_lane_proposal", MagicMock()
        )
        monkeypatch.setattr(ceremony_module, "ProposalMapper", MagicMock())
        self.submit = AsyncMock(return_value="prop-1")
        monkeypatch.setattr(ceremony_module, "submit_ceremony_proposal", self.submit)

        self.blackboard = AsyncMock()
        self.blackboard.worker_uuid = uuid.uuid4()
        self.ceremony = RemediationCeremony(ctx, "rule.a", self.blackboard)
        monkeypatch.setattr(
            self.ceremony, "_check_atomic_action_coverage", lambda _f: None
        )
        self.plan = _RemediationPlan(
            file_path=_FILE,
            original_source=_ORIGINAL,
            baseline_sha=git.get_current_commit(),
            violations_summary="[]",
            architectural_context={},
            context_text="",
        )

    async def go(self, findings=None) -> bool:
        return await self.ceremony._execute_file(
            _FILE, findings or _FINDINGS, self.plan
        )

    @property
    def failure(self) -> str:
        self.blackboard.post_failed.assert_awaited_once()
        return self.blackboard.post_failed.await_args.args[3]


def _importable(name: str) -> bool:
    import importlib.util

    return importlib.util.find_spec(name) is not None


# --- the loop -----------------------------------------------------------------


async def test_first_fix_fails_second_passes(tmp_path, monkeypatch) -> None:
    """One proposal, from the second fix; the second call has the first error
    and the first code."""
    run = _Run(
        tmp_path, monkeypatch, [_reply(_FIRST), _reply(_SECOND)], [_refusal(), _OK]
    )

    assert await run.go() is True

    assert len(run.prompts) == 2
    assert "[rule.a] print left" not in run.prompts[0]
    assert "[rule.a] print left" in run.prompts[1]
    assert 'print("still here")' in run.prompts[1]
    run.submit.assert_awaited_once()
    assert run.candidate_args["validation_run_id"] == "run-2"
    assert run.candidate_args["patch"] == run.patches[1]
    assert 'print("debug")' in run.patches[1]
    assert "still here" not in run.patches[1]
    run.blackboard.mark_findings.assert_not_awaited()
    report = run.blackboard.post_report.await_args.kwargs["payload"]
    assert report["attempts"] == 2
    assert "print left" in report["refusals"][0]


async def test_under_the_law_a_refused_fix_is_not_tried_again(
    tmp_path, monkeypatch
) -> None:
    run = _Run(
        tmp_path,
        monkeypatch,
        [_reply(_FIRST), _reply(_SECOND)],
        [_refusal("the reason"), _OK],
        attempts=None,
    )

    assert await run.go() is False

    assert len(run.prompts) == 1
    run.blackboard.mark_findings.assert_awaited_once_with(_FINDINGS, "abandoned")
    assert "1 attempt(s)" in run.failure
    assert "the reason" in run.failure
    run.submit.assert_not_awaited()


async def test_three_failed_attempts_abandon_once(tmp_path, monkeypatch) -> None:
    run = _Run(
        tmp_path,
        monkeypatch,
        [_reply(_FIRST)] * 3,
        [_refusal("first"), _refusal("second"), _refusal("third error")],
    )

    assert await run.go() is False

    assert len(run.prompts) == 3
    run.blackboard.mark_findings.assert_awaited_once_with(_FINDINGS, "abandoned")
    assert "3 attempt(s)" in run.failure
    assert "third error" in run.failure
    run.submit.assert_not_awaited()


@pytest.mark.parametrize(
    ("bad_reply", "told"),
    [
        ("", "empty response"),
        ("I cannot do this.", '"code"'),
        ('{"code": "x = 1"', "not a valid JSON object"),
        ('{"code": ""}', 'no "code" field'),
        (json.dumps({"code": "def broken(:\n"}), "not valid Python"),
    ],
)
async def test_unusable_reply_is_tried_again(
    tmp_path, monkeypatch, bad_reply, told
) -> None:
    run = _Run(tmp_path, monkeypatch, [bad_reply, _reply(_SECOND)], [_OK])

    assert await run.go() is True
    assert len(run.prompts) == 2
    assert told in run.prompts[1]


async def test_unchanged_file_is_tried_again(tmp_path, monkeypatch) -> None:
    run = _Run(tmp_path, monkeypatch, [_reply(_ORIGINAL), _reply(_SECOND)], [_OK])

    assert await run.go() is True
    assert "changes nothing" in run.prompts[1]


async def test_change_that_formatting_undoes_is_tried_again(
    tmp_path, monkeypatch
) -> None:
    only_layout = _ORIGINAL.replace("result = 0", "result  =  0")
    run = _Run(tmp_path, monkeypatch, [_reply(only_layout), _reply(_SECOND)], [_OK])

    assert await run.go() is True
    assert "changes nothing" in run.prompts[1]
    assert len(run.patches) == 1


async def test_canary_finding_in_the_file_is_tried_again(tmp_path, monkeypatch) -> None:
    own = AuditFinding(
        check_id="rule.b", severity=AuditSeverity.BLOCK, message="own", file_path=_FILE
    )
    run = _Run(
        tmp_path,
        monkeypatch,
        [_reply(_FIRST), _reply(_SECOND)],
        [_OK],
        canary=[(False, [own]), (True, [])],
    )

    assert await run.go() is True
    assert "[rule.b] own" in run.prompts[1]


# --- where it stops ------------------------------------------------------------


def _finding(check_id: str, file_path: str) -> AuditFinding:
    return AuditFinding(
        check_id=check_id,
        severity=AuditSeverity.BLOCK,
        message="broken",
        file_path=file_path,
    )


@pytest.mark.parametrize(
    ("verdict", "canary", "said"),
    [
        (_OK, (False, [_finding("infra.canary_crash", "x")]), "could not run"),
        (_OK, (False, [_finding("rule.b", "src/other.py")]), "src/other.py"),
        (_refusal(checks_not_run=["tests"]), None, "print left"),
        (
            SimpleNamespace(
                ok=False,
                data={
                    "validation_results": {"patch_applies": False},
                    "error": "git apply failed",
                },
            ),
            None,
            "git apply failed",
        ),
        (SimpleNamespace(ok=False, data={"error": "boom"}), None, "boom"),
    ],
)
async def test_stops_when_another_attempt_cannot_help(
    tmp_path, monkeypatch, verdict, canary, said
) -> None:
    run = _Run(
        tmp_path,
        monkeypatch,
        [_reply(_SECOND)] * 3,
        [verdict] * 3,
        canary=[canary] if canary else None,
    )

    assert await run.go() is False
    assert len(run.prompts) == 1
    assert said in run.failure
    run.blackboard.mark_findings.assert_awaited_once_with(_FINDINGS, "abandoned")


async def test_stops_when_the_crate_or_the_diff_cannot_be_made(
    tmp_path, monkeypatch
) -> None:
    for step in ("_pack_crate", "_generate_patch"):
        run = _Run(tmp_path / step, monkeypatch, [_reply(_SECOND)] * 3, [_OK])
        monkeypatch.setattr(run.ceremony, step, AsyncMock(return_value=None))
        assert await run.go() is False
        assert len(run.prompts) == 1


async def test_finding_without_rule_id_stops_before_the_first_call(
    tmp_path, monkeypatch
) -> None:
    run = _Run(tmp_path, monkeypatch, [_reply(_SECOND)], [_OK])

    assert await run.go([{"id": "f1", "payload": {"file_path": _FILE}}]) is False
    assert run.prompts == []
    assert "no resolvable rule id" in run.failure


@pytest.mark.parametrize(
    "limits",
    [
        {},
        {"max_share_removed": 0.1},
        {"max_statements_removed": 3},
        {"max_share_removed": "a lot", "max_statements_removed": 3},
        {"max_share_removed": 10, "max_statements_removed": 3},
    ],
)
async def test_refuses_without_the_limits_in_the_law(
    tmp_path, monkeypatch, limits
) -> None:
    from shared.infrastructure.intent.operational_config import (
        OperationalConfig,
        _load_from_sec,
    )

    config = _load_from_sec({"repair_loss": limits}, OperationalConfig)
    monkeypatch.setattr(ceremony_module, "load_operational_config", lambda: config)
    run = _Run(tmp_path, monkeypatch, [_reply(_SECOND)], [_OK])

    assert await run.go() is False
    assert run.prompts == []
    assert "operational_config.yaml" in run.failure
    # Not the finding's fault: "abandoned" would use up its attempts.
    run.blackboard.mark_findings.assert_awaited_once_with(_FINDINGS, "indeterminate")


# --- the AI "passes" by deleting code --------------------------------------------


_REMOVED = _ORIGINAL[: _ORIGINAL.index("def report")]
_EMPTIED = _REMOVED + "def report(values):\n    pass\n"
_LESS = _ORIGINAL.replace(
    '    print("debug")\n    text = ", ".join(lines)\n    size = len(text)\n'
    '    label = "size"\n    return f"{text} {label} {size}"\n',
    '    return ", ".join(lines)\n',
)


@pytest.mark.parametrize(
    ("cheat", "told"),
    [
        (_REMOVED, "function removed: report"),
        (_EMPTIED, "function emptied: report"),
        (_LESS, "4 of 16 statements removed (25%)"),
    ],
)
async def test_deleting_code_is_refused_and_named(
    tmp_path, monkeypatch, cheat, told
) -> None:
    """Every other check would say yes to it."""
    run = _Run(tmp_path, monkeypatch, [_reply(cheat)] * 3, [_OK] * 3)

    assert await run.go() is False
    assert len(run.prompts) == 3
    assert told in run.prompts[1]
    assert run.patches == []
    run.submit.assert_not_awaited()


async def test_a_guessed_name_is_refused_before_the_crate_and_told(
    tmp_path, monkeypatch
) -> None:
    guess = _ORIGINAL.replace('print("debug")', 'getattr(values, "log", None)')
    run = _Run(tmp_path, monkeypatch, [_reply(guess), _reply(_SECOND)], [_OK])

    assert await run.go() is True
    assert run._crates == 1
    assert "getattr(values, 'log', None)" in run.prompts[1]
    assert "Call the member directly" in run.prompts[1]


async def test_a_little_lost_per_attempt_does_not_get_through(
    tmp_path, monkeypatch
) -> None:
    """Attempt 3 loses one statement against attempt 2, and too much against the
    original."""
    three_gone = _LESS.replace(
        '    return ", ".join(lines)\n',
        '    text = ", ".join(lines)\n    return text\n',
    )
    run = _Run(
        tmp_path,
        monkeypatch,
        [_reply(_SECOND), _reply(three_gone), _reply(_LESS)],
        [_refusal("one"), _refusal("two"), _OK],
    )

    assert await run.go() is False
    assert len(run.patches) == 2
    assert "statements removed (25%)" in run.failure
    run.submit.assert_not_awaited()
