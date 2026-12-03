"""Tests for ``BlackboardService.sweep_terminal_history`` (#1486).

Fail-closed branches (no DB roundtrip) and the bind parameters. The SQL's
behaviour on a real database is tested in
tests/shared/infrastructure/migrations/test_blackboard_history_sweep_postgres.py.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from body.services.blackboard_service.blackboard_service import BlackboardService


@pytest.mark.parametrize(
    ("entry_types", "ttl_days", "batch_max"),
    [((), 30, 100), (("heartbeat",), 0, 100), (("heartbeat",), 30, 0)],
)
async def test_empty_or_non_positive_inputs_are_no_ops(
    entry_types: tuple[str, ...], ttl_days: int, batch_max: int
) -> None:
    svc = BlackboardService()
    with patch("body.services.service_registry.ServiceRegistry") as mock_registry:
        n = await svc.sweep_terminal_history(
            entry_types=entry_types,
            ttl_days=ttl_days,
            keep_prefixes=("thesis.measures::",),
            batch_max=batch_max,
        )
    assert n == 0
    mock_registry.session.assert_not_called()


async def test_valid_inputs_dispatch_sql_with_correct_params() -> None:
    svc = BlackboardService()
    mock_execute = AsyncMock(return_value=SimpleNamespace(rowcount=3))

    class _BeginCM:
        async def __aenter__(self):
            return None

        async def __aexit__(self, *a):
            return False

    class _SessionCM:
        async def __aenter__(self):
            return SimpleNamespace(execute=mock_execute, begin=lambda: _BeginCM())

        async def __aexit__(self, *a):
            return False

    with patch("body.services.service_registry.ServiceRegistry") as mock_registry:
        mock_registry.session.return_value = _SessionCM()
        n = await svc.sweep_terminal_history(
            entry_types=("heartbeat", "report"),
            ttl_days=30,
            keep_prefixes=("thesis.measures::",),
            batch_max=20000,
        )

    assert n == 3
    args, _ = mock_execute.call_args
    assert args[1] == {
        "types": ["heartbeat", "report"],
        "ttl_days": 30,
        "keep": ["thesis.measures::"],
        "batch_max": 20000,
    }
