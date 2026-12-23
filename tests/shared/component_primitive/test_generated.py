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
