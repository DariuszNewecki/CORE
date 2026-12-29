"""When a test counts as proven (#1706). The runs themselves are scripted here;
tests/will/agents/test_test_gen_proves_itself.py does them for real."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from body.sandbox import break_proof
from shared.action_types import ActionResult
from shared.infrastructure.intent.operational_config import (
    GeneratedTestProofConfig,
    OperationalConfig,
    load_operational_config,
)


_NOTICED = {"status": "failed", "stdout": "x\nFAILED t.py::test_f - assert 1 == 2"}
_MISSED = {"status": "passed", "stdout": ""}
_SETUP = {"status": "failed", "stdout": "ERROR t.py::test_f - NameError"}
_TIMEOUT = {"status": "timeout", "stdout": ""}
_NOT_RUN = {"status": "not_run", "stdout": ""}
_SOURCE = "def f(a, b, c):\n    if a:\n        return b\n    if b:\n        return c\n    return a\n"


async def _prove(
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
    runs: list[dict[str, Any]],
    source: str = _SOURCE,
    config: GeneratedTestProofConfig | None = None,
    new_tests: tuple[str, ...] = ("test_f",),
) -> tuple[ActionResult, list[dict[str, Any]]]:
    calls: list[dict[str, Any]] = []

    async def _run(**kwargs: Any) -> ActionResult:
        calls.append(kwargs)
        data = runs[len(calls) - 1]
        return ActionResult(
            action_id="x", ok=data["status"] == "passed", data=dict(data)
        )

    monkeypatch.setattr(break_proof, "run_tests", _run)
    monkeypatch.setattr(
        break_proof,
        "load_operational_config",
        lambda: OperationalConfig(
            test_proof=config or GeneratedTestProofConfig(len(runs) or 6, 0.666)
        ),
    )
    (root / "m.py").write_text(source, encoding="utf-8")
    result = await break_proof.prove_on_breaks(
        source_file="m.py",
        symbol_name="f",
        test_file=("var/t.py", b"T"),
        new_tests=new_tests,
        repo_root=root,
        action_id="test.candidate_validate",
    )
    return result, calls


@pytest.mark.parametrize(
    ("runs", "ok", "noticed", "not_judged"),
    [
        ([_NOTICED, _NOTICED, _MISSED], True, 2, 0),
        ([_NOTICED, _MISSED], False, 1, 0),
        # Neither for nor against: 2 of the 3 that were judged.
        ([_NOTICED, _TIMEOUT, _NOTICED, _MISSED, _NOT_RUN], True, 2, 2),
        ([_MISSED, _SETUP, _SETUP], False, 0, 2),
    ],
)
async def test_two_thirds_of_the_judged_breaks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    runs: list[dict[str, Any]],
    ok: bool,
    noticed: int,
    not_judged: int,
) -> None:
    result, _ = await _prove(tmp_path, monkeypatch, runs)
    assert result.ok is ok
    assert result.data["proof"] == {
        "proof": "proven" if ok else "refused",
        "breaks_tried": len(runs),
        "breaks_noticed": noticed,
        "breaks_not_judged": not_judged,
    }


async def test_a_refusal_names_what_was_missed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result, calls = await _prove(tmp_path, monkeypatch, [_NOTICED, _MISSED])
    assert "only 1 of 2" in result.data["error"]
    assert "- line 3: the return value `b` became `None`" in result.data["error"]
    assert "the condition `a`" not in result.data["error"]  # that one was noticed
    for call in calls:
        assert call["target"] == "var/t.py::test_f"
        assert call["record"] is False
        assert dict(call["overlay"])["m.py"] != _SOURCE.encode()
    assert (tmp_path / "m.py").read_text(encoding="utf-8") == _SOURCE


@pytest.mark.parametrize(
    ("runs", "retryable"),
    [([_NOT_RUN, _NOT_RUN], False), ([_TIMEOUT, _NOT_RUN], True)],
)
async def test_nothing_judged_is_refused(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    runs: list[dict[str, Any]],
    retryable: bool,
) -> None:
    result, _ = await _prove(tmp_path, monkeypatch, runs)
    assert not result.ok
    assert result.data["retryable"] is retryable
    assert "could not be judged" in result.data["error"]


async def test_nothing_to_break_is_not_provable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result, calls = await _prove(tmp_path, monkeypatch, [], "def f(a):\n    a.b()\n")
    assert result.ok
    assert calls == []
    assert result.data["proof"] == {
        "proof": "not provable",
        "breaks_tried": 0,
        "breaks_noticed": 0,
    }


async def test_code_without_a_test_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result, calls = await _prove(tmp_path, monkeypatch, [], new_tests=())
    assert not result.ok
    assert calls == []


@pytest.mark.parametrize(
    "config",
    [
        GeneratedTestProofConfig(),
        GeneratedTestProofConfig(max_breaks=6),
        GeneratedTestProofConfig(min_share_noticed=0.666),
        GeneratedTestProofConfig(0, 0.666),
        GeneratedTestProofConfig(6, 0),
        GeneratedTestProofConfig(6, 1.5),
    ],
)
async def test_without_two_usable_numbers_nothing_is_accepted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, config: GeneratedTestProofConfig
) -> None:
    result, calls = await _prove(tmp_path, monkeypatch, [], config=config)
    assert not result.ok
    assert result.data["retryable"] is False
    assert calls == []


def test_the_law_gives_the_two_numbers() -> None:
    assert load_operational_config().test_proof == GeneratedTestProofConfig(6, 0.666)
