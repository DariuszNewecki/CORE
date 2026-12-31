# tests/will/agents/test_author_sees_the_rules.py
"""The prompt that is really sent carries the rules for the file: to the author
of the code (#1733) and to the planner (#1734).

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
from will.agents.planner_agent import PlannerAgent
from will.autonomy.plan_to_proposal import order_target_files
from will.orchestration.decision_tracer import DecisionTracer
from will.orchestration.goal_run_records import planner_decisions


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


_CODE = "```python\nimport os\n\n\ndef answer():\n    return os.sep\n```"
_PLAN = json.dumps(
    {
        "plan": [
            {
                "step": "Change it",
                "action": "file.edit",
                "params": {"file_path": "src/mind/a.py"},
            }
        ]
    }
)


class _Client:
    def __init__(self, answer: str = _CODE) -> None:
        self.answer = answer
        self.system_prompts: list[str] = []

    async def make_request_with_system_async(
        self, *, system_prompt: str, **_: Any
    ) -> str:
        self.system_prompts.append(system_prompt)
        return self.answer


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


def _all_rules() -> dict[str, str]:
    """Name and statement of each rule in .intent/rules/, read from the files."""
    documents = [json.loads(path.read_text()) for path in _LAW.glob("rules/**/*.json")]
    return {
        rule["id"]: rule["statement"].strip()
        for document in documents
        for rule in document["rules"]
    }


async def test_one_file_in_mind_gets_the_rules_of_its_layer(repo: Path) -> None:
    name = "architecture.mind.no_filesystem_writes"
    envelope = constitutional_envelope.ConstitutionalEnvelope.build(["src/mind/a.py"])
    assert f"`{name}`" in envelope.text
    assert _all_rules()[name] in envelope.text


async def _plan(
    repo: Path, monkeypatch: pytest.MonkeyPatch, goal: str
) -> tuple[str, list[dict[str, Any]]]:
    """The system prompt the planner's AI got for *goal*, and what is recorded."""
    tracer = DecisionTracer.__new__(DecisionTracer)  # without its directory on disk
    tracer.decisions = []
    monkeypatch.setattr("will.agents.planner_agent.DecisionTracer", lambda: tracer)
    client = _Client(_PLAN)
    planner = PlannerAgent(
        cognitive_service=MagicMock(
            aget_client_for_role=AsyncMock(return_value=client)
        ),
        repo_path=repo,
    )
    await planner.create_execution_plan(goal, "", order_target_files(goal, repo))
    (sent,) = client.system_prompts
    return sent, planner_decisions(planner)


@pytest.mark.parametrize("names_a_file", [True, False])
async def test_the_planner_is_sent_the_rules(
    repo: Path, monkeypatch: pytest.MonkeyPatch, names_a_file: bool
) -> None:
    """Also when the order names no file: then those that always apply."""
    (repo / "src/mind").mkdir(parents=True)
    (repo / "src/mind/a.py").write_text("")
    goal = "Change src/mind/a.py." if names_a_file else "Change something."
    sent, recorded = await _plan(repo, monkeypatch, goal)

    rules = _all_rules()
    for name in ("architecture.mind.no_filesystem_writes", "purity.no_dead_code"):
        assert f"`{name}`" in sent
        assert rules[name] in sent
    assert "unknown" not in sent.lower()
    (decision,) = recorded
    assert decision["context"]["rules"] == sent.count("(authority: ") > 0


async def test_a_plan_made_without_the_rules_says_so_on_the_record(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken() -> None:
        raise OSError("no law here")

    monkeypatch.setattr(intent_repository, "get_intent_repository", broken)
    _, (without, plan) = await _plan(repo, monkeypatch, "Change something.")
    assert without["chosen_action"] == "Planned without the rules"
    assert "no law here" in without["rationale"]
    assert plan["context"]["rules"] == 0
