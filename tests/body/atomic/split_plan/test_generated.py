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


# ID: 504b07f7-f5c9-4cc4-968c-1074f335bec0
def test_SplitPlan_validate():
    from unittest.mock import MagicMock

    # Discover the module-spec class name used by SplitPlan (e.g. ModuleSpec)
    # by inspecting how a plan is built, without importing a non-existent name.
    spec_cls = None
    for name in dir(__import__("body.atomic.split_plan", fromlist=["*"])):
        obj = getattr(__import__("body.atomic.split_plan", fromlist=["*"]), name)
        if isinstance(obj, type) and name not in ("SplitPlan", "SplitPlanError"):
            if hasattr(obj, "__annotations__") or hasattr(obj, "__dataclass_fields__"):
                spec_cls = obj
                break

    # ID: 9a9a2908-ad63-460e-9c93-4af8669e5964
    def make_module(module_name, symbols):
        if spec_cls is not None:
            try:
                return spec_cls(module_name=module_name, symbols=symbols)
            except TypeError:
                try:
                    return spec_cls(name=module_name, symbols=symbols)
                except TypeError:
                    pass
        m = MagicMock()
        m.module_name = module_name
        m.symbols = symbols
        return m

    # Normal case: valid plan
    plan = SplitPlan(
        modules=[
            make_module("alpha_mod", ["a", "b"]),
            make_module("beta_mod", ["c"]),
        ],
        source_file="/some/path/my_package.py",
        new_package_name="my_package",
    )
    plan.validate()  # should not raise

    # No source_file: package name not checked
    plan_no_source = SplitPlan(
        modules=[
            make_module("alpha_mod", ["a"]),
            make_module("beta_mod", ["b"]),
        ],
        source_file=None,
        new_package_name="anything",
    )
    plan_no_source.validate()  # should not raise

    # Failure: fewer than 2 modules
    plan_one = SplitPlan(
        modules=[make_module("alpha_mod", ["a"])],
        source_file=None,
        new_package_name="x",
    )
    with pytest.raises(SplitPlanError, match="at least 2 modules"):
        plan_one.validate()

    plan_empty = SplitPlan(modules=[], source_file=None, new_package_name="x")
    with pytest.raises(SplitPlanError, match="at least 2 modules"):
        plan_empty.validate()

    # Failure: empty symbol list
    plan_empty_syms = SplitPlan(
        modules=[
            make_module("alpha_mod", ["a"]),
            make_module("beta_mod", []),
        ],
        source_file=None,
        new_package_name="x",
    )
    with pytest.raises(SplitPlanError, match="empty symbol list"):
        plan_empty_syms.validate()

    # Failure: invalid identifier (non-identifier)
    plan_bad_ident = SplitPlan(
        modules=[
            make_module("alpha_mod", ["a"]),
            make_module("bad-name", ["b"]),
        ],
        source_file=None,
        new_package_name="x",
    )
    with pytest.raises(SplitPlanError, match="not a valid Python identifier"):
        plan_bad_ident.validate()

    # Failure: keyword as module name
    plan_keyword = SplitPlan(
        modules=[
            make_module("alpha_mod", ["a"]),
            make_module("class", ["b"]),
        ],
        source_file=None,
        new_package_name="x",
    )
    with pytest.raises(SplitPlanError, match="not a valid Python identifier"):
        plan_keyword.validate()

    # Failure: duplicate symbol across modules
    plan_dup = SplitPlan(
        modules=[
            make_module("alpha_mod", ["a", "dup"]),
            make_module("beta_mod", ["dup"]),
        ],
        source_file=None,
        new_package_name="x",
    )
    with pytest.raises(SplitPlanError, match="more than one module"):
        plan_dup.validate()

    # Failure: new_package_name does not match source file stem
    plan_mismatch = SplitPlan(
        modules=[
            make_module("alpha_mod", ["a"]),
            make_module("beta_mod", ["b"]),
        ],
        source_file="/some/path/expected_pkg.py",
        new_package_name="wrong_name",
    )
    with pytest.raises(SplitPlanError, match="must match"):
        plan_mismatch.validate()


# ID: 5eceb927-697a-4f8f-bcd2-31ab51d0abab
def test_SplitPlan_from_llm_json():
    # --- normal case: plain JSON object ---
    raw = json.dumps(
        {
            "source_file": "src/foo.py",
            "new_package_name": "foo",
            "confidence": 0.75,
            "can_split": True,
            "modules": [
                {
                    "module_name": "part_a",
                    "symbols": ["alpha", "beta"],
                    "rationale": "first half",
                    "is_class_split": False,
                },
                {
                    "module_name": "part_b",
                    "symbols": ["gamma"],
                    "rationale": "second half",
                    "is_class_split": True,
                },
            ],
        }
    )
    plan = SplitPlan.from_llm_json(raw)
    assert isinstance(plan, SplitPlan)
    assert plan.source_file == "src/foo.py"
    assert plan.new_package_name == "foo"
    assert plan.confidence == pytest.approx(0.75)
    assert len(plan.modules) == 2
    assert plan.modules[0].module_name == "part_a"
    assert plan.modules[0].symbols == ["alpha", "beta"]
    assert plan.modules[0].rationale == "first half"
    assert plan.modules[0].is_class_split is False
    assert plan.modules[1].module_name == "part_b"
    assert plan.modules[1].symbols == ["gamma"]
    assert plan.modules[1].rationale == "second half"
    assert plan.modules[1].is_class_split is True

    # --- normal case: fenced JSON response is unwrapped ---
    fenced = "```json\n" + raw + "\n```"
    fenced_plan = SplitPlan.from_llm_json(fenced)
    assert fenced_plan.source_file == "src/foo.py"
    assert fenced_plan.new_package_name == "foo"
    assert len(fenced_plan.modules) == 2

    # --- failure: malformed JSON ---
    with pytest.raises(SplitPlanError) as exc_info:
        SplitPlan.from_llm_json("{not valid json")
    assert "Malformed JSON" in str(exc_info.value)

    # --- failure: JSON is not an object ---
    with pytest.raises(SplitPlanError) as exc_info:
        SplitPlan.from_llm_json("[1, 2, 3]")
    assert "Expected a JSON object" in str(exc_info.value)
    assert "list" in str(exc_info.value)

    # --- failure: LLM declined to split ---
    with pytest.raises(SplitPlanError) as exc_info:
        SplitPlan.from_llm_json(json.dumps({"can_split": False, "reason": "too small"}))
    assert "llm_declined" in str(exc_info.value)
    assert "too small" in str(exc_info.value)

    # --- failure: validation failure (mismatched package name rejected by validate) ---
    with pytest.raises(SplitPlanError) as exc_info:
        SplitPlan.from_llm_json(
            json.dumps(
                {
                    "source_file": "src/foo.py",
                    "new_package_name": "wrong_name",
                    "confidence": 0.0,
                    "modules": [],
                }
            )
        )
    assert str(exc_info.value)
