# tests/body/atomic/test_assisted_actions__failure_details.py
"""A failed finding validation says why, and runs every test of the file (#1684).

Real git, real ruff, real test-file discovery; only the rule audit and the
sandboxed pytest run are replaced.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from body.atomic.assisted_actions import action_assisted_validate_diff
from body.atomic.validation_details import (
    DETAIL_MAX_CHARS,
    capped,
    could_not_run,
    describe_findings,
    nothing_executed,
)
from shared.models import AuditFinding, AuditSeverity


_SRC = "src/pkg/mod.py"
_GENERATED = "tests/pkg/mod/test_generated.py"
_HAND_WRITTEN = "tests/pkg/test_mod.py"
_TEST = "from pkg import mod\n\n\ndef test_x() -> None:\n    assert mod.x\n"


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout


def _repo(root: Path, *tests: str) -> Path:
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "t@t.invalid")
    _git(root, "config", "user.name", "t")
    _git(root, "config", "commit.gpgsign", "false")
    for path, text in {_SRC: "x = 1\n", **dict.fromkeys(tests, _TEST)}.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text)
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "base")
    return root


def _run(ok: bool, **data: Any) -> MagicMock:
    base = {"status": "passed" if ok else "failed", "exit_code": 0 if ok else 1}
    return MagicMock(ok=ok, data={**base, "isolation": "service", **data})


async def _validate(
    root: Path,
    new_source: str = "x = 2\n",
    findings: list[dict[str, Any]] | None = None,
    runs: dict[str, MagicMock] | None = None,
) -> tuple[Any, AsyncMock]:
    (root / _SRC).write_text(new_source)
    patch_text = _git(root, "diff")
    _git(root, "checkout", "-q", "--", ".")

    worktree = MagicMock(repo_path=str(root))
    worktree.get_current_commit.return_value = "base-sha"
    ctx = MagicMock()
    ctx.git_service.create_worktree.return_value = worktree

    async def _tests(*, target: str, **_: Any) -> MagicMock:
        return (runs or {}).get(target, _run(True))

    run_tests = AsyncMock(side_effect=_tests)
    with (
        patch("body.sandbox.repo_tests.run_tests", run_tests),
        patch(
            "mind.governance.filtered_audit.run_filtered_audit",
            AsyncMock(return_value=(findings or [], {"rule.a"}, {})),
        ),
        patch("mind.governance.audit_context.AuditorContext") as auditor,
    ):
        auditor.return_value.load_knowledge_graph = AsyncMock()
        result = await action_assisted_validate_diff.__wrapped__(
            patch=patch_text,
            finding_rules=["rule.a"],
            subject_files=[_SRC],
            core_context=ctx,
        )
    return result, run_tests


async def test_a_passing_run_carries_no_failure_details(tmp_path: Path) -> None:
    result, _ = await _validate(_repo(tmp_path, _GENERATED))

    assert result.ok is True, result.data
    assert "failure_details" not in result.data
    assert "error" not in result.data
    assert result.data["tests_note"] is None


async def test_a_remaining_finding_shows_its_message(tmp_path: Path) -> None:
    finding = {
        "check_id": "rule.a",
        "file_path": _SRC,
        "line_number": 7,
        "message": "still too long",
    }
    elsewhere = {**finding, "file_path": "src/other.py", "message": "not yours"}
    result, _ = await _validate(
        _repo(tmp_path, _GENERATED), findings=[finding, elsewhere]
    )

    assert result.ok is False
    detail = result.data["failure_details"]["audit_rule_cleared:rule.a"]
    assert detail == f"{_SRC}:7 [rule.a] still too long"
    assert result.data["checks_not_run"] == []
    assert "still too long" in result.data["error"]


async def test_a_crashed_rule_is_named_as_not_run(tmp_path: Path) -> None:
    crash = {
        "check_id": "rule.a.enforcement_failure",
        "file_path": _SRC,
        "message": "engine raised",
    }
    result, _ = await _validate(_repo(tmp_path, _GENERATED), findings=[crash])

    assert result.data["checks_not_run"] == ["audit_rule_cleared:rule.a"]


async def test_a_ruff_error_shows_ruffs_output(tmp_path: Path) -> None:
    result, _ = await _validate(_repo(tmp_path, _GENERATED), "x = undefined_name\n")

    assert result.data["validation_results"]["ruff"] is False
    assert "undefined_name" in result.data["failure_details"]["ruff"]


async def test_a_failing_test_shows_pytests_output(tmp_path: Path) -> None:
    failed = _run(False, error="1 failed", stdout="E   assert 2 == 1")
    result, _ = await _validate(_repo(tmp_path, _GENERATED), runs={_GENERATED: failed})

    assert result.ok is False
    assert "assert 2 == 1" in result.data["failure_details"]["tests"]
    assert result.data["checks_not_run"] == []


async def test_a_failing_hand_written_test_blocks_the_fix(tmp_path: Path) -> None:
    """On main before #1684 this file was never run and the fix passed."""
    failed = _run(False, error="1 failed", stdout="E   hand-written says no")
    result, run_tests = await _validate(
        _repo(tmp_path, _GENERATED, _HAND_WRITTEN), runs={_HAND_WRITTEN: failed}
    )

    assert result.ok is False
    assert result.data["tests_run"] == [_GENERATED, _HAND_WRITTEN]
    assert "hand-written says no" in result.data["failure_details"]["tests"]
    markers = {c.kwargs["target"]: c.kwargs["markers"] for c in run_tests.mock_calls}
    assert markers == {
        _GENERATED: None,
        _HAND_WRITTEN: "not trio and not integration",
    }


