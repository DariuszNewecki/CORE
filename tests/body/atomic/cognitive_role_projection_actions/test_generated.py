from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from sqlalchemy.exc import IntegrityError

from body.atomic.cognitive_role_projection_actions import action_project_cognitive_roles
from shared.governance_token import authorize_execution
from shared.infrastructure.intent.capability_taxonomy import CapabilityTaxonomyError
from shared.infrastructure.intent.cognitive_roles import CognitiveRolesTaxonomyError


# ID: 55ed2f6a-12de-4484-bc11-e9072809b248
def test_action_project_cognitive_roles():
    core_context = MagicMock()

    # ID: ee878002-decd-4bae-abbb-5a8a7ff0f4ba
    def run(coro):
        return asyncio.run(coro)

    # 1. YAML taxonomy unreadable -> early failure
    with patch(
        "body.atomic.cognitive_role_projection_actions.load_cognitive_role_capabilities",
        side_effect=CognitiveRolesTaxonomyError("bad yaml"),
    ):
        with authorize_execution("project.cognitive_roles"):
            res = run(action_project_cognitive_roles(core_context))
    assert res.action_id == "project.cognitive_roles"
    assert res.ok is False
    assert res.data["reason"] == "yaml_taxonomy_unreadable"
    assert "bad yaml" in res.data["error"]

    # 2. Capability taxonomy unreadable -> early failure
    with (
        patch(
            "body.atomic.cognitive_role_projection_actions.load_cognitive_role_capabilities",
            return_value={"r": frozenset({"cap_a"})},
        ),
        patch(
            "body.atomic.cognitive_role_projection_actions.load_capability_taxonomy",
            side_effect=CapabilityTaxonomyError("no caps"),
        ),
    ):
        with authorize_execution("project.cognitive_roles"):
            res = run(action_project_cognitive_roles(core_context))
    assert res.ok is False
    assert res.data["reason"] == "capability_taxonomy_unreadable"
    assert "no caps" in res.data["error"]

    # 3. Generic exception -> caught, ok=False with error_type
    with (
        patch(
            "body.atomic.cognitive_role_projection_actions.load_cognitive_role_capabilities",
            return_value={"r": frozenset({"cap_a"})},
        ),
        patch(
            "body.atomic.cognitive_role_projection_actions.load_capability_taxonomy",
            return_value=frozenset({"cap_a"}),
        ),
        patch(
            "body.atomic.cognitive_role_projection_actions.get_session",
            side_effect=RuntimeError("db down"),
        ),
    ):
        with authorize_execution("project.cognitive_roles"):
            res = run(action_project_cognitive_roles(core_context))
    assert res.ok is False
    assert res.data["error"] == "db down"
    assert res.data["error_type"] == "RuntimeError"

    # Build a fake session whose execute returns rows via .all()
    # ID: 36686f81-5c20-4b6f-8d23-69c734fef304
    def make_session_factory(rows_all):
        session = AsyncMock()
        result = MagicMock()
        result.all.return_value = rows_all
        session.execute = AsyncMock(return_value=result)

        nested_ctx = MagicMock()
        nested_ctx.__aenter__ = AsyncMock(return_value=session)
        nested_ctx.__aexit__ = AsyncMock(return_value=False)
        session.begin_nested = MagicMock(return_value=nested_ctx)
        session.add = MagicMock()
        session.flush = AsyncMock()
        session.commit = AsyncMock()

        cm = MagicMock()
        cm.__aenter__ = AsyncMock(return_value=session)
        cm.__aexit__ = AsyncMock(return_value=False)
        return cm, session

    # 4. Diff (write=False): drift, non-canonical, db-only, yaml-only
    yaml_caps = {
        "role_a": frozenset({"cap_a"}),
        "role_nc": frozenset({"cap_zzz"}),
        "role_only_yaml": frozenset({"cap_b"}),
    }
    rows = [
        ("role_a", ["cap_b"]),
        ("role_nc", ["cap_zzz"]),
        ("role_only_db", ["cap_a"]),
    ]
    cm, _ = make_session_factory(rows)
    with (
        patch(
            "body.atomic.cognitive_role_projection_actions.load_cognitive_role_capabilities",
            return_value=yaml_caps,
        ),
        patch(
            "body.atomic.cognitive_role_projection_actions.load_capability_taxonomy",
            return_value=frozenset({"cap_a", "cap_b"}),
        ),
        patch(
            "body.atomic.cognitive_role_projection_actions.get_session",
            return_value=cm,
        ),
    ):
        with authorize_execution("project.cognitive_roles"):
            res = run(action_project_cognitive_roles(core_context, write=False))
    assert res.ok is True
    assert res.data["dry_run"] is True
    assert res.data["in_sync"] is False
    assert res.data["drift"] == [
        {
            "role": "role_a",
            "yaml_capabilities": ["cap_a"],
            "db_capabilities": ["cap_b"],
        }
    ]
    assert res.data["non_canonical"] == [
        {"role": "role_nc", "capabilities": ["cap_zzz"]}
    ]
    assert res.data["db_only_roles"] == ["role_only_db"]
    assert res.data["yaml_only_roles"] == ["role_only_yaml"]
    assert "applied" not in res.data

    # 5. Apply (write=True): drift updated, yaml-only created, IntegrityError -> blocked
    cm2, session2 = make_session_factory(rows)
    flush_calls = {"n": 0}

    async def _flush():
        flush_calls["n"] += 1
        if flush_calls["n"] == 1:
            raise IntegrityError("stmt", {}, Exception("check constraint"))
        return None

    session2.flush = AsyncMock(side_effect=_flush)
    with (
        patch(
            "body.atomic.cognitive_role_projection_actions.load_cognitive_role_capabilities",
            return_value=yaml_caps,
        ),
        patch(
            "body.atomic.cognitive_role_projection_actions.load_capability_taxonomy",
            return_value=frozenset({"cap_a", "cap_b"}),
        ),
        patch(
            "body.atomic.cognitive_role_projection_actions.load_cognitive_role_descriptions",
            return_value={"role_only_yaml": "desc"},
        ),
        patch(
            "body.atomic.cognitive_role_projection_actions.get_session",
            return_value=cm2,
        ),
    ):
        with authorize_execution("project.cognitive_roles"):
            res = run(action_project_cognitive_roles(core_context, write=True))
    assert res.ok is True
    assert res.data["dry_run"] is False
    assert res.data["applied"] == ["role_a"]
    assert res.data["created"] == []
    assert res.data["blocked"] == ["role_nc", "role_only_yaml"]
    session2.commit.assert_awaited_once()
