"""LinterComplianceCheck: ruff then black, one violation per failing tool.

#1395 W14: the earlier version of this file ran the real ruff and black over
the whole repository (src and tests) three times. Each run hit the 30 s
linter timeout, and the tests passed because a timeout message is still a
list of strings: 90 s of CI per run that checked nothing. The command runner
is stubbed here, so each test checks one behaviour of the check itself.
Tool absence is covered in ../test_tool_absence_silent_skip.py.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from mind.logic.engines.workflow_gate.checks import linter
from mind.logic.engines.workflow_gate.checks.linter import LinterComplianceCheck
from shared.utils.subprocess_utils import SubprocessResult


def _stub(monkeypatch: pytest.MonkeyPatch, outcomes: dict[str, object]) -> list:
    """Stub the command runner: *outcomes* maps a tool name to its
    SubprocessResult, or to an exception to raise. Returns the argv list."""
    calls: list[list[str]] = []

    async def run(args: list[str], *_a: object, **_k: object) -> SubprocessResult:
        calls.append(args)
        outcome = outcomes[args[0]]
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome  # type: ignore[return-value]

    monkeypatch.setattr(linter, "run_command_async", run)
    return calls


def _ok() -> SubprocessResult:
    return SubprocessResult(stdout="", stderr="", returncode=0)


def test_check_type() -> None:
    assert LinterComplianceCheck().check_type == "linter_compliance"


def test_clean_code_has_no_violations(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _stub(monkeypatch, {"ruff": _ok(), "black": _ok()})
    assert asyncio.run(LinterComplianceCheck().verify(Path("a.py"), {})) == []
    assert calls == [["ruff", "check", "a.py"], ["black", "--check", "a.py"]]


def test_without_a_file_it_checks_src_and_tests(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _stub(monkeypatch, {"ruff": _ok(), "black": _ok()})
    asyncio.run(LinterComplianceCheck().verify(None, {}))
    assert calls == [
        ["ruff", "check", "src", "tests"],
        ["black", "--check", "src", "tests"],
    ]


def test_each_failing_tool_is_one_violation_with_its_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _stub(
        monkeypatch,
        {
            "ruff": SubprocessResult(stdout="F401 unused", stderr="", returncode=1),
            "black": SubprocessResult(stdout="", stderr="would reformat", returncode=1),
        },
    )
    assert asyncio.run(LinterComplianceCheck().verify(Path("a.py"), {})) == [
        "Ruff check failed: F401 unused",
        "Black format check failed: would reformat",
    ]


def test_a_timeout_is_reported_and_the_other_tool_still_runs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _stub(monkeypatch, {"ruff": TimeoutError(), "black": _ok()})
    violations = asyncio.run(LinterComplianceCheck().verify(Path("a.py"), {}))
    assert len(violations) == 1
    assert violations[0].startswith("Ruff check timed out")


def test_another_error_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    _stub(monkeypatch, {"ruff": _ok(), "black": OSError("boom")})
    assert asyncio.run(LinterComplianceCheck().verify(Path("a.py"), {})) == [
        "Black check error: boom"
    ]
