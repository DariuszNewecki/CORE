from __future__ import annotations

from shared.infrastructure.database.models.system import Migration


# ID: 4198e72b-8977-4314-9e9b-5397d9ba6450
def test_Migration():
    migration = Migration(id="migration_20240101_abc123")

    assert migration.id == "migration_20240101_abc123"
    assert Migration.__tablename__ == "_migrations"
    assert Migration.__table_args__ == ({"schema": "core"},)

    id_col = Migration.__table__.c.id
    assert id_col.primary_key is True

    reconciled_col = Migration.__table__.c.reconciled
    assert reconciled_col.nullable is False


from shared.infrastructure.database.models.system import RuntimeService


# ID: 5b3587b4-d237-493b-9ca4-8a9290db8c1c
def test_RuntimeService():
    service = RuntimeService(name="my-service", implementation="impl.my-service")

    assert service.name == "my-service"
    assert service.implementation == "impl.my-service"
    assert RuntimeService.__tablename__ == "runtime_services"
    assert RuntimeService.__table_args__ == ({"schema": "core"},)
    assert "name" in RuntimeService.__table__.columns
    assert "implementation" in RuntimeService.__table__.columns


from shared.infrastructure.database.models.system import CliCommand


# ID: 7918fa7d-aa83-4e61-92f4-5fd1822cf1f5
def test_CliCommand() -> None:
    cmd = CliCommand(
        name="run",
        module="shared.cli",
        entrypoint="shared.cli.run:main",
        summary="Run a command",
        category="core",
        behavior="read",
        layer="body",
        aliases=["r"],
        dangerous=False,
        requires_approval=False,
        constitutional_constraints=["no_side_effects"],
        help_text="Runs the thing",
    )

    assert cmd.name == "run"
    assert cmd.module == "shared.cli"
    assert cmd.entrypoint == "shared.cli.run:main"
    assert cmd.summary == "Run a command"
    assert cmd.category == "core"
    assert cmd.behavior == "read"
    assert cmd.layer == "body"
    assert cmd.aliases == ["r"]
    assert cmd.dangerous is False
    assert cmd.requires_approval is False
    assert cmd.constitutional_constraints == ["no_side_effects"]
    assert cmd.help_text == "Runs the thing"
    assert CliCommand.__tablename__ == "cli_commands"
    assert CliCommand.__table_args__ == ({"schema": "core"},)


from shared.infrastructure.database.models.system import ContextPacket


# ID: 7e2b9296-1e5f-4dd4-a521-233c61c0e6df
def test_ContextPacket():
    packet = ContextPacket(
        task_id="task-123",
        task_type="code_review",
        privacy="internal",
        packet_hash="a" * 64,
        path="core/context/task-123.json",
        builder_version="1.0.0",
    )
    assert packet.task_id == "task-123"
    assert packet.task_type == "code_review"
    assert packet.privacy == "internal"
    assert packet.packet_hash == "a" * 64
    assert packet.path == "core/context/task-123.json"
    assert packet.builder_version == "1.0.0"
    assert ContextPacket.__tablename__ == "context_packets"
    assert ContextPacket.__table_args__ == ({"schema": "core"},)


import uuid
from unittest.mock import patch

from shared.infrastructure.database.models.system import Northstar


# ID: 74610f5b-7018-4cb0-96af-da960c8c54a0
def test_Northstar():
    with (
        patch(
            "shared.infrastructure.database.models.system.func.gen_random_uuid",
            return_value="gen_random_uuid()",
        ),
        patch(
            "shared.infrastructure.database.models.system.func.now",
            return_value="now()",
        ),
    ):
        instance = Northstar(
            id=uuid.uuid4(),
            mission="test mission",
            updated_at=None,
        )

        assert isinstance(instance, Northstar)
        assert instance.mission == "test mission"
        assert instance.id is not None
        assert Northstar.__tablename__ == "northstar"
        assert Northstar.__table_args__ == ({"schema": "core"},)