async def test_a_file_without_a_test_passes_and_says_so(tmp_path: Path) -> None:
    result, run_tests = await _validate(_repo(tmp_path))

    assert result.ok is True
    run_tests.assert_not_called()
    # Nothing ran, so there is no "tests: true" to read as "tests passed".
    assert "tests" not in result.data["validation_results"]
    assert result.data["tests_note"] == f"No test covers this file: {_SRC}"


async def test_tests_all_left_out_by_the_filter_count_as_no_test(
    tmp_path: Path,
) -> None:
    left_out = _run(False, status="not_run", exit_code=5)
    result, _ = await _validate(
        _repo(tmp_path, _HAND_WRITTEN), runs={_HAND_WRITTEN: left_out}
    )

    assert result.ok is True
    assert result.data["tests_run"] == []
    assert result.data["tests_note"] == f"No test covers this file: {_SRC}"


async def test_passing_tests_beside_left_out_ones_are_a_pass(tmp_path: Path) -> None:
    """The sandbox service calls this run partial, so not ok; the validation
    asked for exactly that and every test that ran passed."""
    partial = _run(False, status="passed", exit_code=0, completeness="partial")
    result, _ = await _validate(
        _repo(tmp_path, _HAND_WRITTEN), runs={_HAND_WRITTEN: partial}
    )

    assert result.ok is True, result.data
    assert result.data["tests_run"] == [_HAND_WRITTEN]
    assert result.data["validation_results"]["tests"] is True


async def test_a_governed_test_left_out_by_the_sandbox_is_not_the_changes_fault(
    tmp_path: Path,
) -> None:
    """No filter was asked for here: not a pass, but no reason to retry."""
    partial = _run(False, status="passed", exit_code=0, completeness="partial")
    result, _ = await _validate(_repo(tmp_path, _GENERATED), runs={_GENERATED: partial})

    assert result.ok is False
    assert result.data["checks_not_run"] == ["tests"]


async def test_a_sandbox_that_did_not_start_is_named_as_not_run(
    tmp_path: Path,
) -> None:
    dead = _run(False, status="not_run", exit_code=-1, error="no sandbox")
    result, _ = await _validate(
        _repo(tmp_path, _HAND_WRITTEN), runs={_HAND_WRITTEN: dead}
    )

    assert result.ok is False
    assert result.data["checks_not_run"] == ["tests"]
    assert "no sandbox" in result.data["failure_details"]["tests"]


@pytest.mark.parametrize(
    ("status", "exit_code", "broken", "nothing"),
    [
        ("failed", 1, False, False),
        # A test module that no longer imports: the change's own fault.
        ("not_run", 2, False, False),
        ("not_run", 5, True, True),
        ("not_run", 0, True, True),
        ("not_run", -1, True, False),
        ("timeout", 1, True, False),
        ("error", 3, True, False),
    ],
)
def test_a_wrong_change_and_a_broken_run_are_told_apart(
    status: str, exit_code: int, broken: bool, nothing: bool
) -> None:
    data = {"status": status, "exit_code": exit_code}
    assert could_not_run(data) is broken
    assert nothing_executed(data) is nothing


def test_long_details_are_cut_and_marked() -> None:
    text = "a" * DETAIL_MAX_CHARS + "END"
    assert capped(text).endswith("\n...")
    assert capped(text, keep_end=True).endswith("END")
    many = [{"check_id": "r", "file_path": "f", "message": str(n)} for n in range(25)]
    assert describe_findings(many).endswith("... and 5 more")


def test_a_type_error_shows_what_mypy_said() -> None:
    finding = AuditFinding(
        check_id="quality.type_safety",
        severity=AuditSeverity.BLOCK,
        message="1 type error(s) in src/a.py",
        file_path="src/a.py",
        context={"sample_issues": ['src/a.py:3: "A" has no attribute "guess"']},
    )
    for form in (finding, finding.as_dict()):
        assert 'src/a.py:3: "A" has no attribute "guess"' in describe_findings([form])
