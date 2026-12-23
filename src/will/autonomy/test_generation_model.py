# src/will/autonomy/test_generation_model.py
"""
Can CORE write tests at all: does a model serve the test-generation role? (#1633)

Asks the same question, of the same rows, as the call itself: the role's
resources as ResourceSelector picks them. Without one, a test proposal fails
the moment it runs. So none is queued, and one already queued waits, approved,
until a model is configured; no symbol attempt is spent.
"""

from __future__ import annotations

from typing import Any

from shared.exceptions import GovernanceInstrumentError
from will.autonomy.daily_spend_cap import TEST_GEN_ROLE, is_test_generation


INSTRUMENT = "test_generation_model"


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
