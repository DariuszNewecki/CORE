from __future__ import annotations

import uuid

from shared.infrastructure.database.models.refusals import RefusalRecord


# ID: 78be2c12-3295-4a92-8c94-70c61eea8c44
def test_RefusalRecord():
    record = RefusalRecord(
        id=uuid.uuid4(),
        component_id="code_generator",
        phase="EXECUTION",
        refusal_type="boundary",
        reason="Violates boundary policy POL-123",
        suggested_action="Reduce scope of request",
        original_request="generate code that bypasses auth",
        confidence=0.1,
        context_data={"boundaries_violated": ["auth"]},
        session_id="sess-1",
        user_id="user-1",
    )

    assert record.component_id == "code_generator"
    assert record.phase == "EXECUTION"
    assert record.refusal_type == "boundary"
    assert record.reason == "Violates boundary policy POL-123"
    assert record.suggested_action == "Reduce scope of request"
    assert record.original_request == "generate code that bypasses auth"
    assert record.confidence == 0.1
    assert record.context_data == {"boundaries_violated": ["auth"]}
    assert record.session_id == "sess-1"
    assert record.user_id == "user-1"
    assert record.__tablename__ == "refusals"

    repr_str = repr(record)
    assert "RefusalRecord" in repr_str
    assert "type=boundary" in repr_str
    assert "component=code_generator" in repr_str
    assert "phase=EXECUTION" in repr_str
