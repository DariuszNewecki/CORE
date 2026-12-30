# src/will/autonomy/test_generation_model.py
"""
Can CORE write tests at all: does a model serve the test-generation role? (#1633)

Asks the same question, of the same rows, as the call itself: the role's
resources as ResourceSelector picks them. Without one, a test proposal fails
the moment it runs. So none is queued, and one already queued waits, approved,
until a model is configured; no symbol attempt is spent.

Before a test is started it is also asked whether the AI can be asked now: do
the prompts want only what the running code gives, and is there a client
(#1720). CORE reads a prompt from its repository, which can be newer than the
code that runs.
"""

from __future__ import annotations

from typing import Any

from shared.exceptions import GovernanceInstrumentError
from will.autonomy.daily_spend_cap import TEST_GEN_ROLE, is_test_generation


INSTRUMENT = "test_generation_model"
PROMPT_INSTRUMENT = "test_generation_prompt"


# ID: 3d7a1c58-9e42-4f06-b8d3-6a5c0e2f7b91
async def has_test_generation_model(session: Any) -> bool:
    """True when at least one configured model can serve the test-writing role."""
    from body.services.mind_state_service import MindStateService
    from will.agents.resource_selector import ResourceSelector

    mind = MindStateService(session)
    roles = await mind.get_cognitive_roles()
    if not any(role.role == TEST_GEN_ROLE for role in roles):
        return False
    system_config = await mind.get_system_config()
    return bool(
        ResourceSelector.select_resources_for_role(
            TEST_GEN_ROLE,
            roles,
            await mind.get_llm_resources(),
            await mind.get_role_resource_assignments(),
            system_operating_mode=getattr(system_config, "operating_mode", ""),
        )
    )


# ID: 8b2f6e04-1a7d-4c93-95ce-d04b7f3a6e12
async def refuse_when_no_model(session: Any, actions: Any) -> None:
    """Raise GovernanceInstrumentError when a test-generation proposal would
    run without a model: blocked, not failed."""
    if is_test_generation(actions) and not await has_test_generation_model(session):
        raise GovernanceInstrumentError(
            instrument=INSTRUMENT,
            reason=f"no model is configured for role '{TEST_GEN_ROLE}'",
        )


# ID: c5ac4dd6-1139-4127-ab5f-4621536c8f13
async def refuse_when_ai_cannot_be_asked(core_context: Any, actions: Any) -> None:
    """Raise GovernanceInstrumentError when a test-generation proposal would
    fail before its first question to the AI: blocked, not failed."""
    if not is_test_generation(actions):
        return
    from shared.ai.prompt_model import PromptModel
    from will.agents.test_gen_cognitive_delegate import PROMPT_INPUTS

    try:
        for name, given in PROMPT_INPUTS.items():
            wanted = set(PromptModel.load(name).manifest.required_inputs)
            if wanted - given:
                raise ValueError(
                    f"prompt '{name}' wants {sorted(wanted - given)}, which the "
                    "running code does not give; it waits for the next deploy"
                )
        service = core_context.cognitive_service
        if service is None:
            service = await core_context.registry.get_cognitive_service()
        await service.aget_client_for_role(TEST_GEN_ROLE)
    except Exception as exc:
        raise GovernanceInstrumentError(
            instrument=PROMPT_INSTRUMENT,
            reason=f"the AI cannot be asked for a test: {exc}",
        ) from exc
