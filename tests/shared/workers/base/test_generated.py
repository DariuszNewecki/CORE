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
