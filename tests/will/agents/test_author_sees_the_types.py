"""The prompt an order's author really gets shows the definitions of the CORE
types it needs (#1741). Only the AI client is a stand-in, and it keeps what it
is sent; the definitions come from CORE's own source."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

import body.atomic  # noqa: F401  -- body.atomic ↔ will.autonomy import order
from shared.infrastructure.context.limb_workspace import LimbWorkspace
from shared.infrastructure.context.service import ContextService
from shared.models.execution_models import ExecutionTask, TaskParams
from will.agents.coder_agent import CoderAgent


_ROOT = Path(__file__).resolve().parents[3]
_FILE = "src/will/phases/style_check_phase.py"
_GOAL = "Let the phase read a RefusalResult."


class _Client:
    def __init__(self) -> None:
        self.sent: list[str] = []

    async def make_request_with_system_async(self, *, prompt: str, **_: Any) -> str:
        self.sent.append(prompt)
        return "```python\nimport os\n\n\ndef answer():\n    return os.sep\n```"


@pytest.fixture
def client() -> _Client:
    return _Client()


@pytest.fixture
def coder(client: _Client, monkeypatch: pytest.MonkeyPatch) -> CoderAgent:
    pipeline = MagicMock()
    pipeline.process.side_effect = lambda prompt: prompt
    service = ContextService(project_root=str(_ROOT))
    monkeypatch.setattr(service, "build_for_task", AsyncMock(return_value={}))
    cognitive = MagicMock()
    cognitive.aget_client_for_role = AsyncMock(return_value=client)
    cognitive.get_embedding_for_code = AsyncMock(return_value=None)
    agent = CoderAgent(
        cognitive_service=cognitive,
        executor=MagicMock(),
        prompt_pipeline=pipeline,
        auditor_context=MagicMock(),
        repo_root=_ROOT,
        context_service=service,
        workspace=LimbWorkspace(_ROOT),
    )
    monkeypatch.setattr(agent.tracer, "save_trace", AsyncMock())
    return agent


def _task() -> ExecutionTask:
    return ExecutionTask(
        step="Change it", action="file.edit", params=TaskParams(file_path=_FILE)
    )


async def test_the_first_draft_is_shown_named_and_imported_types(
    coder: CoderAgent, client: _Client
) -> None:
    await coder.generate_or_repair(_task(), _GOAL)
    (sent,) = client.sent
    assert "class RefusalResult:" in sent  # named in the goal, not imported
    assert "    refusal_type: str" in sent
    assert "# shared.models.workflow_models.PhaseResult\nclass PhaseResult:" in sent


@pytest.mark.parametrize("draft", ["x = 1\n", "def broken(:\n"])
async def test_a_repair_is_shown_them_too(
    coder: CoderAgent, client: _Client, draft: str
) -> None:
    await coder.generate_or_repair(
        _task(), _GOAL, pain_signal="NameError", previous_code=draft
    )
    (sent,) = client.sent
    assert "    refusal_type: str" in sent


async def test_what_cannot_be_read_is_said(
    coder: CoderAgent, client: _Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    broken = MagicMock(side_effect=OSError("disk"))
    monkeypatch.setattr(coder.context_service, "available_code", broken)
    await coder.generate_or_repair(_task(), _GOAL)
    assert "(could not be read: disk)" in client.sent[0]
