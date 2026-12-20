from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from shared.models.prompt_model import PromptModel


@pytest.mark.asyncio
# ID: a066e6af-7674-450f-bd63-a82ac4e1ea8d
async def test_PromptModel_invoke():
    manifest = MagicMock()
    manifest.model_max_tokens = 1024
    manifest.role = "assistant"

    model = PromptModel(
        manifest=manifest,
        system_prompt="You are helpful.",
        user_template="Hello {name}, welcome to {place}.",
    )

    client = MagicMock()
    client.make_request_with_system_async = AsyncMock(return_value="raw response")

    expected = "validated response"
    model._validate = MagicMock(return_value=expected)

    result = await model.invoke(client, {"name": "Alice", "place": "Wonderland"})

    assert result == expected
    client.make_request_with_system_async.assert_awaited_once_with(
        prompt="Hello Alice, welcome to Wonderland.",
        system_prompt="You are helpful.",
        max_tokens=1024,
        cognitive_role="assistant",
    )
    model._validate.assert_called_once_with("raw response")
