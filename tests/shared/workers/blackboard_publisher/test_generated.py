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
