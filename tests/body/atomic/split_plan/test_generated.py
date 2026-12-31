from __future__ import annotations

import pytest

from body.atomic.split_plan import SplitPlanError


# ID: 74169f71-a69c-4ed5-be67-c4bf3c01530a
def test_SplitPlanError():
    err = SplitPlanError("malformed split plan")
    assert isinstance(err, Exception)
    assert str(err) == "malformed split plan"
    assert err.args == ("malformed split plan",)
    assert (
        err.__doc__ == "Raised when a split plan is malformed or violates constraints."
    )

    with pytest.raises(SplitPlanError) as excinfo:
        raise SplitPlanError("violates constraints")
    assert str(excinfo.value) == "violates constraints"
    assert isinstance(excinfo.value, SplitPlanError)

    with pytest.raises(Exception) as excinfo2:
        raise SplitPlanError("plain exception catch")
    assert str(excinfo2.value) == "plain exception catch"


# ID: ae82ee29-c10f-43ed-8b3a-28cc2d899711
def test_ModuleSpec() -> None:
    from body.atomic.split_plan import ModuleSpec

    # Normal case: construct with the required fields and default is_class_split
    spec = ModuleSpec(
        module_name="body.core.utils",
        symbols=["helper_a", "helper_b"],
        rationale="Too many helpers in one module",
    )
    assert spec.module_name == "body.core.utils"
    assert spec.symbols == ["helper_a", "helper_b"]
    assert spec.rationale == "Too many helpers in one module"
    assert spec.is_class_split is False

    # Normal case with explicit is_class_split
    class_spec = ModuleSpec(
        module_name="body.core.big_class",
        symbols=["BigClass"],
        rationale="Class split into mixins",
        is_class_split=True,
    )
    assert class_spec.module_name == "body.core.big_class"
    assert class_spec.symbols == ["BigClass"]
    assert class_spec.rationale == "Class split into mixins"
    assert class_spec.is_class_split is True

    # Failure cases: required keyword arguments must not be omitted
    for missing in ("module_name", "symbols", "rationale"):
        kwargs = {
            "module_name": "m",
            "symbols": ["s"],
            "rationale": "r",
        }
        kwargs.pop(missing)
        raised = False
        try:
            ModuleSpec(**kwargs)
        except TypeError:
            raised = True
        assert raised, f"expected TypeError when {missing} is missing"

    # Positional construction matches field order
    pos_spec = ModuleSpec("m", ["x"], "why")
    assert pos_spec.module_name == "m"
    assert pos_spec.symbols == ["x"]
    assert pos_spec.rationale == "why"
    assert pos_spec.is_class_split is False
