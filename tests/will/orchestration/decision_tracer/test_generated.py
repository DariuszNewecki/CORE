from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from will.orchestration.decision_tracer import DecisionTracer


# ID: 6d8dd7cc-30f2-477f-8852-d78c61c81603
async def test_DecisionTracer_save_trace():
    from pathlib import Path

    with (
        patch(
            "will.orchestration.decision_tracer.configured_repo_root",
            return_value=Path("/tmp/repo"),
        ),
        patch("will.orchestration.decision_tracer.PathResolver") as mock_path_resolver,
        patch("will.orchestration.decision_tracer.FileService") as mock_file_service,
    ):
        mock_resolver_instance = MagicMock()
        mock_resolver_instance.reports_dir = Path("/tmp/repo/reports")
        mock_path_resolver.return_value = mock_resolver_instance

        mock_fs_instance = MagicMock()
        mock_fs_instance.ensure_dir = MagicMock()
        mock_file_service.return_value = mock_fs_instance

        tracer = DecisionTracer(
            file_service=mock_fs_instance,
            agent_name="TestAgent",
            goal="TestGoal",
        )

        expected_path = Path("/tmp/trace.json")
        tracer._save_to_file = MagicMock(return_value=expected_path)
        tracer._save_to_database = AsyncMock()

        result = await tracer.save_trace()

        assert result == expected_path
        tracer._save_to_file.assert_called_once()
        tracer._save_to_database.assert_awaited_once_with(expected_path)


# ID: 95844d24-07d0-4b91-900d-0917ddf0a814
def test_DecisionTracer_record():
    from will.orchestration.decision_tracer import DecisionTracer

    fake_root = MagicMock()
    fake_root.resolve.return_value = fake_root
    fake_root.__truediv__ = lambda self, other: fake_root
    fake_root.relative_to.return_value = fake_root

    path_resolver = MagicMock()
    path_resolver.repo_root = fake_root
    reports_dir = MagicMock()
    reports_dir.__truediv__ = lambda self, other: fake_root
    path_resolver.reports_dir = reports_dir

    file_service = MagicMock()

    with (
        patch(
            "will.orchestration.decision_tracer.PathResolver"
        ) as mock_path_resolver_cls,
        patch("will.orchestration.decision_tracer.FileService"),
        patch(
            "will.orchestration.decision_tracer.configured_repo_root",
            return_value=fake_root,
        ),
        patch("will.orchestration.decision_tracer.Path") as mock_path,
    ):
        resolved_path = MagicMock()
        mock_path.return_value.resolve.return_value = resolved_path
        mock_path_resolver_cls.return_value.reports_dir = reports_dir

        tracer = DecisionTracer(
            path_resolver=path_resolver,
            session_id="sess-1",
            file_service=file_service,
            agent_name="agent-x",
            goal="do the thing",
        )
        tracer.ensure_dir_mock = file_service.ensure_dir

        tracer.record(
            agent="agent-x",
            decision_type="select_action",
            rationale="it is the best option",
            chosen_action="do_it",
            alternatives=["do_other"],
            context={"k": "v"},
            confidence=0.9,
        )

    assert len(tracer.decisions) == 1
    decision = tracer.decisions[0]
    assert decision.agent == "agent-x"
    assert decision.decision_type == "select_action"
    assert decision.rationale == "it is the best option"
    assert decision.chosen_action == "do_it"
    assert decision.alternatives_considered == ["do_other"]
    assert decision.context == {"k": "v"}
    assert decision.confidence == 0.9


from will.orchestration.decision_tracer import Decision


# ID: 11645f55-66ec-473a-a3e1-759d0d2a1ea7
def test_Decision():
    decision = Decision(
        timestamp="2024-01-01T00:00:00Z",
        agent="test_agent",
        decision_type="action_selection",
        context={"key": "value"},
        rationale="because it works",
        chosen_action="do_the_thing",
        alternatives_considered=["do_nothing", "do_other_thing"],
        confidence=0.87,
    )

    assert decision.timestamp == "2024-01-01T00:00:00Z"
    assert decision.agent == "test_agent"
    assert decision.decision_type == "action_selection"
    assert decision.context == {"key": "value"}
    assert decision.rationale == "because it works"
    assert decision.chosen_action == "do_the_thing"
    assert decision.alternatives_considered == ["do_nothing", "do_other_thing"]
    assert decision.confidence == 0.87




# ID: 18c80255-7de7-469c-9d6d-e2ddcb140e01
def test_DecisionTracer():
    from will.orchestration.decision_tracer import DecisionTracer

    mock_file_service = MagicMock()
    mock_paths = MagicMock()
    mock_paths.repo_root = MagicMock()

    with (
        patch("will.orchestration.decision_tracer.PathResolver") as mock_resolver_cls,
        patch(
            "will.orchestration.decision_tracer.FileService"
        ) as mock_file_service_cls,
        patch(
            "will.orchestration.decision_tracer.configured_repo_root"
        ) as mock_configured_root,
        patch("will.orchestration.decision_tracer.Path") as mock_path_cls,
    ):
        mock_resolver_instance = MagicMock()
        mock_resolver_instance.reports_dir = MagicMock()
        mock_resolver_cls.return_value = mock_resolver_instance

        mock_relative = MagicMock()
        mock_resolver_instance.reports_dir.__truediv__ = MagicMock(
            return_value=mock_relative
        )
        mock_relative.relative_to = MagicMock(return_value=MagicMock())
        mock_relative.__str__ = MagicMock(return_value="trace_rel_path")

        mock_path_cls.return_value.resolve.return_value = MagicMock()

        mock_configured_root.return_value = MagicMock()
        mock_file_service_cls.return_value = mock_file_service

        tracer = DecisionTracer(
            path_resolver=mock_paths,
            session_id="test_session",
            file_service=mock_file_service,
            agent_name="TestAgent",
            goal="Test goal",
        )

        assert tracer.session_id == "test_session"
        assert tracer.agent_name == "TestAgent"
        assert tracer.goal == "Test goal"

        tracer.record(
            agent="TestAgent",
            decision_type="selection",
            rationale="Because it was the best option",
            chosen_action="do_action",
            alternatives=["other_action"],
            context={"key": "value"},
            confidence=0.9,
        )

        assert len(tracer.decisions) == 1
        assert tracer.decisions[0].agent == "TestAgent"
        assert tracer.decisions[0].decision_type == "selection"
        assert tracer.decisions[0].chosen_action == "do_action"
        assert tracer.decisions[0].confidence == 0.9

        stats = tracer._calculate_pattern_stats()
        assert stats == {"selection": 1}

        has_violations, count = tracer._check_violations()
        assert has_violations is False
        assert count == 0
