# tests/shared/infrastructure/llm/providers/test_anthropic_provider.py

"""AnthropicProvider on Claude 5 models: the answer is read from text blocks,
Sonnet 5.5 runs without up-front thinking, no sampling parameters are sent,
and a refusal fails loudly."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from shared.infrastructure.llm.providers.anthropic import AnthropicProvider


def _provider(model: str) -> AnthropicProvider:
    return AnthropicProvider(
        api_url="https://api.anthropic.com", model_name=model, api_key="k", timeout=5
    )


async def _call(model: str, data: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    response = MagicMock()
    response.json.return_value = data
    response.raise_for_status.return_value = None
    client = MagicMock()
    client.post = AsyncMock(return_value=response)
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=None)
    with patch(
        "shared.infrastructure.llm.providers.anthropic.httpx.AsyncClient",
        return_value=client,
    ):
        text = await _provider(model).chat_completion("q", "u", max_tokens=64)
    return text, client.post.await_args.kwargs["json"]


_TEXT = {"stop_reason": "end_turn", "content": [{"type": "text", "text": "[]"}]}


# ID: 6736df42-a59f-46ca-b963-6149671232d6
async def test_a_leading_thinking_block_is_skipped() -> None:
    data = {
        "stop_reason": "end_turn",
        "content": [
            {"type": "thinking", "thinking": "", "signature": "s"},
            {"type": "text", "text": '[{"a": 1}]'},
        ],
    }
    text, _ = await _call("claude-sonnet-5-5", data)
    assert text == '[{"a": 1}]'


# ID: 4a0c8f48-a3b7-46fc-971b-f6373bb06ed2
async def test_sonnet_5_5_runs_without_up_front_thinking_or_sampling() -> None:
    _, payload = await _call("claude-sonnet-5-5", _TEXT)
    assert payload["thinking"] == {"type": "between_tools"}
    assert not {"temperature", "top_p", "top_k"} & set(payload)


# ID: 3cad3651-b32c-4431-a2f9-17cedc4f1ed3
async def test_sonnet_4_6_payload_is_unchanged() -> None:
    _, payload = await _call("claude-sonnet-4-6", _TEXT)
    assert set(payload) == {"model", "max_tokens", "system", "messages"}


# ID: 9fd86864-4248-483e-bf82-ca5137cb2135
async def test_a_refusal_fails_loudly() -> None:
    data = {"stop_reason": "refusal", "content": []}
    with pytest.raises(RuntimeError, match="refusal"):
        await _call("claude-sonnet-5-5", data)


# ID: c4c30337-b906-4b1f-9a33-6fca8d1f23d4
async def test_no_text_block_names_the_stop_reason() -> None:
    data = {
        "stop_reason": "max_tokens",
        "content": [{"type": "thinking", "thinking": "", "signature": "s"}],
    }
    with pytest.raises(RuntimeError, match="max_tokens"):
        await _call("claude-sonnet-5-5", data)
