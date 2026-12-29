# tests/will/agents/test_test_gen_cognitive_delegate__used_code.py
"""The test writer is shown what the function under test uses (#1698).

CoreContext, ContextService, the agent and the prompt files are the real ones.
Only the AI client is a stand-in: it keeps what it was asked.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pytest

from body.infrastructure.bootstrap import build_context_service
from body.infrastructure.storage.file_handler import FileHandler
from body.services.file_service import FileService
from body.services.service_registry import ServiceRegistry
from shared.context import CoreContext
from shared.infrastructure.git_service import GitService
from shared.protocols.cognitive_flow_delegate import CognitiveStepError
from will.agents import test_gen_cognitive_delegate as mod
from will.agents.acceptance.conditions import AcceptanceResult


_STORE = '''
class Store:
    """Keeps things."""

    def put(self, key: str, *, twice: bool = False) -> bool: ...


class Shelf:
    def tidy(self) -> None: ...
'''
_SOURCE = """
from __future__ import annotations

import json
from body.store import Shelf, Store


def keep(key: str) -> bool:
    return Store().put(key)


def plain(key: str) -> str:
    return json.dumps(key)


class Keeper:
    def __init__(self, store: Store) -> None:
        self._store = store

    def keep(self, key: str) -> bool:
        return self._store.put(key)
"""
_PUT = "def put(self, key: str, *, twice: bool=False) -> bool: ..."
_IMPORT = "from body.store import Store\n"


class _Client:
    """Never answers with code, unless told to: every attempt is asked for."""

    def __init__(self, reply: str = "```python") -> None:
        self.reply = reply
        self.prompts: list[str] = []
        self.systems: list[str] = []

    async def make_request_with_system_async(
        self, prompt: str, system_prompt: str, **_: Any
    ) -> str:
        self.prompts.append(prompt)
        self.systems.append(system_prompt)
        return self.reply

    async def aget_client_for_role(self, _role: str) -> _Client:
        return self


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    (tmp_path / ".git").mkdir()
    (tmp_path / "src/body").mkdir(parents=True)
    (tmp_path / "src/body/store.py").write_text(_STORE, encoding="utf-8")
    (tmp_path / "src/body/keep.py").write_text(_SOURCE, encoding="utf-8")
    return tmp_path


def _delegate(
    root: Path, client: _Client, factory: Any = build_context_service
) -> mod.TestGenCognitiveDelegate:
    context = CoreContext(
        registry=ServiceRegistry(repo_path=root),
        git_service=GitService(root),
        knowledge_service=None,  # type: ignore[arg-type]
        file_handler=FileHandler(str(root)),
        file_service=FileService(root),
        context_service_factory=factory,
    )
    context.cognitive_service = client
    return mod.TestGenCognitiveDelegate(context)


async def _write(delegate: mod.TestGenCognitiveDelegate, symbol: str) -> dict[str, Any]:
    return await delegate.execute_cognitive_step(
        "generate.test_snippet",
        {"source_file": "src/body/keep.py", "symbol_name": symbol},
    )


async def _prompts(root: Path, symbol: str) -> list[str]:
    client = _Client()
    with pytest.raises(CognitiveStepError):
        await _write(_delegate(root, client), symbol)
    assert len(client.prompts) > 1
    assert client.prompts[1].startswith("Fix the rejected test")
    return client.prompts


@pytest.mark.parametrize("symbol", ["keep", "Keeper.keep", "Keeper"])
async def test_the_import_and_its_methods_are_in_both_prompts(
    repo: Path, symbol: str
) -> None:
    for prompt in (await _prompts(repo, symbol))[:2]:
        assert _IMPORT in prompt
        assert "# body.store.Store" in prompt
        assert _PUT in prompt
        # What it does not use: the other name of the same line, and json.
        assert "Shelf" not in prompt
        assert "import json" not in prompt


async def test_a_function_without_core_imports(repo: Path) -> None:
    for prompt in (await _prompts(repo, "plain"))[:2]:
        assert "import json" in prompt
        assert "body.store" not in prompt
        assert "What these offer" not in prompt


async def test_the_rules_allow_the_imports_that_are_shown(repo: Path) -> None:
    client = _Client()
    with pytest.raises(CognitiveStepError):
        await _write(_delegate(repo, client), "keep")
    for prompt, system in zip(client.prompts[:2], client.systems[:2], strict=True):
        assert "=== What this code uses ===" in prompt
        assert 'or the section "What this code uses"' in system


async def test_no_context_is_a_warning_and_said_in_the_prompt(
    repo: Path, caplog: pytest.LogCaptureFixture
) -> None:
    client = _Client()
    with caplog.at_level(logging.WARNING), pytest.raises(CognitiveStepError):
        await _write(_delegate(repo, client, factory=None), "keep")
    assert "cannot tell what" in caplog.text
    # Test writing went on, first try and retry, and both say what is missing.
    assert len(client.prompts) > 1
    assert all("(could not be read: " in prompt for prompt in client.prompts)


def _outcomes(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        r.getMessage()
        for r in caplog.records
        if r.levelno == logging.INFO and "on what it uses" in r.getMessage()
    ]


async def test_one_line_per_function(
    repo: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    refused = _Client()
    with pytest.raises(CognitiveStepError):
        await _write(_delegate(repo, refused), "keep")
    (line,) = _outcomes(caplog)
    assert f"keep.py::keep not accepted after {len(refused.prompts)} attempt" in line

    # Accepting runs pytest in CORE's sandbox; that is not what is tested here.
    async def _yes(*_: object) -> AcceptanceResult:
        return AcceptanceResult(accepted=True, violation_summary="")

    monkeypatch.setattr(mod.CompositeAcceptanceCondition, "evaluate", _yes)
    caplog.clear()
    result = await _write(
        _delegate(repo, _Client("```python\ndef test_keep(): ...\n```")), "keep"
    )
    (line,) = _outcomes(caplog)
    assert "keep.py::keep accepted after 1 attempt(s)" in line
    assert result["generated_code"] == "def test_keep(): ..."
    assert result["attempts"] == 1
    assert f"{result['used_code_chars']} characters" in line
