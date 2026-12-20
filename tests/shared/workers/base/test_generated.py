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
