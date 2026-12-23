from __future__ import annotations

from shared.infrastructure.database.models.decision_traces import DecisionTrace


# ID: 0a0690ab-da82-4970-a6b6-7f1db3087807
def test_DecisionTrace():
    trace = DecisionTrace()
    trace.session_id = "abcdef12-3456-7890-abcd-ef1234567890"
    trace.agent_name = "CodeGenerator"
    trace.decision_count = 3
    trace.goal = "Generate feature"
    trace.decisions = [
        {"agent": "CodeGenerator", "decision_type": "action", "rationale": "test"}
    ]

    result = repr(trace)

    assert result == "<DecisionTrace abcdef12 CodeGenerator 3 decisions>"
    assert trace.decisions == [
        {"agent": "CodeGenerator", "decision_type": "action", "rationale": "test"}
    ]
