"""#1609: a daemon that cannot reach its database ends instead of running on.

Proof run 15: `make daemon-start` skipped the CLI entry point, so the service
registry was never primed and every worker only logged "Session factory not set".
"""

from __future__ import annotations

import re
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
import typer

from cli.commands import daemon
from shared.infrastructure.bootstrap_registry import BootstrapRegistry
from shared.infrastructure.repositories.db import schema_gate
from shared.infrastructure.repositories.db.schema_gate import (
    SchemaGateState,
    SchemaGateVerdict,
)


ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def _no_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(daemon, "_DATABASE_WAIT_SEC", 0)
    monkeypatch.setattr(daemon, "_DATABASE_RETRY_SEC", 0)


async def test_an_unprimed_registry_ends_the_daemon(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(BootstrapRegistry, "_session_factory", None)
    with (
        patch("shared.infrastructure.git_service.GitService") as git_service,
        pytest.raises(typer.Exit) as excinfo,
    ):
        await daemon._run_daemon_locked()
    assert excinfo.value.exit_code == 1  # systemd restarts 1, never 78
    git_service.assert_not_called()


async def test_a_database_that_comes_up_late_is_waited_for(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(daemon, "_DATABASE_WAIT_SEC", 60)
    gate = AsyncMock(
        side_effect=[
            SchemaGateVerdict(SchemaGateState.DB_UNAVAILABLE, "database unavailable"),
            SchemaGateVerdict(SchemaGateState.CURRENT, "schema current"),
        ]
    )
    with patch.object(schema_gate, "run_startup_schema_gate", new=gate):
        await daemon._require_database()
    assert gate.await_count == 2


def test_make_and_systemd_use_the_same_entry_point() -> None:
    target = re.search(
        r"^daemon-start:.*?(?=^\S)", (ROOT / "Makefile").read_text(), re.M | re.S
    )
    assert target and "$(CORE_ADMIN) daemon start" in target.group()
    assert "_run_daemon" not in target.group()
    unit = (ROOT / "infra/systemd/core-daemon.service").read_text()
    assert re.search(r"^ExecStart=\S*core-admin daemon start$", unit, re.M)
