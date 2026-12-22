from __future__ import annotations

from unittest.mock import MagicMock, patch

from will.orchestration.process_orchestrator import ProcessOrchestrator


# ID: 63a201f4-f129-4f67-9d6d-18a7125e3417
def test_ProcessOrchestrator_reset():
    orchestrator = ProcessOrchestrator()
    orchestrator.session_state = {"key": "value"}
    orchestrator.execution_history = [MagicMock()]

    with patch("will.orchestration.process_orchestrator.logger") as mock_logger:
        orchestrator.reset()

    assert orchestrator.session_state == {}
    assert orchestrator.execution_history == []
    mock_logger.debug.assert_called_once_with("ProcessOrchestrator state reset")


from unittest.mock import AsyncMock

import pytest


@pytest.mark.asyncio
# ID: 2c1279dc-36ff-4595-97b5-ce89300bda2c
async def test_ProcessOrchestrator_run_adaptive():
    orchestrator = ProcessOrchestrator()

    initial_result = MagicMock()
    initial_result.ok = True
    initial_result.confidence = 0.9
    initial_result.next_suggested = None
    initial_result.data = {"key": "value"}
    initial_result.metadata = {"meta": 1}

    initial_component = MagicMock()
    initial_component.component_id = "initial"
    initial_component.execute = AsyncMock(return_value=initial_result)

    result = await orchestrator.run_adaptive(
        initial_component=initial_component,
        initial_inputs={"input": 1},
        max_steps=3,
        confidence_threshold=0.5,
    )

    assert result is initial_result
    initial_component.execute.assert_awaited_once()
    call_kwargs = initial_component.execute.await_args.kwargs
    assert call_kwargs["input"] == 1
    assert call_kwargs["session_state"] is orchestrator.session_state
    assert orchestrator.execution_history == [initial_result]
    assert orchestrator.session_state == {"meta": 1}


import pytest


# ID: a6f34bd0-ccc4-47ab-8309-7228edf4d6f8
def test_ProcessOrchestrator():
    import asyncio

    orchestrator = ProcessOrchestrator()
    assert orchestrator.session_state == {}
    assert orchestrator.execution_history == []
    assert orchestrator.repo_root is None

    result_obj = MagicMock()
    result_obj.ok = True
    result_obj.confidence = 0.9
    result_obj.data = {"files": ["a.py"]}
    result_obj.metadata = {"analyst": "stable"}
    result_obj.next_suggested = None

    component = MagicMock()
    component.component_id = "file_analyzer"
    component.execute = AsyncMock(return_value=result_obj)

    result = asyncio.run(
        orchestrator.run_adaptive(
            initial_component=component,
            initial_inputs={"file_path": "a.py"},
            max_steps=3,
            confidence_threshold=0.5,
        )
    )

    assert result is result_obj
    assert orchestrator.execution_history == [result_obj]
    assert orchestrator.session_state == {"analyst": "stable"}
    component.execute.assert_awaited_once()

    orchestrator.reset()
    assert orchestrator.session_state == {}
    assert orchestrator.execution_history == []
