from __future__ import annotations

import pytest

from body.atomic.test_actions import action_test_execute
from shared.action_types import ActionResult
from shared.governance_token import authorize_execution


# ID: c9b43ef2-6eec-4e11-99c3-099faccde7f1
def test_action_test_execute():
    from unittest.mock import AsyncMock, patch

    sentinel = ActionResult(
        action_id="test.execute",
        ok=True,
        data={"passed": 3},
        duration_sec=0.5,
        impact=None,
        logs=["ok"],
        warnings=[],
        suggestions=[],
    )

    with patch(
        "body.atomic.test_actions.run_tests",
        new=AsyncMock(return_value=sentinel),
    ) as mock_run_tests:
        # Normal case: authorized call delegates to run_tests with no kwargs.
        with authorize_execution("test.execute"):
            result = __import__("asyncio").run(action_test_execute())

        assert result is sentinel
        assert result.ok is True
        assert result.action_id == "test.execute"
        assert result.data == {"passed": 3}
        mock_run_tests.assert_awaited_once_with()

    # Failure case: run_tests raising propagates out of the dispatch wrapper.
    boom = RuntimeError("pytest blew up")

    with patch(
        "body.atomic.test_actions.run_tests",
        new=AsyncMock(side_effect=boom),
    ) as mock_run_tests_fail:
        with authorize_execution("test.execute"):
            with pytest.raises(RuntimeError) as excinfo:
                __import__("asyncio").run(action_test_execute())

        assert excinfo.value is boom
        mock_run_tests_fail.assert_awaited_once_with()

    # Unauthorized call raises GovernanceBypassError before delegation.
    mock_unauth = AsyncMock(return_value=sentinel)
    with patch("body.atomic.test_actions.run_tests", new=mock_unauth):
        with pytest.raises(Exception):
            __import__("asyncio").run(action_test_execute())

        mock_unauth.assert_not_awaited()
