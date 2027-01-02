from __future__ import annotations

from unittest.mock import MagicMock, patch

from shared.workers.base import Worker


# ID: fd0f1893-7d00-4823-828f-ff7d0c41cf1c
def test_Worker_declaration():
    declaration = {
        "identity": {
            "uuid": "00000000-0000-0000-0000-000000000001",
            "class": "test_worker",
        },
        "metadata": {"title": "Test Worker"},
        "mandate": {"phase": "discover", "approval_required": True},
    }

    # ID: deb3f086-62b3-4aab-bc4b-8a8dd3b12c02
    class TestWorker(Worker):
        declaration_name = "test_worker"

        # ID: 5d3bd804-22b5-4e67-b72b-efc901cb8f0a
        def run(self, *args, **kwargs):
            return None

    with (
        patch.object(Worker, "_load_declaration", return_value=declaration),
        patch("shared.workers.base.BlackboardPublisher", MagicMock()),
    ):
        worker = TestWorker()

    result = worker.declaration
    if callable(result):
        result = result()

    assert result == declaration


# ID: d3757f0b-c0ea-4a46-813b-d1505f915a3b
def test_Worker_approval_required():
    mock_declaration = {
        "identity": {
            "uuid": "12345678-1234-5678-1234-567812345678",
            "class": "TestWorker",
        },
        "metadata": {"title": "Test Worker"},
        "mandate": {"phase": "build", "approval_required": True},
    }

    # ID: dd775051-8d5d-4b4b-9afa-5742b0fa5f00
    class TestWorker(Worker):
        declaration_name = "test-worker"

        # ID: 92b58ced-c809-45d6-8a1b-54e46a291640
        def run(self):
            return None

    with (
        patch.object(
            Worker,
            "_load_declaration",
            return_value=mock_declaration,
        ),
        patch(
            "shared.workers.base.BlackboardPublisher",
            MagicMock(),
        ),
    ):
        worker = TestWorker()

    assert worker.approval_required is True


# ID: 191ab592-cb4a-4255-ba7f-7d7250519edc
def test_Worker_phase():
    declaration = {
        "identity": {
            "uuid": "12345678-1234-5678-1234-567812345678",
            "class": "TestWorker",
        },
        "metadata": {"title": "Test Worker"},
        "mandate": {"phase": "implementation", "approval_required": False},
    }

    # ID: 70185558-b7b5-4965-9976-812132a07bc9
    class TestWorker(Worker):
        declaration_name = "test_worker"

        # ID: d867ba73-b847-40f1-ae79-c0f814734ab8
        def run(self):
            return None

    with (
        patch.object(Worker, "_load_declaration", return_value=declaration),
        patch("shared.workers.base.BlackboardPublisher") as mock_bb,
    ):
        mock_bb.return_value = MagicMock()
        worker = TestWorker()

    # The phase is stored as an instance attribute (set in __init__ from the
    # declaration mandate) and accessed directly — not as a bound method.
    assert worker.phase == "implementation"


# ID: ac875890-227a-4f27-8496-6c535409fe84
def test_Worker_worker_name():
    from shared.workers.base import Worker

    declaration = {
        "identity": {
            "uuid": "12345678-1234-5678-1234-567812345678",
            "class": "StandardWorker",
        },
        "metadata": {"title": "Test Worker Title"},
        "mandate": {"phase": "build", "approval_required": True},
    }

    class _TestWorker(Worker):
        declaration_name = "test_worker"

        # ID: 621a0772-f709-4c47-8d53-fb392dfc1c96
        def run(self) -> None:
            return None

    mock_publisher = MagicMock()

    with (
        patch.object(Worker, "_load_declaration", return_value=declaration),
        patch("shared.workers.base.BlackboardPublisher", return_value=mock_publisher),
    ):
        worker = _TestWorker()

        worker_name_attr = worker.worker_name
        result = worker_name_attr() if callable(worker_name_attr) else worker_name_attr

    assert result == "Test Worker Title"
    assert isinstance(result, str)


