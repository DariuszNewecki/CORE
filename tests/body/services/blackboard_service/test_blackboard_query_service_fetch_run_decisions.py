# tests/body/services/blackboard_service/test_blackboard_query_service_fetch_run_decisions.py

"""The decisions of one goal run, read back in their order (#905)."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

from body.services.blackboard_service.blackboard_query_service import (
    BlackboardQueryService,
)
from body.services.service_registry import ServiceRegistry


async def test_the_tenth_decision_comes_after_the_second() -> None:
    session = AsyncMock()
    session.execute.return_value = MagicMock(
        fetchall=lambda: [({"index": 10},), (json.dumps({"index": 2}),)]
    )
    opened = MagicMock()
    opened.__aenter__ = AsyncMock(return_value=session)
    opened.__aexit__ = AsyncMock(return_value=False)
    with patch.object(ServiceRegistry, "session", return_value=opened):
        decisions = await BlackboardQueryService().fetch_run_decisions("run-1")

    assert [d["index"] for d in decisions] == [2, 10]
    (_, params), _ = session.execute.call_args
    assert params == {"subject_prefix": "goal_run.run-1.decision.%"}
