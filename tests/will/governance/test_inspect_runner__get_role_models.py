# tests/will/governance/test_inspect_runner__get_role_models.py

"""get_role_models: the resource CORE tries first per role, why, and where."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from will.governance.inspect_runner import get_role_models


def _resource(name, model, locality, url, caps, cost=3):
    return SimpleNamespace(
        name=name,
        model_name=model,
        locality=locality,
        api_url=url,
        provided_capabilities=caps,
        performance_metadata={"cost_rating": cost},
    )


def _role(name, caps, active=True):
    return SimpleNamespace(role=name, required_capabilities=caps, is_active=active)


def _assignment(role, resource, priority=1, active=True):
    return SimpleNamespace(
        role=role, resource=resource, priority=priority, is_active=active
    )


async def _models(resources, roles, assignments, mode):
    state = MagicMock()
    state.get_llm_resources = AsyncMock(return_value=resources)
    state.get_cognitive_roles = AsyncMock(return_value=roles)
    state.get_role_resource_assignments = AsyncMock(return_value=assignments)
    state.get_system_config = AsyncMock(
        return_value=SimpleNamespace(operating_mode=mode)
    )
    with patch("body.services.mind_state_service.MindStateService", return_value=state):
        return await get_role_models(MagicMock())


RESOURCES = [
    _resource(
        "deepseek",
        "deepseek-chat",
        "remote",
        "https://user:pw@api.deepseek.com/v1?key=x",
        ["code"],
        cost=2,
    ),
    _resource("ollama", "phi4", "local", "http://192.168.20.9:11434/v1", ["code"], 1),
]
ROLES = [_role("Coder", ["code"]), _role("Analyst", ["code"]), _role("Old", [], False)]


# ID: 0b362c3b-3c5f-49b7-af66-3156e73bcdb5
async def test_assignment_wins_and_endpoint_drops_credentials() -> None:
    out = await _models(RESOURCES, ROLES, [_assignment("Coder", "deepseek")], "hybrid")
    assert out["operating_mode"] == "hybrid"
    rows = {r["role"]: r for r in out["roles"]}
    assert set(rows) == {"Coder", "Analyst"}
    coder = rows["Coder"]
    assert (coder["resource"], coder["model"], coder["selected_by"]) == (
        "deepseek",
        "deepseek-chat",
        "assignment",
    )
    assert coder["endpoint"] == "https://api.deepseek.com"
    assert coder["fallbacks"] == ["ollama"]
    analyst = rows["Analyst"]
    assert (analyst["resource"], analyst["selected_by"]) == ("ollama", "capability")
    assert analyst["endpoint"] == "http://192.168.20.9:11434"


# ID: a47e9245-7c18-4024-80eb-ae671c9c1840
async def test_local_only_bars_a_remote_assignment() -> None:
    out = await _models(
        RESOURCES, ROLES, [_assignment("Coder", "deepseek")], "local_only"
    )
    coder = next(r for r in out["roles"] if r["role"] == "Coder")
    assert (coder["resource"], coder["selected_by"]) == ("ollama", "capability")
    assert coder["assigned"] == "deepseek"
    assert coder["fallbacks"] == []


# ID: b7c1cb1a-24c9-4af8-b8da-a200f9342849
async def test_a_role_with_no_qualified_resource_shows_none() -> None:
    out = await _models(RESOURCES, [_role("Vision", ["vision"])], [], "hybrid")
    assert out["roles"] == [
        {
            "role": "Vision",
            "resource": None,
            "model": None,
            "locality": None,
            "endpoint": None,
            "selected_by": None,
            "assigned": None,
            "fallbacks": [],
        }
    ]