import uuid


# ID: d4d3f87a-6a8b-48bd-adcd-04312e58f411
def test_Worker_worker_uuid() -> None:
    expected_uuid = uuid.uuid4()
    declaration = {
        "identity": {"uuid": str(expected_uuid), "class": "Worker"},
        "metadata": {"title": "Test Worker"},
        "mandate": {"phase": "build", "approval_required": True},
    }

    class _DummyWorker(Worker):
        declaration_name = "test-worker-decl"

        # ID: c11c37ce-67d8-4125-b0e2-6bba09ac412b
        def run(self) -> None:
            return None

    with (
        patch.object(_DummyWorker, "_load_declaration", return_value=declaration),
        patch("shared.workers.base.BlackboardPublisher", MagicMock()),
    ):
        worker = _DummyWorker()

    result = worker.worker_uuid

    assert result == expected_uuid
    assert isinstance(result, uuid.UUID)


# ID: ac03155a-a5c0-4079-9ea7-b27a77cdd168
def test_Worker_registered():
    from shared.workers.base import Worker

    declaration = {
        "identity": {
            "uuid": "12345678-1234-5678-1234-567812345678",
            "class": "sample_worker",
        },
        "metadata": {"title": "Sample Worker"},
        "mandate": {"phase": "alpha", "approval_required": False},
    }

    class _TestWorker(Worker):
        declaration_name = "sample_worker"

        # ID: 97e42c06-3f52-45de-a76f-74519785f45b
        def run(self) -> None:  # abstract method implementation for the test
            return None

    with (
        patch.object(Worker, "_load_declaration", return_value=declaration),
        patch("shared.workers.base.BlackboardPublisher", MagicMock()),
    ):
        worker = _TestWorker(declaration_name="sample_worker")

    # Freshly constructed worker has not registered yet.
    assert worker.registered is False

    # After registration flag is flipped, registered reports True.
    worker._registered = True
    assert worker.registered is True


import asyncio
from unittest.mock import AsyncMock


# ID: 1a4f671c-71a0-4f8c-8b56-8e74d11c54fc
def test_Worker_post_unavailable():
    from shared.workers.base import Worker

    class _ConcreteWorker(Worker):
        declaration_name = "test_worker"

        # ID: 6d8ec404-df18-49c6-98bf-8153c785560b
        async def run(self) -> None:
            return None

    worker = _ConcreteWorker.__new__(_ConcreteWorker)
    worker.declaration_name = "test_worker"

    expected_uuid = MagicMock()
    worker.post_observation = AsyncMock(return_value=expected_uuid)

    result = asyncio.run(
        _ConcreteWorker.post_unavailable(
            worker, "subject-x", reason="missing scan root", detail={"path": "/nope"}
        )
    )

    worker.post_observation.assert_awaited_once_with(
        "subject-x",
        {
            "instrument_result": "unavailable",
            "reason": "missing scan root",
            "path": "/nope",
        },
        status="indeterminate",
    )
    assert result is expected_uuid


from pathlib import Path

import pytest


@pytest.mark.asyncio
# ID: f94975b5-b5c2-45a7-b4c9-aad71961072b
async def test_Worker_post_observation():
    class _TestWorker(Worker):
        declaration_name = "test_worker"

        # ID: 75b8eb70-b467-4698-97bb-fb65e5d0093e
        async def run(self):
            return None

    declaration = {
        "identity": {"uuid": str(uuid.uuid4()), "class": "_TestWorker"},
        "metadata": {"title": "Test Worker"},
        "mandate": {"phase": "observe", "approval_required": False},
    }

    with (
        patch.object(_TestWorker, "_load_declaration", return_value=declaration),
        patch("shared.workers.base.BlackboardPublisher", MagicMock()),
    ):
        worker = _TestWorker(repo_root=Path("/tmp/repo"))

    expected_uuid = uuid.uuid4()
    worker._blackboard = MagicMock()
    worker._blackboard.post_observation = AsyncMock(return_value=expected_uuid)

    result = await worker.post_observation("subject-1", {"key": "value"}, status="ok")

    assert result == expected_uuid
    assert worker._cycle_post_count == 1
    worker._blackboard.post_observation.assert_awaited_once_with(
        "subject-1", {"key": "value"}, status="ok"
    )


