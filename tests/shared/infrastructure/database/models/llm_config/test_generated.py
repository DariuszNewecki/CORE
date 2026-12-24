from __future__ import annotations

from shared.infrastructure.database.models.llm_config import RoleResourceAssignment


# ID: 618bc34b-1511-4d1b-b823-8c8cd226ddac
def test_RoleResourceAssignment():
    assignment = RoleResourceAssignment(
        role="analyst",
        resource="gpt-4o",
        priority=1,
        is_active=True,
    )

    assert assignment.role == "analyst"
    assert assignment.resource == "gpt-4o"
    assert assignment.priority == 1
    assert assignment.is_active is True
    assert RoleResourceAssignment.__tablename__ == "role_resource_assignments"
    assert RoleResourceAssignment.__table_args__ == ({"schema": "core"},)


from shared.infrastructure.database.models.llm_config import SystemConfig


# ID: 96c547ec-01ad-473d-9505-aa602bd76c4f
def test_SystemConfig() -> None:
    config = SystemConfig(
        operating_mode="cloud_only",
        llm_enabled=False,
        request_timeout_seconds=600,
        log_retention_months=12,
        embed_model_revision="rev-123",
    )

    assert config.operating_mode == "cloud_only"
    assert config.llm_enabled is False
    assert config.request_timeout_seconds == 600
    assert config.log_retention_months == 12
    assert config.embed_model_revision == "rev-123"
    assert SystemConfig.__tablename__ == "system_config"


from datetime import UTC, datetime


# ID: 99e60e8b-5b98-43f7-a7df-a05846a6842a
def test_SecretStore():
    from shared.infrastructure.database.models.llm_config import SecretStore

    now = datetime.now(UTC)

    obj = SecretStore(
        key="prod.api_key",
        resource_name="openai-gpt",
        value="sk-secret-value",
        last_rotated_at=now,
        created_at=now,
    )

    assert obj.key == "prod.api_key"
    assert obj.resource_name == "openai-gpt"
    assert obj.value == "sk-secret-value"
    assert obj.last_rotated_at == now
    assert obj.created_at == now

    assert SecretStore.__tablename__ == "secret_store"
    assert SecretStore.__table_args__ == ({"schema": "core"},)

    # Optional fields can be omitted
    minimal = SecretStore(key="staging.api_key", value="sk-minimal")
    assert minimal.key == "staging.api_key"
    assert minimal.value == "sk-minimal"
    assert minimal.resource_name is None
    assert minimal.last_rotated_at is None
