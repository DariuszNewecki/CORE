# src/shared/protocols/llm.py

"""
Protocol defining the shape of an LLM Client.

Allows Mind/Will layers to use AI without importing Body implementations.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
# ID: eda72309-ce4a-43a7-b25b-edce15912fad
class LLMClientProtocol(Protocol):
    """The formal blueprint for an LLM requester."""

    # ID: 97b6e19c-74d8-43c1-b1b2-900eac36c563
    async def make_request_with_system_async(
        self,
        prompt: str,
        system_prompt: str,
        user_id: str = "core_system",
        max_tokens: int | None = None,
        response_format: dict[str, Any] | None = None,
        cognitive_role: str | None = None,
    ) -> str: ...
