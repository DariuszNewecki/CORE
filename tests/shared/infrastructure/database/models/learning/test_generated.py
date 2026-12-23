from __future__ import annotations

import uuid
from datetime import UTC, datetime

from shared.infrastructure.database.models.learning import AgentDecision


# ID: 226f9fed-d646-4854-8291-1e469deb6b64
def test_AgentDecision():
    decision = AgentDecision(
        id=uuid.uuid4(),
        task_id=uuid.uuid4(),
        decision_point="choose_tool",
        options_considered={"options": ["a", "b"]},
        chosen_option="a",
        reasoning="a is better",
        confidence=0.85,
        was_correct=True,
        decided_at=datetime.now(UTC),
    )

    assert decision.decision_point == "choose_tool"
    assert decision.chosen_option == "a"
    assert decision.reasoning == "a is better"
    assert decision.confidence == 0.85
    assert decision.was_correct is True
    assert isinstance(decision.id, uuid.UUID)
    assert isinstance(decision.task_id, uuid.UUID)
    assert AgentDecision.__tablename__ == "agent_decisions"
    assert AgentDecision.__table_args__ == ({"schema": "core"},)

    # default id generator behavior when id omitted
    default_decision = AgentDecision(
        task_id=uuid.uuid4(),
        decision_point="p",
        options_considered={},
        chosen_option="x",
        reasoning="r",
        confidence=0.5,
    )
    assert default_decision.id is None or isinstance(default_decision.id, uuid.UUID)


# ID: a2dae476-0339-4745-8bf6-f5dfd76656c9
def test_AgentMemory():
    from shared.infrastructure.database.models.learning import AgentMemory

    memory = AgentMemory(
        cognitive_role="planner",
        resource_name="resource-1",
        memory_type="fact",
        content="The sky is blue",
        relevance_score=0.75,
    )

    assert memory.cognitive_role == "planner"
    assert memory.resource_name == "resource-1"
    assert memory.memory_type == "fact"
    assert memory.content == "The sky is blue"
    assert memory.relevance_score == 0.75
    assert AgentMemory.__tablename__ == "agent_memory"
    assert AgentMemory.__table_args__ == ({"schema": "core"},)


from shared.infrastructure.database.models.learning import Feedback


# ID: 974439dd-22f5-49f4-96a3-6594f0e46748
def test_Feedback():
    import uuid

    task_id = uuid.uuid4()
    action_id = uuid.uuid4()

    feedback = Feedback(
        task_id=task_id,
        action_id=action_id,
        feedback_type="correction",
        message="Please adjust the output",
        corrective_action="Retry with different params",
    )

    assert feedback.task_id == task_id
    assert feedback.action_id == action_id
    assert feedback.feedback_type == "correction"
    assert feedback.message == "Please adjust the output"
    assert feedback.corrective_action == "Retry with different params"
    assert Feedback.__tablename__ == "feedback"
    # Column defaults are Python-side callables; verify by name, not identity
    assert Feedback.id.default.arg.__name__ == "uuid4"
    assert Feedback.applied.default.arg is False
