from __future__ import annotations


# ID: 2def5b8e-af04-49be-b2a9-6361fed624e2
def test_LlmResource():
    from shared.infrastructure.database.models.operations import LlmResource

    resource = LlmResource(
        name="local-llama",
        env_prefix="LLAMA_",
        provided_capabilities=["chat", "embedding"],
        performance_metadata={"latency_ms": 120},
        is_available=True,
        model_name="llama-3",
        api_url="http://localhost:8000",
        locality="local",
        max_concurrent=4,
        rate_limit_seconds=0,
        retry_attempts=2,
        retry_backoff_seconds=5,
        health_status="unknown",
    )

    assert resource.name == "local-llama"
    assert resource.env_prefix == "LLAMA_"
    assert resource.provided_capabilities == ["chat", "embedding"]
    assert resource.performance_metadata == {"latency_ms": 120}
    assert resource.is_available is True
    assert resource.model_name == "llama-3"
    assert resource.api_url == "http://localhost:8000"
    assert resource.locality == "local"
    assert resource.max_concurrent == 4
    assert resource.rate_limit_seconds == 0
    assert resource.retry_attempts == 2
    assert resource.retry_backoff_seconds == 5
    assert resource.health_status == "unknown"
    assert LlmResource.__tablename__ == "llm_resources"
    assert LlmResource.__table_args__ == ({"schema": "core"},)


from shared.infrastructure.database.models.operations import CognitiveRole


# ID: 66844a1d-867d-4541-88d0-6ff001d49cfa
def test_CognitiveRole():
    role = CognitiveRole(
        role="analyst",
        description="Analyzes cognitive state",
        required_capabilities=["reasoning", "planning"],
        specialization={"domain": "operations"},
        is_active=True,
    )

    assert role.role == "analyst"
    assert role.description == "Analyzes cognitive state"
    assert role.required_capabilities == ["reasoning", "planning"]
    assert role.specialization == {"domain": "operations"}
    assert role.is_active is True

    assert CognitiveRole.__tablename__ == "cognitive_roles"
    assert CognitiveRole.__table_args__ == ({"schema": "core"},)


from unittest.mock import MagicMock, patch

from shared.infrastructure.database.models.operations import Task


# ID: d94cea42-f43e-4b63-84e8-5f3d7e9b459c
def test_Task():
    with patch("uuid.uuid4", return_value=MagicMock()):
        task = Task(intent="do the thing")

    assert task.intent == "do the thing"
    assert Task.__tablename__ == "tasks"
    assert Task.__table_args__ == ({"schema": "core"},)

    task_id_mock = MagicMock()
    task.id = task_id_mock
    assert task.id is task_id_mock

    task.assigned_role = "planner"
    task.status = "pending"
    task.context = {"key": "value"}
    task.plan = [{"step": 1}]

    assert task.assigned_role == "planner"
    assert task.status == "pending"
    assert task.context == {"key": "value"}
    assert task.plan == [{"step": 1}]


import uuid

from shared.infrastructure.database.models.operations import Action


# ID: bb9182f0-944a-47b3-acb2-59097e56be32
def test_Action():
    action = Action(
        id=uuid.uuid4(),
        task_id=uuid.uuid4(),
        action_type="create",
        target="resource",
        payload={"key": "value"},
        result={"status": "ok"},
        success=True,
        cognitive_role="executor",
        reasoning="because",
        duration_ms=123,
    )

    assert isinstance(action, Action)
    assert action.action_type == "create"
    assert action.success is True
    assert action.payload == {"key": "value"}
    assert action.result == {"status": "ok"}
    assert action.cognitive_role == "executor"
    assert action.duration_ms == 123
    assert Action.__tablename__ == "actions"
