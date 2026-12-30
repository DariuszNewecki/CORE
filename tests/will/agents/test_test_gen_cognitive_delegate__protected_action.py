# tests/will/agents/test_test_gen_cognitive_delegate__protected_action.py
"""The test writer is told how a test calls a protected action (#1718)."""

from __future__ import annotations

import ast
import asyncio
from pathlib import Path

import pytest

from body.atomic.assisted_actions import action_assisted_apply_diff
from body.atomic.fix.atomic_actions import action_fix_atomic_actions
from body.atomic.fix.docstrings import action_fix_docstrings
from body.atomic.fix.imports import action_fix_imports
from body.atomic.llm_setup_actions import action_setup_llm
from body.atomic.proposal_lifecycle_actions import action_claim_proposal
from shared.action_types import ActionImpact, ActionResult
from shared.atomic_action import atomic_action, get_action_metadata
from shared.governance_token import GovernanceBypassError, authorize_execution
from shared.protocols.cognitive_flow_delegate import CognitiveStepError
from shared.utils.test_gen_utils import extract_action_id
from tests.will.agents.test_test_gen_cognitive_delegate__used_code import (
    _Client,
    _delegate,
)


_SOURCE = """
from shared.atomic_action import atomic_action


@atomic_action(action_id="keep.it", intent="x", impact=None, policies=[])
async def action_keep(**kwargs):
    return None


def plain():
    return 1
"""
_CALL = "with authorize_execution('keep.it'):"


async def _prompts(root: Path, symbol: str) -> list[str]:
    (root / ".git").mkdir()
    (root / "src/body").mkdir(parents=True)
    (root / "src/body/keep.py").write_text(_SOURCE, encoding="utf-8")
    client = _Client()
    with pytest.raises(CognitiveStepError):
        await _delegate(root, client).execute_cognitive_step(
            "generate.test_snippet",
            {"source_file": "src/body/keep.py", "symbol_name": symbol},
        )
    assert len(client.prompts) > 1
    return client.prompts


async def test_both_prompts_say_how_to_call_it(tmp_path: Path) -> None:
    for prompt in await _prompts(tmp_path, "action_keep"):
        _, _, shown = prompt.partition("=== What this code uses ===")
        shown, _, _ = shown.partition("=== End of what this code uses ===")
        # Inside this section: the prompts allow only imports that it shows.
        assert "from shared.governance_token import authorize_execution" in shown
        assert _CALL in shown


async def test_nothing_is_said_for_an_ordinary_function(tmp_path: Path) -> None:
    for prompt in await _prompts(tmp_path, "plain"):
        assert "authorize_execution" not in prompt


@pytest.mark.parametrize(
    "action",
    [
        action_fix_atomic_actions,
        action_fix_docstrings,
        action_fix_imports,
        action_assisted_apply_diff,
        action_claim_proposal,
    ],
)
def test_the_id_shown_is_the_id_of_the_action(action) -> None:
    source = Path(action.__wrapped__.__code__.co_filename)
    shown = extract_action_id(source, action.__name__)
    assert shown is not None
    assert ast.literal_eval(shown) == get_action_metadata(action).action_id


def test_an_id_that_is_a_constant_is_shown_by_its_name() -> None:
    source = Path(action_setup_llm.__wrapped__.__code__.co_filename)
    shown = extract_action_id(source, "action_setup_llm")
    assert shown is not None
    assert (
        action_setup_llm.__wrapped__.__globals__[shown]
        == get_action_metadata(action_setup_llm).action_id
    )


def test_the_call_that_is_shown_passes_the_guard_and_a_direct_one_does_not() -> None:
    @atomic_action(
        action_id="keep.it", intent="x", impact=ActionImpact.READ_ONLY, policies=[]
    )
    async def action_keep(**kwargs) -> ActionResult:
        return ActionResult(action_id="keep.it", ok=True, data={})

    with pytest.raises(GovernanceBypassError):
        asyncio.run(action_keep())
    with authorize_execution("keep.it"):
        assert asyncio.run(action_keep()).ok
