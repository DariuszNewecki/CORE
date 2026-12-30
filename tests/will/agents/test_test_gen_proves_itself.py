"""A generated test is accepted only if it notices faults (#1706).

Only the AI client is a stand-in. The prompts, the retry loop, the conditions,
the action and the sandbox runs are the real ones.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import pytest

from body.flows.executor import FlowExecutor
from body.flows.registry import FlowStep
from body.infrastructure.bootstrap import build_context_service
from body.infrastructure.storage.file_handler import FileHandler
from body.sandbox import repo_tests
from body.services.file_service import FileService
from body.services.service_registry import ServiceRegistry
from shared.context import CoreContext
from shared.infrastructure.git_service import GitService
from shared.protocols.cognitive_flow_delegate import CognitiveStepError
from will.agents import test_gen_cognitive_delegate as mod
from will.agents.acceptance.conditions import AcceptanceResult


_SOURCE = '''def ratio(part, whole):
    """Share of the whole."""
    if whole == 0:
        raise ValueError("whole is zero")
    if part > whole:
        return None
    return part / whole


def tell(sink):
    sink.append("x")
'''
_HEAD = "```python\nfrom __future__ import annotations\n\nimport pytest\n\nfrom provenmod.calc import ratio, tell\n\n\n"
_GOOD_CASE_ONLY = (
    f"{_HEAD}def test_ratio():\n    assert ratio(1, 2) == 0.5\n    assert pytest\n```"
)
_WITH_FAILURES = (
    f"{_HEAD}def test_ratio():\n    assert ratio(1, 2) == 0.5\n"
    "    assert ratio(3, 2) is None\n    assert ratio(2, 2) == 1\n"
    '    with pytest.raises(ValueError, match="whole is zero"):\n'
    "        ratio(1, 0)\n```"
)
_TELL = (
    f"{_HEAD}def test_tell():\n    sink = []\n    tell(sink)\n    assert sink\n"
    "    assert pytest\n```"
)


class _Client:
    def __init__(self, *replies: str) -> None:
        self.replies = replies
        self.prompts: list[str] = []
        self.systems: list[str] = []

    async def make_request_with_system_async(
        self, prompt: str, system_prompt: str, **_: Any
    ) -> str:
        self.prompts.append(prompt)
        self.systems.append(system_prompt)
        return self.replies[min(len(self.prompts), len(self.replies)) - 1]

    async def aget_client_for_role(self, _role: str) -> _Client:
        return self


@pytest.fixture
def recorded(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    store = AsyncMock()
    monkeypatch.setattr(repo_tests, "_persist_result_to_db", store)
    return store


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, recorded: AsyncMock) -> Path:
    (tmp_path / ".git").mkdir()
    (tmp_path / "src/provenmod").mkdir(parents=True)
    (tmp_path / "src/provenmod/__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "src/provenmod/calc.py").write_text(_SOURCE, encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text(
        '[tool.pytest.ini_options]\npythonpath = ["src"]\n', encoding="utf-8"
    )
    monkeypatch.setattr(
        "shared.infrastructure.bootstrap_registry.BootstrapRegistry.get_repo_path",
        lambda: tmp_path,
    )
    # The small repository has no law of its own for these two.
    monkeypatch.setattr(FileHandler, "_guard_paths", lambda *_a, **_k: None)

    async def _yes(*_: object) -> AcceptanceResult:
        return AcceptanceResult(accepted=True, violation_summary="")

    monkeypatch.setattr(mod.IntentGuardAcceptanceCondition, "evaluate", _yes)
    return tmp_path


def _context(root: Path, client: _Client) -> CoreContext:
    context = CoreContext(
        registry=ServiceRegistry(repo_path=root),
        git_service=GitService(root),
        knowledge_service=None,  # type: ignore[arg-type]
        file_handler=FileHandler(str(root)),
        file_service=FileService(root),
        context_service_factory=build_context_service,
    )
    context.cognitive_service = client
    return context


async def _write(root: Path, client: _Client, symbol: str) -> dict[str, Any]:
    delegate = mod.TestGenCognitiveDelegate(_context(root, client))
    return await delegate.execute_cognitive_step(
        "generate.test_snippet",
        {"source_file": "src/provenmod/calc.py", "symbol_name": symbol},
    )


def _files(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


async def test_only_the_good_case_is_refused_the_failures_too_are_accepted(
    repo: Path, recorded: AsyncMock
) -> None:
    before = _files(repo)
    client = _Client(_GOOD_CASE_ONLY, _WITH_FAILURES)
    result = await _write(repo, client, "ratio")

    assert len(client.prompts) == 2
    assert "Test the normal case and each failure" in client.prompts[0]
    retry = client.prompts[1]
    assert '- line 4: `raise ValueError("whole is zero")` was removed' in retry
    assert "- line 6: the return value `None` became `'broken'`" in retry
    assert "assert ratio(1, 2) == 0.5" in retry

    assert "pytest.raises(ValueError" in result["generated_code"]
    assert result["attempts"] == 2
    assert result["proof"] == "proven"
    assert result["breaks_tried"] == 6
    assert result["breaks_noticed"] >= 4
    assert result["used_code_chars"] > 0
    first, second = result["tries"]
    assert (first["try"], first["result"], first["check"]) == (
        1,
        "refused",
        "break check",
    )
    assert first["breaks_tried"] == 6
    assert first["breaks_noticed"] < 4
    assert (
        '- line 4: `raise ValueError("whole is zero")` was removed' in first["reason"]
    )
    assert (second["try"], second["result"]) == (2, "accepted")
    assert second["breaks_noticed"] == result["breaks_noticed"]

    assert _files(repo) == before
    # The two runs on the real code are test records, those on broken code not.
    assert [c.args[0].ok for c in recorded.await_args_list] == [True, True]


async def test_nothing_to_break_is_accepted_and_said(repo: Path) -> None:
    result = await _write(repo, _Client(_TELL), "tell")
    assert result["attempts"] == 1
    assert result["proof"] == "not provable"
    assert result["breaks_tried"] == 0


async def test_no_sandbox_ends_the_loop_at_once(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = repo_tests.run_in_sandbox

    async def _only_real_code(tree: Any, targets: Any, **kw: Any) -> Any:
        if len(kw["overlay"]) > 1:
            return repo_tests.SandboxResult.not_run("service", "unavailable")
        return await real(tree, targets, **kw)

    monkeypatch.setattr(repo_tests, "run_in_sandbox", _only_real_code)
    client = _Client(_WITH_FAILURES)
    with pytest.raises(CognitiveStepError, match="acceptance_stopped"):
        await _write(repo, client, "ratio")
    assert len(client.prompts) == 1


async def test_a_refused_symbol_keeps_every_try_with_its_check_and_reason(
    repo: Path,
) -> None:
    """Three kinds of failure, then the break check until the tries run out."""
    wrong = _GOOD_CASE_ONLY.replace("== 0.5", "== 7")
    client = _Client("no code here ```python", wrong, _GOOD_CASE_ONLY)
    params = {"source_file": "src/provenmod/calc.py", "symbol_name": "ratio"}
    step = await FlowExecutor(
        _context(repo, client),
        cognitive_delegate=mod.TestGenCognitiveDelegate(_context(repo, client)),
    )._execute_cognitive_step(
        FlowStep(ref_id="generate.test_snippet", kind="cognitive"), params, 0.0
    )

    assert not step.ok
    tries = json.loads(json.dumps(step.data))["tries"]
    assert step.data["attempts"] == len(client.prompts) == len(tries)
    assert [t["try"] for t in tries] == list(range(1, len(tries) + 1))
    assert {t["result"] for t in tries} == {"refused"}
    checks = [t["check"] for t in tries]
    assert checks[:2] == ["reply", "test run"]
    assert set(checks[2:]) == {"break check"}
    assert "assert 0.5 == 7" in tries[1]["reason"]
    assert "breaks_tried" not in tries[1]
    for refused in tries[2:]:
        assert refused["breaks_tried"] == 6
        assert refused["breaks_noticed"] < 4
        assert "it noticed only" in refused["reason"]


async def test_no_prompt_asks_for_the_good_case_only() -> None:
    folder = Path(mod.__file__).parents[2] / "shared/_prompts"
    for name in ("context_aware_test_gen", "context_aware_test_gen_repair"):
        text = "".join(
            p.read_text(encoding="utf-8") for p in sorted((folder / name).iterdir())
        )
        assert "happy path" not in text
        assert "each failure the symbol can produce" in text
        assert "ONE" in text
