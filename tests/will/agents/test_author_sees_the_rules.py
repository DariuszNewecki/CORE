# tests/will/agents/test_author_sees_the_rules.py
"""The prompt that is really sent carries the rules for the file (#1733).

Only the AI client is a stand-in: it keeps the system prompt it is given.
Checked with the law inside the repository, and as CORE runs live: a clone
without law, and the law beside it (``MIND``).
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

import body.atomic  # noqa: F401  -- body.atomic ↔ will.autonomy import order
from shared.ai import constitutional_envelope
from shared.config import settings
from shared.infrastructure.intent import intent_repository
from shared.models.execution_models import ExecutionTask, TaskParams
from shared.path_resolver import PathResolver
from will.agents.code_generation.code_generator import CodeGenerator
from will.agents.coder_agent import CoderAgent


_LAW = Path(__file__).resolve().parents[3] / ".intent"


@pytest.fixture(params=["law in the repository", "law beside the code"])
def repo(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    beside = request.param == "law beside the code"
    law = (tmp_path / "law" if beside else root) / ".intent"
    shutil.copytree(_LAW, law)
    monkeypatch.setattr(settings, "REPO_PATH", root)
    monkeypatch.setattr(settings, "MIND", law)
    monkeypatch.setattr(intent_repository, "_INTENT_REPO", None)
    monkeypatch.setattr(constitutional_envelope, "_config_cache", None)
    assert (root / ".intent").exists() is not beside
    return root


class _Client:
    def __init__(self) -> None:
        self.system_prompts: list[str] = []

    async def make_request_with_system_async(
        self, *, system_prompt: str, **_: Any
    ) -> str:
        self.system_prompts.append(system_prompt)
        return "```python\nimport os\n\n\ndef answer():\n    return os.sep\n```"


def _rule(file: str, index: int = 0) -> dict[str, Any]:
    return json.loads((_LAW / "rules" / file).read_text())["rules"][index]


def _task(path: str, task_type: str) -> ExecutionTask:
    return ExecutionTask(
        step="Change it",
        action="file.edit",
        params=TaskParams(file_path=path),
        task_type=task_type,
    )


@pytest.mark.parametrize("task_type", ["code_generation", "test_generation"])
async def test_the_author_is_sent_the_text_of_the_rules(
    repo: Path, task_type: str
) -> None:
    client = _Client()
    pipeline = MagicMock()
    pipeline.process.side_effect = lambda prompt: prompt
    generator = CodeGenerator(
        cognitive_service=MagicMock(
            aget_client_for_role=AsyncMock(return_value=client)
        ),
        path_resolver=PathResolver(repo),
        prompt_pipeline=pipeline,
        tracer=MagicMock(),
    )
    await generator.generate_code(
        _task("src/will/phases/audit_phase.py", task_type), "goal", "", "", ""
    )

    (sent,) = client.system_prompts
    for rule in (_rule("code/purity.json"), _rule("will/planning.json")):
        assert f"`{rule['id']}`" in sent
        assert rule["statement"].strip() in sent


async def test_the_repair_is_sent_them_too(repo: Path) -> None:
    client = _Client()
    coder = CoderAgent.__new__(CoderAgent)
    coder.cognitive_service = MagicMock(
        aget_client_for_role=AsyncMock(return_value=client),
        get_embedding_for_code=AsyncMock(return_value=None),
    )
    coder.tracer = MagicMock()
    coder.context_service = None
    await coder._repair_code(
        _task("src/will/phases/audit_phase.py", "code_generation"),
        "goal",
        "it fails",
        "x = 1",
    )

    (sent,) = client.system_prompts
    assert _rule("code/purity.json")["statement"].strip() in sent
