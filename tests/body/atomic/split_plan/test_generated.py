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


import json

from body.atomic.split_plan import ModuleSpec, SplitPlan


def _mod(module_name="a", symbols=("x",), rationale="r", is_class_split=False):
    return ModuleSpec(
        module_name=module_name,
        symbols=list(symbols),
        rationale=rationale,
        is_class_split=is_class_split,
    )


def _plan(**kwargs):
    kwargs.setdefault("source_file", "pkg/mod.py")
    kwargs.setdefault("new_package_name", "mod")
    kwargs.setdefault("modules", [_mod("a", ("x",)), _mod("b", ("y",))])
    return SplitPlan(**kwargs)


# ID: 082bc84e-b7f8-4bea-b7a2-5a267041a657
def test_SplitPlan():
    from body.atomic.split_plan import SplitPlanError

    # --- validate(): minimum 2 modules ---
    plan_zero = _plan(modules=[])
    with pytest.raises(SplitPlanError, match="at least 2 modules"):
        plan_zero.validate()

    plan_one = _plan(modules=[_mod("a", ("x",))])
    with pytest.raises(SplitPlanError, match="at least 2 modules"):
        plan_one.validate()

    # --- validate(): empty symbol list ---
    plan_empty_symbols = _plan(modules=[_mod("a", ()), _mod("b", ("y",))])
    with pytest.raises(SplitPlanError, match="empty symbol list"):
        plan_empty_symbols.validate()

    # --- validate(): invalid identifier ---
    plan_bad_ident = _plan(modules=[_mod("not-valid-name", ("x",)), _mod("b", ("y",))])
    with pytest.raises(SplitPlanError, match="not a valid Python identifier"):
        plan_bad_ident.validate()

    # --- validate(): keyword is not a valid identifier ---
    plan_keyword = _plan(modules=[_mod("class", ("x",)), _mod("b", ("y",))])
    with pytest.raises(SplitPlanError, match="not a valid Python identifier"):
        plan_keyword.validate()

    # --- validate(): duplicate symbol across modules ---
    plan_dup = _plan(modules=[_mod("a", ("x",)), _mod("b", ("x",))])
    with pytest.raises(SplitPlanError, match="appears in more than one module"):
        plan_dup.validate()

    # --- validate(): package name must match source file stem ---
    plan_bad_pkg = _plan(new_package_name="wrong")
    with pytest.raises(SplitPlanError, match="must match source file stem"):
        plan_bad_pkg.validate()

    # --- validate(): normal valid plan passes ---
    valid = _plan(confidence=0.9)
    assert valid.validate() is None

    # --- validate(): empty source_file skips stem check ---
    no_source = _plan(source_file="", new_package_name="anything")
    assert no_source.validate() is None

    # --- from_llm_json(): malformed JSON ---
    with pytest.raises(SplitPlanError, match="Malformed JSON"):
        SplitPlan.from_llm_json("{not json")

    # --- from_llm_json(): non-object JSON ---
    with pytest.raises(SplitPlanError, match="Expected a JSON object"):
        SplitPlan.from_llm_json(json.dumps([1, 2, 3]))

    # --- from_llm_json(): LLM declined ---
    with pytest.raises(SplitPlanError, match="llm_declined"):
        SplitPlan.from_llm_json(json.dumps({"can_split": False, "reason": "too small"}))

    # --- from_llm_json(): fenced JSON with markdown code block ---
    fenced = (
        "```json\n"
        + json.dumps(
            {
                "source_file": "pkg/mod.py",
                "new_package_name": "mod",
                "confidence": 0.75,
                "modules": [
                    {"module_name": "a", "symbols": ["x"], "rationale": "first"},
                    {
                        "module_name": "b",
                        "symbols": ["y"],
                        "is_class_split": True,
                    },
                ],
            }
        )
        + "\n```"
    )
    plan = SplitPlan.from_llm_json(fenced)
    assert isinstance(plan, SplitPlan)
    assert plan.source_file == "pkg/mod.py"
    assert plan.new_package_name == "mod"
    assert plan.confidence == pytest.approx(0.75)
    assert [m.module_name for m in plan.modules] == ["a", "b"]
    assert plan.modules[0].symbols == ["x"]
    assert plan.modules[0].rationale == "first"
    assert plan.modules[1].is_class_split is True

    # --- from_llm_json(): validation failure propagates ---
    bad_modules = json.dumps(
        {
            "source_file": "pkg/mod.py",
            "new_package_name": "mod",
            "modules": [{"module_name": "a", "symbols": ["x"]}],
        }
    )
    with pytest.raises(SplitPlanError, match="at least 2 modules"):
        SplitPlan.from_llm_json(bad_modules)