import pytest


@pytest.mark.asyncio
# ID: 7be96883-4425-41bc-b685-72475747d4c4
async def test_Worker_post_heartbeat():
    worker_uuid = uuid.uuid4()

    declaration = {
        "identity": {"uuid": str(worker_uuid), "class": "worker"},
        "metadata": {"title": "Test Worker"},
        "mandate": {"phase": "build", "approval_required": False},
    }

    class _TestWorker(Worker):
        declaration_name = "test_worker"

        # ID: 69176187-e1ac-420b-9711-d1ab1535099d
        async def run(self):  # pragma: no cover - not exercised here
            pass

    with (
        patch.object(Worker, "_load_declaration", return_value=declaration),
        patch("shared.workers.base.BlackboardPublisher") as mock_bb_cls,
    ):
        mock_blackboard = MagicMock()
        mock_blackboard.post_heartbeat = AsyncMock(return_value=worker_uuid)
        mock_bb_cls.return_value = mock_blackboard

        worker = _TestWorker(repo_root=None)

    result = await worker.post_heartbeat()

    assert result == worker_uuid
    assert worker._cycle_post_count == 1
    mock_blackboard.post_heartbeat.assert_awaited_once()


from uuid import UUID

import pytest


class _ConcreteWorker(Worker):
    declaration_name = "Concrete Test Worker"

    # ID: 117a5426-8908-4d62-82ea-1a81127581b8
    async def run(self):
        return None


@pytest.mark.asyncio
# ID: 3f1e0ece-5be4-4f19-9e05-a54ecdb73041
async def test_Worker_post_report():
    worker = object.__new__(_ConcreteWorker)
    worker._cycle_post_count = 0
    expected_uuid = UUID("12345678-1234-5678-1234-567812345678")
    mock_blackboard = MagicMock()
    mock_blackboard.post_report = AsyncMock(return_value=expected_uuid)
    worker._blackboard = mock_blackboard

    result = await worker.post_report("subject", {"key": "value"})

    assert result == expected_uuid
    assert worker._cycle_post_count == 1
    mock_blackboard.post_report.assert_awaited_once_with("subject", {"key": "value"})


from shared.workers.base import Worker


# ID: b83ed423-6209-448a-8806-79b818811cee
def test_post_artifact_finding():
    class _TestWorker(Worker):
        declaration_name = "test.declaration"

        # ID: 845394bc-550a-4ddd-9b8d-8a0f742ad9dc
        async def run(self):
            return None

    declaration = {
        "identity": {"uuid": str(uuid.uuid4()), "class": "_TestWorker"},
        "metadata": {"title": "Test Worker"},
        "mandate": {"phase": "build", "approval_required": False},
    }

    with (
        patch.object(Worker, "_load_declaration", return_value=declaration),
        patch("shared.workers.base.BlackboardPublisher") as mock_bb_cls,
    ):
        worker = _TestWorker(declaration_name="test.declaration")

        expected_uuid = uuid.uuid4()
        mock_bb = mock_bb_cls.return_value
        mock_bb.post_artifact_finding = AsyncMock(return_value=expected_uuid)
        worker._blackboard = mock_bb

        async def _run():
            return await worker.post_artifact_finding(
                "finding",
                "sub.ns",
                "identity-value",
                {"key": "value"},
            )

        result = asyncio.new_event_loop().run_until_complete(_run())

        assert result == expected_uuid
        assert worker._cycle_post_count == 1
        mock_bb.post_artifact_finding.assert_awaited_once_with(
            "finding",
            "sub.ns",
            "identity-value",
            {"key": "value"},
            resolution_mechanism="reaudit",
        )


