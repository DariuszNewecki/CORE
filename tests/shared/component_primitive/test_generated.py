from __future__ import annotations

from shared.component_primitive import ComponentPhase


# ID: c185e3fb-e929-40ec-a20c-10c65e8a5f4e
def test_ComponentPhase():
    assert ComponentPhase.INTERPRET.value == "interpret"
    assert ComponentPhase.PARSE.value == "parse"
    assert ComponentPhase.LOAD.value == "load"
    assert ComponentPhase.AUDIT.value == "audit"
    assert ComponentPhase.RUNTIME.value == "runtime"
    assert ComponentPhase.EXECUTION.value == "execution"
    assert ComponentPhase.EXECUTION == "execution"
    assert [p.name for p in ComponentPhase] == [
        "INTERPRET",
        "PARSE",
        "LOAD",
        "AUDIT",
        "RUNTIME",
        "EXECUTION",
    ]


from unittest.mock import MagicMock

from shared.component_primitive import ComponentResult


# ID: 36ea7939-f9a0-4473-a58a-9a3cad7c1218
def test_ComponentResult():
    phase = MagicMock(name="ComponentPhase")

    result = ComponentResult(
        component_id="comp-001",
        ok=True,
        data={"key": "value"},
        phase=phase,
    )

    assert result.component_id == "comp-001"
    assert result.ok is True
    assert result.data == {"key": "value"}
    assert result.phase is phase
    assert result.confidence == 1.0
    assert result.next_suggested is None
    assert result.metadata == {}
    assert result.duration_sec == 0.0

    result_with_meta = ComponentResult(
        component_id="comp-002",
        ok=False,
        data={},
        phase=phase,
        confidence=0.5,
        next_suggested="next-comp",
        metadata={"error": "boom"},
        duration_sec=1.25,
    )

    assert result_with_meta.ok is False
    assert result_with_meta.confidence == 0.5
    assert result_with_meta.next_suggested == "next-comp"
    assert result_with_meta.metadata == {"error": "boom"}
    assert result_with_meta.duration_sec == 1.25
