from __future__ import annotations

from body.atomic.llm_setup_actions import (
    CHAT_PREFIX,
    CHAT_RESOURCE,
    EMBEDDING_PREFIX,
    EMBEDDING_RESOURCE,
    build_setup_definitions,
)


# ID: 9088f2d8-8ed1-47ee-9976-7ed56fc025a1
def test_build_setup_definitions():
    assert (EMBEDDING_RESOURCE, CHAT_RESOURCE) == ("setup_embedding", "setup_chat")
    assert (EMBEDDING_PREFIX, CHAT_PREFIX) == ("setup_embedding", "setup_chat")

    canonical = frozenset({"embedding", "chat", "vision", "function_calling"})

    # Normal case: no separate embedding server, falls back to chat api_url/locality
    defs = build_setup_definitions(
        api_url="http://chat:8000",
        embedding_model="nomic-embed-text",
        chat_model="qwen2.5",
        locality="remote",
        canonical=canonical,
    )
    assert isinstance(defs, list) and len(defs) == 2

    embedding, chat = defs[0], defs[1]

    assert embedding == {
        "name": "setup_embedding",
        "env_prefix": "setup_embedding",
        "provided_capabilities": ["embedding"],
        "model_name": "nomic-embed-text",
        "api_url": "http://chat:8000",
        "locality": "remote",
        "is_available": True,
    }

    assert chat == {
        "name": "setup_chat",
        "env_prefix": "setup_chat",
        "provided_capabilities": ["chat", "function_calling", "vision"],
        "model_name": "qwen2.5",
        "api_url": "http://chat:8000",
        "locality": "remote",
        "is_available": True,
    }
    # chat capabilities must exclude embedding and be sorted
    assert "embedding" not in chat["provided_capabilities"]
    assert chat["provided_capabilities"] == sorted(chat["provided_capabilities"])

    # Separate embedding server overrides api_url and locality
    defs2 = build_setup_definitions(
        api_url="http://chat:8000",
        embedding_model="nomic-embed-text",
        chat_model="qwen2.5",
        locality="remote",
        canonical=canonical,
        embedding_api_url="http://embed:1234",
        embedding_locality="local",
    )
    embedding2, chat2 = defs2[0], defs2[1]
    assert embedding2["api_url"] == "http://embed:1234"
    assert embedding2["locality"] == "local"
    # chat always keeps the chat endpoint
    assert chat2["api_url"] == "http://chat:8000"
    assert chat2["locality"] == "remote"

    # Empty canonical: only embedding, chat capabilities empty list
    defs3 = build_setup_definitions(
        api_url="http://chat:8000",
        embedding_model="m",
        chat_model="c",
        locality="local",
        canonical=frozenset(),
    )
    embedding3, chat3 = defs3[0], defs3[1]
    assert embedding3["provided_capabilities"] == ["embedding"]
    assert chat3["provided_capabilities"] == []