from typing import Any

import pytest

from shared.workers.base import Worker


@pytest.mark.asyncio
# ID: 8f5b12da-5cdb-420b-9f19-31dda327c71c
async def test_Worker_post_finding() -> None:
    expected_entry_id = uuid.uuid4()

    class _ConcreteWorker(Worker):
        declaration_name = "test-worker"

        # ID: 2bc4d309-07e2-402f-bde2-0831e2d8179c
        async def run(self) -> None:
            return None

    worker = object.__new__(_ConcreteWorker)
    worker._cycle_post_count = 0
    worker._blackboard = MagicMock()
    worker._blackboard.post_finding = AsyncMock(return_value=expected_entry_id)

    payload: dict[str, Any] = {"key": "value"}
    result = await worker.post_finding(
        "subject-x",
        payload,
        resolution_mechanism="human_review",
    )

    assert result == expected_entry_id
    assert worker._cycle_post_count == 1
    worker._blackboard.post_finding.assert_awaited_once_with(
        "subject-x", payload, resolution_mechanism="human_review"
    )


import pytest

from shared.workers.base import Worker


@pytest.mark.asyncio
# ID: 6804c7a0-fd66-462d-8e4d-2d8ef833f193
async def test_Worker_start():
    class _ConcreteWorker(Worker):
        declaration_name = "test_declaration"

        # ID: 25d3991e-b6de-4cf8-a427-37c3c5a0b764
        async def run(self) -> None:
            return None

    worker = _ConcreteWorker.__new__(_ConcreteWorker)
    worker._worker_name = "TestWorker"
    worker._cycle_post_count = 0
    worker._blackboard = MagicMock()
    worker._blackboard._post_entry = AsyncMock()

    worker._register = AsyncMock()
    worker._suspended_for_stale_code = AsyncMock(return_value=False)
    worker._release_held_claims = AsyncMock()

    # ID: 54dc8d6b-8de0-4241-932c-ab671bda45c6
    async def fake_renew():
        await asyncio.sleep(3600)

    worker._renew_lease_until_cancelled = MagicMock(side_effect=fake_renew)

    # ID: 73562d70-7232-4a0e-8f82-54c0c697aaf7
    async def fake_run():
        worker._cycle_post_count += 1

    worker.run = AsyncMock(side_effect=fake_run)

    await worker.start()

    worker._register.assert_awaited_once()
    worker.run.assert_awaited_once()
    worker._suspended_for_stale_code.assert_awaited_once()
    worker._release_held_claims.assert_awaited_once()
    worker._blackboard._post_entry.assert_not_awaited()


from shared.workers.base import Worker


# ID: c533673c-7c03-4757-8315-1fabb032141f
def test_Worker_run():
    # A minimal concrete subclass that records whether run() delegated
    # to the worker's declared responsibility.
    # ID: 9202d1dd-add9-4da8-bf0f-699caa7a4cc0
    class DummyWorker(Worker):
        declaration_name = "dummy-worker"

        # ID: 49f16358-a18e-4d23-84b3-18864e6fbc19
        async def run(self) -> None:
            await self._post_heartbeat()

        async def _post_heartbeat(self) -> None:
            return None

    declaration = {
        "identity": {
            "uuid": str(uuid.uuid4()),
            "class": "dummy-worker-class",
        },
        "metadata": {"title": "Dummy Worker"},
        "mandate": {"phase": "execution", "approval_required": False},
    }

    with (
        patch.object(Worker, "_load_declaration", return_value=declaration),
        patch(
            "shared.workers.base.BlackboardPublisher",
            MagicMock(),
        ),
    ):
        worker = DummyWorker(repo_root=Path("/tmp/repo"))
        worker._post_heartbeat = AsyncMock()

        asyncio.run(worker.run())

        worker._post_heartbeat.assert_awaited_once()


