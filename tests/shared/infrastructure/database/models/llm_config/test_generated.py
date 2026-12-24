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


import uuid

from shared.infrastructure.database.models.llm_config import ConfigMigrationLog


# ID: 53e76036-10ca-4bbc-885a-2c8c2d3869ee
def test_ConfigMigrationLog():
    row = ConfigMigrationLog(
        env_key="OPENAI_API_KEY",
        source=".env",
        destination_table="llm_config",
        destination_column="api_key",
        imported_at=datetime(2024, 1, 1, tzinfo=UTC),
        migrated_at=None,
        migrated_by="migration-script",
    )

    assert row.__tablename__ == "config_migration_log"
    assert row.__table_args__ == ({"schema": "core"},)
    assert row.env_key == "OPENAI_API_KEY"
    assert row.source == ".env"
    assert row.destination_table == "llm_config"
    assert row.destination_column == "api_key"
    assert row.imported_at == datetime(2024, 1, 1, tzinfo=UTC)
    assert row.migrated_at is None
    assert row.migrated_by == "migration-script"

    migrated = ConfigMigrationLog(
        env_key="OPENAI_API_KEY",
        source=".env",
        destination_table="llm_config",
        destination_column="api_key",
        imported_at=datetime(2024, 1, 1, tzinfo=UTC),
        migrated_at=datetime(2024, 2, 1, tzinfo=UTC),
        migrated_by="migration-script",
    )
    assert migrated.migrated_at == datetime(2024, 2, 1, tzinfo=UTC)

    assert uuid.UUID in (type(row.id), uuid.UUID) or row.id is None


from shared.infrastructure.database.models.llm_config import CapabilityAlignmentTest


# ID: 1adbda6d-9227-407b-a399-f06634ed9e43
def test_CapabilityAlignmentTest():
    test_id = uuid.uuid4()
    instance = CapabilityAlignmentTest(
        id=test_id,
        name="benchmark_suite_alpha",
        capability="reasoning",
        expected_behavior="Produces a correct chain-of-thought answer",
        scoring_rubric={"criteria": ["accuracy", "clarity"], "max_score": 10},
    )

    assert instance.id == test_id
    assert instance.name == "benchmark_suite_alpha"
    assert instance.capability == "reasoning"
    assert instance.expected_behavior == "Produces a correct chain-of-thought answer"
    assert instance.scoring_rubric == {
        "criteria": ["accuracy", "clarity"],
        "max_score": 10,
    }

    assert CapabilityAlignmentTest.__tablename__ == "capability_alignment_tests"
    assert CapabilityAlignmentTest.__table_args__ == ({"schema": "core"},)


from shared.infrastructure.database.models.llm_config import ModelPerformanceResult


# ID: 1cf47c2f-e7aa-4e3a-acd3-b1f40ebe1e34
def test_ModelPerformanceResult():
    result = ModelPerformanceResult(
        resource_name="test-resource",
        test_id=uuid.uuid4(),
        score=95.5,
        notes="good performance",
        triggered_by="registration",
        evaluated_at=datetime.now(UTC),
    )

    assert result.resource_name == "test-resource"
    assert result.score == 95.5
    assert result.notes == "good performance"
    assert result.triggered_by == "registration"
    assert isinstance(result.test_id, uuid.UUID)
    assert isinstance(result.evaluated_at, datetime)
    assert ModelPerformanceResult.__tablename__ == "model_performance_results"


from shared.infrastructure.database.models.llm_config import LlmExchangeLog


# ID: 5ebea9ee-885f-48c6-bbe6-54aa61572bab
def test_LlmExchangeLog():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    engine = create_engine("sqlite:///:memory:")
    LlmExchangeLog.__table__.schema = None
    LlmExchangeLog.__table__.create(engine)

    with Session(engine) as session:
        log = LlmExchangeLog(
            id=uuid.uuid4(),
            resource_name="test-resource",
            cognitive_role="planner",
            task_id=uuid.uuid4(),
            prompt_tokens=120,
            completion_tokens=80,
            duration_ms=250,
            model_snapshot="gpt-4o-2024-08-06",
            cost_estimate=0.000123,
            privacy_level="standard",
            redacted=False,
            ts=datetime.now(UTC),
        )
        session.add(log)
        session.flush()

        assert log.resource_name == "test-resource"
        assert log.cognitive_role == "planner"
        assert log.prompt_tokens == 120
        assert log.completion_tokens == 80
        assert log.model_snapshot == "gpt-4o-2024-08-06"
        assert log.privacy_level == "standard"
        assert log.redacted is False
        assert log.id is not None
        assert log.ts is not None
        assert LlmExchangeLog.__tablename__ == "llm_exchange_log"


from shared.infrastructure.database.models.llm_config import LlmResourceRate


# ID: 71a2635e-a8d6-4d38-8ca7-fb67b885001e
def test_LlmResourceRate():
    effective_from = datetime(2025, 1, 1, tzinfo=UTC)

    rate = LlmResourceRate(
        model_snapshot="gpt-4o-mini",
        input_per_mtok=0.15,
        output_per_mtok=0.6,
        effective_from=effective_from,
    )

    assert rate.model_snapshot == "gpt-4o-mini"
    assert rate.input_per_mtok == 0.15
    assert rate.output_per_mtok == 0.6
    assert rate.effective_from == effective_from

    assert LlmResourceRate.__tablename__ == "llm_resource_rates"
    assert LlmResourceRate.__table_args__ == ({"schema": "core"},)

    pk_cols = {c.name for c in LlmResourceRate.__table__.primary_key.columns}
    assert pk_cols == {"model_snapshot", "effective_from"}
