"""What OpenAIProvider sends: thinking is off for the models that think by default."""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from shared.infrastructure.llm.providers.openai import OpenAIProvider


async def _payload(monkeypatch: pytest.MonkeyPatch, model: str) -> dict[str, Any]:
    sent: list[dict[str, Any]] = []

    async def post(_self: Any, url: str, **kwargs: Any) -> httpx.Response:
        sent.append(kwargs["json"])
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "ok"}}]},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    provider = OpenAIProvider("https://ai.test/v1", model, "key")
    assert await provider.chat_completion("hi", "tester") == "ok"
    return sent[0]


@pytest.mark.asyncio
async def test_thinking_is_off_for_deepseek_flash(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = await _payload(monkeypatch, "deepseek-flash")
    assert payload["thinking"] == {"type": "disabled"}


@pytest.mark.asyncio
@pytest.mark.parametrize("model", ["deepseek-chat", "deepseek-v4-pro", "gpt-x"])
async def test_other_models_get_no_thinking_field(
    monkeypatch: pytest.MonkeyPatch, model: str
) -> None:
    assert "thinking" not in await _payload(monkeypatch, model)
