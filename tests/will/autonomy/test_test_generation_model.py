"""#1633: without a model for the test-writing role, test proposals wait."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from shared.exceptions import GovernanceInstrumentError
from will.agents import test_gen_cognitive_delegate as delegate
from will.autonomy.test_generation_model import (
    has_test_generation_model,
    refuse_when_ai_cannot_be_asked,
    refuse_when_no_model,
)


_TEST_GEN = [SimpleNamespace(ref_id="flow.build_test_for_symbol")]
_CODER = SimpleNamespace(role="Coder", required_capabilities=["code"])
_PLANNER = SimpleNamespace(role="Planner", required_capabilities=[])


def _model(*capabilities: str, locality: str = "local") -> SimpleNamespace:
    return SimpleNamespace(
        name="m",
        provided_capabilities=list(capabilities),
        performance_metadata=None,
        locality=locality,
    )


def _mind(roles: list, resources: list):
    mind = MagicMock(
        get_cognitive_roles=AsyncMock(return_value=roles),
        get_llm_resources=AsyncMock(return_value=resources),
        get_role_resource_assignments=AsyncMock(return_value=[]),
        get_system_config=AsyncMock(
            return_value=SimpleNamespace(operating_mode="local_only")
        ),
    )
    return patch("body.services.mind_state_service.MindStateService", return_value=mind)


@pytest.mark.parametrize(
    ("roles", "resources", "expected"),
    [
        ([], [], False),
        ([_PLANNER], [_model("code")], False),
        ([_CODER], [], False),
        ([_CODER], [_model("embedding")], False),
        ([_CODER], [_model("code", locality="remote")], False),
        ([_CODER], [_model("code")], True),
    ],
)
async def test_only_a_model_the_role_can_use_counts(roles, resources, expected) -> None:
    with _mind(roles, resources):
        assert await has_test_generation_model(MagicMock()) is expected


async def test_a_test_proposal_is_blocked_and_other_work_is_not() -> None:
    with _mind([], []):
        await refuse_when_no_model(MagicMock(), [SimpleNamespace(ref_id="fix.ids")])
        with pytest.raises(GovernanceInstrumentError, match="no model is configured"):
            await refuse_when_no_model(MagicMock(), _TEST_GEN)


def _context(client: AsyncMock) -> SimpleNamespace:
    return SimpleNamespace(
        cognitive_service=SimpleNamespace(aget_client_for_role=client)
    )


async def test_the_prompts_of_this_release_fit_its_code() -> None:
    client = AsyncMock()
    await refuse_when_ai_cannot_be_asked(_context(client), _TEST_GEN)
    client.assert_awaited_once_with("Coder")


async def test_a_prompt_newer_than_the_code_holds_the_test_back() -> None:
    """2026-12-30: the prompt asked for `used_code` before the code sent it."""
    old_code = {
        name: given - {"used_code"} for name, given in delegate.PROMPT_INPUTS.items()
    }
    client = AsyncMock()
    with patch.object(delegate, "PROMPT_INPUTS", old_code):
        with pytest.raises(GovernanceInstrumentError, match="used_code"):
            await refuse_when_ai_cannot_be_asked(_context(client), _TEST_GEN)
        fix = [SimpleNamespace(ref_id="fix.ids")]
        await refuse_when_ai_cannot_be_asked(_context(client), fix)
    client.assert_not_awaited()


async def test_no_client_holds_the_test_back() -> None:
    client = AsyncMock(side_effect=RuntimeError("no key"))
    with pytest.raises(GovernanceInstrumentError, match="no key"):
        await refuse_when_ai_cannot_be_asked(_context(client), _TEST_GEN)
