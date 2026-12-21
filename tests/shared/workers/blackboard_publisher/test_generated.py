from __future__ import annotations

import uuid
from unittest.mock import AsyncMock

from shared.workers.blackboard_publisher import BlackboardPublisher


# ID: 67327822-f8c2-45fd-987c-f159cc3ee611
async def test_BlackboardPublisher_post_observation():
    publisher = BlackboardPublisher(
        worker_uuid=uuid.uuid4(),
        worker_name="test-worker",
        phase="test-phase",
        declaration={},
    )
    expected_id = uuid.uuid4()
    publisher._post_entry = AsyncMock(return_value=expected_id)

    result = await publisher.post_observation(
        "subject-1",
        {"key": "value"},
        status="resolved",
    )

    assert result == expected_id
    publisher._post_entry.assert_awaited_once_with(
        entry_type="finding",
        subject="subject-1",
        payload={"key": "value"},
        status="resolved",
        resolution_mechanism="human",
    )


# ID: 60ab86f8-72e1-47f5-a460-dc1d431b1bb9
def test_BlackboardPublisher_post_heartbeat():
    from shared.workers.blackboard_publisher import BlackboardPublisher

    worker_uuid = uuid.uuid4()
    publisher = BlackboardPublisher(
        worker_uuid=worker_uuid,
        worker_name="test-worker",
        phase="build",
        declaration={"name": "test-worker"},
    )

    expected_id = uuid.uuid4()
    publisher._post_entry = AsyncMock(return_value=expected_id)

    import asyncio

    result = asyncio.run(publisher.post_heartbeat())

    assert result == expected_id
    publisher._post_entry.assert_awaited_once()
    kwargs = publisher._post_entry.await_args.kwargs
    assert kwargs["entry_type"] == "heartbeat"
    assert kwargs["subject"] == "worker.heartbeat"
    assert kwargs["status"] == "resolved"
    assert kwargs["payload"]["worker"] == "test-worker"
    assert "ts" in kwargs["payload"]


import pytest


@pytest.mark.asyncio
# ID: e69a375f-6281-4687-8618-8b330f7caa55
async def test_BlackboardPublisher_post_report():
    publisher = BlackboardPublisher(
        worker_uuid=uuid.uuid4(),
        worker_name="test-worker",
        phase="phase-1",
        declaration={},
    )

    expected_id = uuid.uuid4()
    publisher._post_entry = AsyncMock(return_value=expected_id)

    subject = "test-subject"
    payload = {"key": "value"}

    result = await publisher.post_report(subject=subject, payload=payload)

    assert result == expected_id
    publisher._post_entry.assert_awaited_once_with(
        entry_type="report",
        subject=subject,
        payload=payload,
        status="resolved",
    )


import pytest


# ID: 825d8192-eb59-4d5f-8976-82b11348055c
async def test_BlackboardPublisher_post_artifact_finding():
    publisher = BlackboardPublisher(
        worker_uuid=uuid.uuid4(),
        worker_name="test-worker",
        phase="phase1",
        declaration={
            "mandate": {
                "scope": {
                    "artifact_type": ["code"],
                    "rule_namespace": "com.example.rules",
                }
            }
        },
    )

    expected_id = uuid.uuid4()
    publisher.post_finding = AsyncMock(return_value=expected_id)

    payload = {"key": "value"}
    result = await publisher.post_artifact_finding(
        artifact_type="code",
        sub_namespace="com.example.rules.extra",
        identity_key_value="abc123",
        payload=payload,
    )

    assert result == expected_id
    publisher.post_finding.assert_awaited_once_with(
        subject="code::com.example.rules.extra::abc123",
        payload=payload,
        resolution_mechanism="reaudit",
    )


# ID: dd1a40c8-73fb-4039-8564-a24561adee7f
async def test_BlackboardPublisher_post_finding():
    publisher = BlackboardPublisher(
        worker_uuid=uuid.uuid4(),
        worker_name="test-worker",
        phase="analysis",
        declaration={},
    )

    mock_post_entry = AsyncMock(return_value=uuid.uuid4())
    publisher._post_entry = mock_post_entry

    result = await publisher.post_finding(
        subject="test-subject",
        payload={"key": "value"},
        resolution_mechanism="human",
    )

    assert isinstance(result, uuid.UUID)
    mock_post_entry.assert_awaited_once_with(
        entry_type="finding",
        subject="test-subject",
        payload={"key": "value"},
        status="open",
        resolution_mechanism="human",
    )


from unittest.mock import MagicMock, patch

import pytest


# ID: 9315b1f9-904b-45fc-88da-04fc5c23ab44
async def test_BlackboardPublisher():
    worker_uuid = uuid.uuid4()
    publisher = BlackboardPublisher(
        worker_uuid=worker_uuid,
        worker_name="test-worker",
        phase="phase1",
        declaration={
            "mandate": {"scope": {"artifact_type": [], "rule_namespace": None}}
        },
    )

    # --- Mock session/transaction context for _post_entry ---
    mock_session = AsyncMock()

    class _FakeCtx:
        async def __aenter__(self):
            return mock_session

        async def __aexit__(self, exc_type, exc, tb):
            return False

    def _fake_get_session():
        return _FakeCtx()

    class _FakeBeginCtx:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

    mock_session.begin = MagicMock(return_value=_FakeBeginCtx())

    # No rows returned -> entry_id stays as generated uuid
    fake_result = MagicMock()
    fake_result.first = MagicMock(return_value=None)
    mock_session.execute = AsyncMock(return_value=fake_result)

    with (
        patch("shared.workers.blackboard_publisher.get_session", _fake_get_session),
        patch("shared.workers.blackboard_publisher._sanitize_payload", lambda p: p),
        patch("sqlalchemy.text", lambda s: s),
    ):
        # --- post_finding (happy path, dedup branch) ---
        finding_id = await publisher.post_finding(
            subject="artifact::ns::id1",
            payload={"k": "v"},
            resolution_mechanism="reaudit",
        )
        assert isinstance(finding_id, uuid.UUID)

        # --- post_report (plain insert branch) ---
        report_id = await publisher.post_report(
            subject="worker.report",
            payload={"done": True},
        )
        assert isinstance(report_id, uuid.UUID)

        # --- post_heartbeat (updates worker_registry) ---
        hb_id = await publisher.post_heartbeat()
        assert isinstance(hb_id, uuid.UUID)

        # --- post_artifact_finding delegates to post_finding ---
        art_id = await publisher.post_artifact_finding(
            artifact_type="toxicity",
            sub_namespace="rule.namespace",
            identity_key_value="abc123",
            payload={"severity": "high"},
        )
        assert isinstance(art_id, uuid.UUID)

        # --- post_observation with terminal status (no DB dedup query) ---
        obs_id = await publisher.post_observation(
            subject="obs::subject",
            payload={"note": "ok"},
            status="resolved",
        )
        assert isinstance(obs_id, uuid.UUID)

        # post_observation rejects non-terminal status
        with pytest.raises(ValueError):
            await publisher.post_observation(
                subject="obs::bad",
                payload={},
                status="open",
            )

    # Confirm execute was called (DB interactions happened)
    assert mock_session.execute.await_count > 0
