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


from shared.component_primitive import Component


# ID: b11a046d-e28b-4d24-99a6-3b5fd11662d7
def test_Component():
    class _ConcreteComponent(Component):
        """A concrete component for testing."""

        @property
        # ID: a724a9d9-289f-4275-ba66-2a515e6ecf5b
        def phase(self):
            phase_mock = MagicMock()
            phase_mock.value = "execution"
            return phase_mock

        # ID: db2d18f4-24d5-4642-9593-40ee3207c9e2
        async def execute(self, *args, **kwargs):
            return {"status": "ok"}

    component = _ConcreteComponent()

    # component_id defaults to lowercase class name
    assert component.component_id == "_concretecomponent"

    # description defaults to first line of docstring
    assert component.description == "A concrete component for testing."

    # repr uses class name and phase value
    assert repr(component) == "_ConcreteComponent(phase=execution)"

    # execute returns the concrete result
    import asyncio

    result = asyncio.run(component.execute())
    assert result == {"status": "ok"}


# ID: ab4b3e98-0a60-40f2-93fc-401f46ccb563
def test_Component_component_id():
    # ID: 36b06f52-2656-485e-a618-4c8145fc6ec7
    class MySampleComponent(Component):
        pass

    comp = MySampleComponent()
    assert comp.component_id == "mysamplecomponent"


import pytest


# ID: 0c6e8b06-c72e-470d-827b-ca6f85ae76ad
def test_Component_phase():
    # ID: 45888ed9-d9fa-4e6f-ac3b-45cedf76c230
    class DummyComponent(Component):
        def __init__(self):
            pass

    comp = DummyComponent()
    with pytest.raises(NotImplementedError, match="must declare its phase"):
        _ = comp.phase


# ID: 5b73801f-846b-4609-8a6f-8509a311020c
def test_Component_description():
    # ID: b318c4c2-0246-4b98-8769-2270ecc1317b
    class SampleComponent(Component):
        """Handles sample processing for the pipeline.

        Additional detail line that should not appear in the description.
        """

    component = SampleComponent()
    result = (
        component.description()
        if callable(component.description)
        else component.description
    )
    assert result == "Handles sample processing for the pipeline."


@pytest.mark.asyncio
# ID: caea1e2e-74bc-4c12-b13f-af67948b5a85
async def test_Component_execute():
    # ID: 5fc2967f-39a3-4b88-8d72-22a63b73a297
    class ConcreteComponent(Component):
        # ID: 0ec92188-d3fd-4bf6-af35-c283d9c2d60b
        async def execute(self, *args, **kwargs):
            return await super().execute(*args, **kwargs)

    component = ConcreteComponent()
    with pytest.raises(
        NotImplementedError, match="ConcreteComponent must implement execute\\(\\)"
    ):
        await component.execute()


import sys
import types
from unittest.mock import patch

from shared.component_primitive import discover_components


# ID: c0710253-4650-427f-9f6e-0740eb3e9565
def test_discover_components():
    # ID: bed3a206-8425-4840-a132-1520732532b1
    class SampleComponent(Component):
        component_id = "samplecomponent"

    # Build a synthetic package with a real submodule so that
    # importlib.import_module / pkgutil.walk_packages / inspect.getmembers
    # all behave naturally.
    pkg = types.ModuleType("fake_pkg_for_discovery")
    pkg.__path__ = []
    sub = types.ModuleType("fake_pkg_for_discovery.mod")
    sub.SampleComponent = SampleComponent

    # ID: b9aada5c-7ec5-446a-ac6d-e8e6f29fe309
    def fake_walk_packages(path, prefix):
        yield (None, "fake_pkg_for_discovery.mod", False)

    fake_modules = {
        **sys.modules,
        "fake_pkg_for_discovery": pkg,
        "fake_pkg_for_discovery.mod": sub,
    }

    # ID: 008ebb94-73d6-4cc8-9802-d3979dc12856
    def fake_import(name):
        return fake_modules[name]

    with (
        patch.dict(
            sys.modules,
            {
                "fake_pkg_for_discovery": pkg,
                "fake_pkg_for_discovery.mod": sub,
            },
        ),
        patch("pkgutil.walk_packages", side_effect=fake_walk_packages),
        patch("importlib.import_module", side_effect=fake_import),
        patch(
            "shared.component_primitive._static_component_id",
            side_effect=lambda obj: getattr(obj, "component_id", None),
        ),
    ):
        result = discover_components("fake_pkg_for_discovery")

    assert "samplecomponent" in result
    assert result["samplecomponent"] is SampleComponent