import pytest

from shared.workers.base import Worker


# ID: 5ca92951-22de-46f9-8843-3921c99dca27
def test_Worker():
    worker_uuid = str(uuid.uuid4())
    declaration = {
        "identity": {
            "uuid": worker_uuid,
            "class": "sensing",
        },
        "metadata": {"title": "Test Worker"},
        "mandate": {
            "phase": "sense",
            "approval_required": False,
            "responsibility": "Test the worker happy path",
        },
    }

    class _TestWorker(Worker):
        declaration_name = "test_worker"

        # ID: 1cd09049-c7cf-429d-b4b2-92d0156e68bd
        async def run(self) -> None:
            await self.post_heartbeat()

    mock_repo = MagicMock()
    mock_repo.load_worker.return_value = declaration

    with (
        patch("shared.workers.base.get_intent_repository", return_value=mock_repo),
        patch("shared.workers.base.validate_worker_declaration") as mock_validate,
        patch("shared.workers.base.BlackboardPublisher") as mock_publisher_cls,
    ):
        mock_publisher = MagicMock()
        mock_publisher_cls.return_value = mock_publisher

        worker = _TestWorker()

        mock_validate.assert_called_once()
        mock_publisher_cls.assert_called_once_with(
            worker_uuid=uuid.UUID(worker_uuid),
            worker_name="Test Worker",
            phase="sense",
            declaration=declaration,
        )
        assert worker.worker_uuid == uuid.UUID(worker_uuid)
        assert worker.worker_name == "Test Worker"
        assert worker.phase == "sense"
        assert worker.approval_required is False
        assert worker.declaration == declaration
        assert worker.registered is False


from shared.workers.base import WorkerDeclaration


# ID: abc6d361-2348-4cba-b9f5-4e5c1661380b
def test_WorkerDeclaration():
    declaration = WorkerDeclaration(
        kind="scheduled",
        metadata={"name": "test-worker", "version": "1.0.0"},
        identity={"role": "tester", "authority": "advisory"},
        mandate={"purpose": "run tests", "scope": "unit"},
        implementation={
            "entrypoint": "shared.workers.test_worker",
            "class": "TestWorker",
        },
        config={"interval_seconds": 60},
    )

    assert declaration.kind == "scheduled"
    assert declaration.metadata["name"] == "test-worker"
    assert declaration.metadata["version"] == "1.0.0"
    assert declaration.identity["role"] == "tester"
    assert declaration.mandate["purpose"] == "run tests"
    assert declaration.implementation["entrypoint"] == "shared.workers.test_worker"
    assert declaration.config == {"interval_seconds": 60}

    # config is optional and defaults to None
    declaration_no_config = WorkerDeclaration(
        kind="event",
        metadata={},
        identity={},
        mandate={},
        implementation={},
    )
    assert declaration_no_config.config is None


import pytest

from shared.workers.base import WorkerSilenceError


# ID: 7d820d1d-e598-4a22-96d0-831d8d5390de
def test_WorkerSilenceError():
    message = "Worker run() completed without posting any blackboard entry"
    error = WorkerSilenceError(message)

    assert isinstance(error, WorkerSilenceError)
    assert isinstance(error, RuntimeError)
    assert str(error) == message

    with pytest.raises(WorkerSilenceError):
        raise WorkerSilenceError(message)


from shared.workers.base import WorkerRegistrationError


# ID: d88790ee-86a5-49e5-a76e-33d74fdd6194
def test_WorkerRegistrationError():
    error = WorkerRegistrationError("worker failed to register")
    assert isinstance(error, RuntimeError)
    assert str(error) == "worker failed to register"


from shared.workers.base import WorkerConfigurationError


# ID: 5eacff85-54fc-4fb6-9f1a-87107708715a
def test_WorkerConfigurationError():
    error = WorkerConfigurationError("invalid declaration")
    assert isinstance(error, RuntimeError)
    assert str(error) == "invalid declaration"
