# tests/shared/infrastructure/llm/test_answer_keeper.py
"""Every provider says why the model stopped, and the answer is kept (#1732)."""

from __future__ import annotations

import asyncio
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from shared.infrastructure.llm.answer_keeper import (
    KeptAnswer,
    keep_answers,
    record_answer,
)
from shared.infrastructure.llm.client import LLMClient
from shared.infrastructure.llm.providers.anthropic import AnthropicProvider
from shared.infrastructure.llm.providers.ollama import OllamaProvider
from shared.infrastructure.llm.providers.openai import OpenAIProvider


@pytest.mark.parametrize(
    ("provider", "data", "reason"),
    [
        (
            OpenAIProvider,
            {"choices": [{"finish_reason": "length", "message": {"content": "a"}}]},
            "length",
        ),
        (
            AnthropicProvider,
            {"stop_reason": "end_turn", "content": [{"type": "text", "text": "a"}]},
            "end_turn",
        ),
        (OllamaProvider, {"done_reason": "stop", "message": {"content": "a"}}, "stop"),
        (OllamaProvider, {"message": {"content": "a"}}, None),
    ],
)
async def test_the_stop_reason_reaches_the_kept_answer(
    provider: type, data: dict[str, Any], reason: str | None
) -> None:
    http = MagicMock(post=AsyncMock(return_value=MagicMock(json=lambda: data)))
    http.__aenter__ = AsyncMock(return_value=http)
    http.__aexit__ = AsyncMock(return_value=None)
    client = LLMClient(
        provider(api_url="http://x", model_name="m", api_key="k", timeout=5),
        MagicMock(get_rate_limit=AsyncMock(return_value=0)),
    )
    client._semaphore = asyncio.Semaphore(1)
    with (
        patch("httpx.AsyncClient", return_value=http),
        patch.object(LLMClient, "_log_exchange", new=AsyncMock()),
        keep_answers() as answers,
    ):
        await client.make_request_with_system_async("q", "s", max_tokens=9)
    assert answers == [KeptAnswer("a", reason, "m")]


def test_outside_a_block_nothing_is_kept() -> None:
    with keep_answers() as answers:
        pass
    record_answer("late", "stop")
    assert answers == []


def test_a_cut_off_answer_is_named_as_such() -> None:
    assert "token limit" in KeptAnswer("a", "max_tokens").why_stopped()
    assert KeptAnswer("a", "stop").why_stopped() == "stop"
    assert KeptAnswer("a").why_stopped() == "not reported"
