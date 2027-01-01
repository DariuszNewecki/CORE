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


import contextlib
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from body.atomic.llm_setup_actions import action_setup_llm
from shared.governance_token import authorize_execution


def _make_session(config=None, existing_by_name=None):
    existing_by_name = existing_by_name or {}
    session = MagicMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.execute = AsyncMock()

    # ID: b0da6084-b652-4fe8-8fdb-73572ed38279
    async def execute(stmt):
        result = MagicMock()
        text = str(stmt)
        if "system_config" in text.lower() or "systemconfig" in text.lower():
            result.scalar_one_or_none = MagicMock(return_value=config)
        else:
            target_payload = {"name": None}
            for name, obj in existing_by_name.items():
                if name in text:
                    target_payload["name"] = name
                    break
            found = existing_by_name.get(target_payload["name"])
            result.scalar_one_or_none = MagicMock(return_value=found)
        return result

    session.execute.side_effect = execute
    return session


def _session_ctx(session):
    @contextlib.asynccontextmanager
    async def _cm():
        yield session

    return _cm()


# ID: 7e6131f8-afe6-40d8-930b-01d89445a4bc
async def test_action_setup_llm():
    base_kwargs = dict(
        api_url="http://x",
        embedding_model="embed-a",
        chat_model="chat-a",
    )

    # 1. Missing required fields -> early fail
    with authorize_execution("setup.llm"):
        res = await action_setup_llm(core_context=None)
    assert res.ok is False
    assert res.action_id == "setup.llm"
    assert "api_url, embedding_model and chat_model are required" in str(res.data)

    # 2. Invalid locality -> early fail
    with authorize_execution("setup.llm"):
        res = await action_setup_llm(
            core_context=None, locality="banana", **base_kwargs
        )
    assert res.ok is False
    assert "locality must be local or remote" in str(res.data)

    # invalid embedding_locality also fails
    with authorize_execution("setup.llm"):
        res = await action_setup_llm(
            core_context=None, embedding_locality="nope", **base_kwargs
        )
    assert res.ok is False
    assert "locality must be local or remote" in str(res.data)

    # 3. Taxonomy unreadable -> fail with reason
    with patch(
        "body.atomic.llm_setup_actions.load_capability_taxonomy",
        side_effect=Exception("boom"),
    ):
        # patch the real exception class
        from shared.infrastructure.intent.capability_taxonomy import (
            CapabilityTaxonomyError,
        )

        with patch(
            "body.atomic.llm_setup_actions.load_capability_taxonomy",
            side_effect=CapabilityTaxonomyError("taxonomy gone"),
        ):
            with authorize_execution("setup.llm"):
                res = await action_setup_llm(core_context=None, **base_kwargs)
    assert res.ok is False
    assert "taxonomy gone" in str(res.data)

    # 4. Validation violations -> fail
    # ID: c3435e58-932a-4136-bf98-76bb596aa438
    def fake_build_definitions(**kw):
        return [
            {
                "name": "embed",
                "locality": kw["locality"],
                "env_prefix": "EMBED_",
            },
            {
                "name": "chat",
                "locality": kw.get("embedding_locality") or kw["locality"],
                "env_prefix": "CHAT_",
            },
        ]

    with (
        patch(
            "body.atomic.llm_setup_actions.load_capability_taxonomy",
            return_value=frozenset({"cap1"}),
        ),
        patch(
            "body.atomic.llm_setup_actions.build_setup_definitions",
            side_effect=fake_build_definitions,
        ),
        patch(
            "body.atomic.llm_setup_actions.validate_llm_resource_definition",
            return_value=["bad cap"],
        ),
    ):
        with authorize_execution("setup.llm"):
            res = await action_setup_llm(core_context=None, **base_kwargs)
    assert res.ok is False
    assert "invalid definition" in str(res.data)
    assert any("embed: bad cap" in str(v) for v in res.data.get("violations", []))

    # 5. Happy path: write=False, no system config exists
    session = _make_session(config=None, existing_by_name={})
    with (
        patch(
            "body.atomic.llm_setup_actions.load_capability_taxonomy",
            return_value=frozenset({"cap1"}),
        ),
        patch(
            "body.atomic.llm_setup_actions.build_setup_definitions",
            side_effect=fake_build_definitions,
        ),
        patch(
            "body.atomic.llm_setup_actions.validate_llm_resource_definition",
            return_value=[],
        ),
        patch(
            "body.atomic.llm_setup_actions.get_session",
            return_value=_session_ctx(session),
        ),
    ):
        with authorize_execution("setup.llm"):
            res = await action_setup_llm(core_context=None, write=False, **base_kwargs)
    assert res.ok is True
    assert res.action_id == "setup.llm"
    assert res.data["dry_run"] is True
    assert res.data["resources"] == ["embed", "chat"]
    assert res.data["remote_env_prefixes"] == []
    assert "created (local_only" in res.data["system_config"]
    session.add.assert_not_called()
    session.commit.assert_not_awaited()

    # 6. write=True with no config -> creates SystemConfig + LlmResource
    session = _make_session(config=None, existing_by_name={})
    with (
        patch(
            "body.atomic.llm_setup_actions.load_capability_taxonomy",
            return_value=frozenset({"cap1"}),
        ),
        patch(
            "body.atomic.llm_setup_actions.build_setup_definitions",
            side_effect=fake_build_definitions,
        ),
        patch(
            "body.atomic.llm_setup_actions.validate_llm_resource_definition",
            return_value=[],
        ),
        patch(
            "body.atomic.llm_setup_actions.get_session",
            return_value=_session_ctx(session),
        ),
    ):
        with authorize_execution("setup.llm"):
            res = await action_setup_llm(core_context=None, write=True, **base_kwargs)
    assert res.ok is True
    assert res.data["dry_run"] is False
    assert "created (local_only" in res.data["system_config"]
    # 1 SystemConfig + 2 LlmResource adds
    assert session.add.call_count == 3
    session.commit.assert_awaited_once()

    # 7. Remote locality -> hybrid mode; existing local_only config gets upgraded
    existing_cfg = SimpleNamespace(
        operating_mode="local_only",
        llm_enabled=True,
    )

    # ID: 9b87aebf-86d8-4665-83f1-c29fb511573f
    def remote_defs(**kw):
        return [
            {
                "name": "embed",
                "locality": "remote",
                "env_prefix": "EMBED_",
            },
            {
                "name": "chat",
                "locality": kw.get("embedding_locality") or kw["locality"],
                "env_prefix": "CHAT_",
            },
        ]

    session = _make_session(config=existing_cfg, existing_by_name={})
    with (
        patch(
            "body.atomic.llm_setup_actions.load_capability_taxonomy",
            return_value=frozenset({"cap1"}),
        ),
        patch(
            "body.atomic.llm_setup_actions.build_setup_definitions",
            side_effect=remote_defs,
        ),
        patch(
            "body.atomic.llm_setup_actions.validate_llm_resource_definition",
            return_value=[],
        ),
        patch(
            "body.atomic.llm_setup_actions.get_session",
            return_value=_session_ctx(session),
        ),
    ):
        with authorize_execution("setup.llm"):
            res = await action_setup_llm(
                core_context=None, write=True, locality="remote", **base_kwargs
            )
    assert res.ok is True
    assert existing_cfg.operating_mode == "hybrid"
    assert res.data["remote_env_prefixes"] == ["EMBED_", "CHAT_"]
    assert res.data["system_config"] == "operating_mode local_only -> hybrid"
    assert session.commit.assert_awaited_once() is None

    # 8. Config kept path (already hybrid, llm enabled)
    kept_cfg = SimpleNamespace(operating_mode="hybrid", llm_enabled=True)
    session = _make_session(
        config=kept_cfg, existing_by_name={"embed": SimpleNamespace(name="embed")}
    )
    with (
        patch(
            "body.atomic.llm_setup_actions.load_capability_taxonomy",
            return_value=frozenset({"cap1"}),
        ),
        patch(
            "body.atomic.llm_setup_actions.build_setup_definitions",
            side_effect=remote_defs,
        ),
        patch(
            "body.atomic.llm_setup_actions.validate_llm_resource_definition",
            return_value=[],
        ),
        patch(
            "body.atomic.llm_setup_actions.get_session",
            return_value=_session_ctx(session),
        ),
    ):
        with authorize_execution("setup.llm"):
            res = await action_setup_llm(
                core_context=None, write=False, locality="remote", **base_kwargs
            )
    assert res.ok is True
    assert "kept (hybrid, llm enabled)" in res.data["system_config"]
    assert res.data["llm_enabled"] is True

    # 9. Exception during DB work -> caught and returned as fail
    class _ExplodingSession:
        def __init__(self):
            self.add = MagicMock()
            self.commit = AsyncMock()

        # ID: b72cc64e-94d1-46bf-bd39-e676e71a61ee
        def execute(self, *a, **k):
            raise RuntimeError("db down")

    exp_session = _ExplodingSession()
    with (
        patch(
            "body.atomic.llm_setup_actions.load_capability_taxonomy",
            return_value=frozenset({"cap1"}),
        ),
        patch(
            "body.atomic.llm_setup_actions.build_setup_definitions",
            side_effect=fake_build_definitions,
        ),
        patch(
            "body.atomic.llm_setup_actions.validate_llm_resource_definition",
            return_value=[],
        ),
        patch(
            "body.atomic.llm_setup_actions.get_session",
            return_value=_session_ctx(exp_session),
        ),
        patch("body.atomic.llm_setup_actions.logger") as mock_logger,
    ):
        with authorize_execution("setup.llm"):
            res = await action_setup_llm(core_context=None, write=True, **base_kwargs)
    assert res.ok is False
    assert "db down" in str(res.data)
    mock_logger.exception.assert_called_once()
