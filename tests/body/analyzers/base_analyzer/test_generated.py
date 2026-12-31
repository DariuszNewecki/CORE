from __future__ import annotations

from body.analyzers.base_analyzer import BaseAnalyzer
from shared.component_primitive import Component, ComponentPhase


# ID: 84e77027-9cb8-414e-9ed8-8fe989078353
def test_BaseAnalyzer():
    analyzer = BaseAnalyzer()

    # The phase property always reports the PARSE phase.
    phase = analyzer.phase
    assert phase == ComponentPhase.PARSE
    assert isinstance(phase, ComponentPhase)

    # Repeated access is stable (no side effects / no per-call variation).
    assert analyzer.phase == ComponentPhase.PARSE

    # Analyzers are Components, and the phase is provided by BaseAnalyzer's
    # property override rather than something returning None or another phase.
    assert isinstance(analyzer, Component)
    assert phase is not None
    assert phase != ComponentPhase.__dict__.get("PLAN")
    assert phase != ComponentPhase.__dict__.get("MEASURE")

    # The phase property is read-only on BaseAnalyzer: it returns a value
    # through a descriptor and does not allow attribute assignment.
    try:
        analyzer.phase = ComponentPhase.PARSE
    except AttributeError:
        pass
    else:
        raise AssertionError("BaseAnalyzer.phase should be read-only")
    assert analyzer.phase == ComponentPhase.PARSE


# ID: c9331a58-38a2-4699-9174-c63e5b925837
def test_BaseAnalyzer_phase() -> None:
    class _Analyzer(BaseAnalyzer):
        pass

    instance = _Analyzer()
    result = instance.phase
    assert result is ComponentPhase.PARSE
    assert result == ComponentPhase.PARSE
