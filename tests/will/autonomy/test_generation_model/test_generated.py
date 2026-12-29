from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from will.autonomy.test_generation_model import has_test_generation_model


@pytest.mark.asyncio
# ID: 7bbd51a6-792b-40a8-b5b9-3fc4c5254197
async def test_has_test_generation_model():
    from will.autonomy.test_generation_model import TEST_GEN_ROLE

    session = MagicMock()
    role = SimpleNamespace(role=TEST_GEN_ROLE)
    system_config = SimpleNamespace(operating_mode="normal")

    mind_instance = MagicMock()
    mind_instance.get_cognitive_roles = AsyncMock(return_value=[role])
    mind_instance.get_system_config = AsyncMock(return_value=system_config)
    mind_instance.get_llm_resources = AsyncMock(return_value=[MagicMock()])
    mind_instance.get_role_resource_assignments = AsyncMock(return_value=[MagicMock()])

    selector_result = [MagicMock()]

    with (
        patch(
            "body.services.mind_state_service.MindStateService",
            return_value=mind_instance,
        ),
        patch(
            "will.agents.resource_selector.ResourceSelector.select_resources_for_role",
            return_value=selector_result,
        ) as mock_select,
    ):
        result = await has_test_generation_model(session)

    assert result is True
    mock_select.assert_called_once()


import pytest

from will.autonomy.test_generation_model import refuse_when_no_model


@pytest.mark.asyncio
# ID: b5565695-af73-4eca-8678-e721de72e537
async def test_refuse_when_no_model():
    session = MagicMock()
    actions = MagicMock()

    with (
        patch(
            "will.autonomy.test_generation_model.is_test_generation",
            return_value=True,
        ),
        patch(
            "will.autonomy.test_generation_model.has_test_generation_model",
            new=AsyncMock(return_value=False),
        ),
    ):
        with pytest.raises(Exception) as exc_info:
            await refuse_when_no_model(session, actions)

    assert exc_info.value is not None
