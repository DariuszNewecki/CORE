from __future__ import annotations

import pytest

from body.atomic.registry import ConstitutionalError


# ID: b2151a2c-214c-4661-b9c1-1c8181a4a74b
def test_ConstitutionalError():
    # Normal case: instantiation with a message, and it is a RuntimeError
    err = ConstitutionalError("invariant violated")
    assert isinstance(err, RuntimeError)
    assert str(err) == "invariant violated"
    assert err.args == ("invariant violated",)

    # Normal case: can be raised and caught as RuntimeError
    with pytest.raises(ConstitutionalError) as exc_info:
        raise ConstitutionalError("registry broken")
    assert str(exc_info.value) == "registry broken"
    assert isinstance(exc_info.value, RuntimeError)

    # Failure case: no-args construction still works, args is empty tuple
    empty = ConstitutionalError()
    assert empty.args == ()
    assert str(empty) == ""

    # Failure case: multiple args preserved as-is
    multi = ConstitutionalError("a", "b")
    assert multi.args == ("a", "b")

    # Failure case: it is specifically an exception subclass and raiseable
    with pytest.raises(RuntimeError):
        raise ConstitutionalError("as runtime error")
    assert issubclass(ConstitutionalError, Exception)


from body.atomic.registry import ActionCategory


# ID: 7ddb03a3-4e8d-4090-aa97-25dc0217ea21
def test_ActionCategory():
    # Normal case: all members exist with exact values
    assert ActionCategory.FIX.value == "fix"
    assert ActionCategory.SYNC.value == "sync"
    assert ActionCategory.CHECK.value == "check"
    assert ActionCategory.BUILD.value == "build"
    assert ActionCategory.STATE.value == "state"

    # Enum semantics: it is a str subclass and str-comparable
    assert isinstance(ActionCategory.FIX, str)
    assert ActionCategory.FIX == "fix"
    assert str(ActionCategory.FIX) in ("fix", "ActionCategory.FIX")
    assert ActionCategory("fix") is ActionCategory.FIX
    assert ActionCategory("state") is ActionCategory.STATE

    # Exact membership: no extra or renamed members
    assert {m.name for m in ActionCategory} == {
        "FIX",
        "SYNC",
        "CHECK",
        "BUILD",
        "STATE",
    }
    assert len(ActionCategory) == 5
    assert {m.value for m in ActionCategory} == {
        "fix",
        "sync",
        "check",
        "build",
        "state",
    }

    # Failure case: unknown value raises ValueError
    with pytest.raises(ValueError):
        ActionCategory("unknown")

    # Failure case: attribute lookup for a missing member raises AttributeError
    with pytest.raises(AttributeError):
        _ = ActionCategory.DELETE


from dataclasses import fields, is_dataclass
from unittest.mock import AsyncMock

from body.atomic.registry import ActionDefinition


# ID: e9830719-5ac5-45c5-a05f-653ad93626b8
def test_ActionDefinition() -> None:
    # Normal case: all defaults for a minimal action.
    executor = AsyncMock()
    action = ActionDefinition(
        action_id="fix.format",
        description="Format code",
        category="quality",
        policies=["P-1", "P-2"],
        executor=executor,
    )

    assert is_dataclass(action)
    assert action.action_id == "fix.format"
    assert action.description == "Format code"
    assert action.category == "quality"
    assert action.policies == ["P-1", "P-2"]
    assert action.executor is executor
    assert action.impact_level == ""
    assert action.artifact_type == ()
    assert action.requires_db is False
    assert action.requires_vectors is False
    assert action.remediates == []
    assert action.runs_candidate_code is False

    # remediates defaults must be independent list instances per action.
    other = ActionDefinition(
        action_id="sync.db",
        description="Sync db",
        category="maintenance",
        policies=[],
        executor=executor,
    )
    assert other.remediates == []
    assert action.remediates is not other.remediates
    action.remediates.append("purity.stable_id_anchor")
    assert other.remediates == []
    assert action.remediates == ["purity.stable_id_anchor"]

    # Non-default values are preserved exactly.
    full = ActionDefinition(
        action_id="apply.patch",
        description="Apply candidate patch",
        category="code",
        policies=["P-3"],
        executor=executor,
        impact_level="dangerous",
        artifact_type=("f41.a", "f41.b"),
        requires_db=True,
        requires_vectors=True,
        remediates=["linkage.assign_ids"],
        runs_candidate_code=True,
    )
    assert full.impact_level == "dangerous"
    assert full.artifact_type == ("f41.a", "f41.b")
    assert full.requires_db is True
    assert full.requires_vectors is True
    assert full.remediates == ["linkage.assign_ids"]
    assert full.runs_candidate_code is True

    # Required fields being absent must raise TypeError.
    with pytest.raises(TypeError):
        ActionDefinition(
            description="missing", category="x", policies=[], executor=executor
        )  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        ActionDefinition(action_id="a", description="d", category="x", policies=[])  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        ActionDefinition(action_id="a", category="x", policies=[], executor=executor)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        ActionDefinition(action_id="a", description="d", policies=[], executor=executor)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        ActionDefinition(
            action_id="a", description="d", category="x", executor=executor
        )  # type: ignore[call-arg]

    # The executor is never invoked by construction.
    executor.assert_not_called()

    # All declared fields exist with their names.
    field_names = {f.name for f in fields(ActionDefinition)}
    assert field_names == {
        "action_id",
        "description",
        "category",
        "policies",
        "executor",
        "impact_level",
        "artifact_type",
        "requires_db",
        "requires_vectors",
        "remediates",
        "runs_candidate_code",
    }


from types import SimpleNamespace
from unittest.mock import patch

from body.atomic.registry import ActionRegistry


# ID: 54cc42ee-7587-47c7-b3c6-a3970cd18707
def test_ActionRegistry():
    # Build lightweight stand-ins for ActionDefinition / ActionCategory
    class _Cat:
        def __init__(self, name):
            self.name = name

        def __eq__(self, other):
            return isinstance(other, _Cat) and other.name == self.name

    cat_a = _Cat("A")
    cat_b = _Cat("B")

    # ID: ca41cec3-8a0d-4877-8245-b63789ddd0e5
    def make_def(action_id, category, remediates=()):
        return SimpleNamespace(
            action_id=action_id,
            category=category,
            remediates=tuple(remediates),
            impact_level=None,
            artifact_type=(),
        )

    reg = ActionRegistry()

    # register + get
    d1 = make_def("a1", cat_a, remediates=("c1", "c2"))
    d2 = make_def("a2", cat_a, remediates=("c2", "c3"))
    d3 = make_def("a3", cat_b)

    with patch("body.atomic.registry.logger") as mock_logger:
        reg.register(d1)
        reg.register(d2)
        reg.register(d3)

        # duplicate registration raises ValueError
        try:
            reg.register(d1)
            assert False, "expected ValueError on duplicate registration"
        except ValueError as exc:
            assert "a1" in str(exc)

        # duplicate check_id 'c2' was already claimed by 'a1' -> warning + keep first claim
        assert mock_logger.warning.called
        assert reg._remediates_index["c2"] == "a1"

    assert reg._remediates_index == {"c1": "a1", "c2": "a1", "c3": "a2"}

    # get: found and missing
    assert reg.get("a1") is d1
    assert reg.get("missing") is None

    # get_by_category
    assert reg.get_by_category(cat_a) == [d1, d2]
    assert reg.get_by_category(cat_b) == [d3]
    assert reg.get_by_category(_Cat("C")) == []

    # list_all
    assert reg.list_all() == [d1, d2, d3]

    # apply_risk_config: missing entry -> ConstitutionalError
    with patch("body.atomic.registry.ConstitutionalError", Exception):
        try:
            reg.apply_risk_config({"a1": "high"})
            assert False, "expected error for missing registered actions"
        except Exception as exc:
            msg = str(exc)
            assert "a2" in msg and "a3" in msg

    # apply_risk_config: success path (local imports patched at defining module)
    mapping = {
        "a1": "high",
        "a2": {"impact_level": "low", "artifact_types": ["x", "y"]},
        "a3": {"impact_level": "medium"},
    }
    with (
        patch(
            "shared.infrastructure.intent.action_risk._extract_impact_level",
            side_effect=lambda aid, raw: (
                raw if isinstance(raw, str) else raw["impact_level"]
            ),
        ) as m_impl,
        patch(
            "shared.infrastructure.intent.action_risk._extract_artifact_types",
            side_effect=lambda raw: (
                () if isinstance(raw, str) else tuple(raw.get("artifact_types", ()))
            ),
        ) as m_art,
    ):
        reg.apply_risk_config(mapping)

    assert d1.impact_level == "high"
    assert d1.artifact_type == ()
    assert d2.impact_level == "low"
    assert d2.artifact_type == ("x", "y")
    assert d3.impact_level == "medium"
    assert d3.artifact_type == ()
    assert m_impl.call_count == 3
    assert m_art.call_count == 3


from unittest.mock import MagicMock


# ID: b111b170-f8fe-42b0-9e9a-fddec532196d
def test_ActionRegistry_register():
    registry = ActionRegistry()

    first = MagicMock()
    first.action_id = "ACT-1"
    first.remediates = ["CHK-1", "CHK-2"]

    second = MagicMock()
    second.action_id = "ACT-2"
    second.remediates = ["CHK-2", "CHK-3"]

    with patch("body.atomic.registry.logger") as mock_logger:
        registry.register(first)
        assert registry._actions["ACT-1"] is first
        assert registry._remediates_index == {"CHK-1": "ACT-1", "CHK-2": "ACT-1"}
        mock_logger.warning.assert_not_called()

        # Conflict on CHK-2: existing claim by ACT-1 must be preserved, CHK-3 newly claimed
        registry.register(second)
        assert registry._actions["ACT-2"] is second
        assert registry._remediates_index == {
            "CHK-1": "ACT-1",
            "CHK-2": "ACT-1",
            "CHK-3": "ACT-2",
        }
        mock_logger.warning.assert_called_once_with(
            "check_id '%s' already claimed by action '%s', skipping claim by '%s'",
            "CHK-2",
            "ACT-1",
            "ACT-2",
        )

        # Duplicate action_id raises ValueError and does not touch state
        duplicate = MagicMock()
        duplicate.action_id = "ACT-1"
        duplicate.remediates = ["CHK-9"]

        try:
            registry.register(duplicate)
        except ValueError as exc:
            assert str(exc) == "Action already registered: ACT-1"
        else:
            raise AssertionError("Expected ValueError for duplicate action_id")

        assert registry._actions["ACT-1"] is first
        assert "CHK-9" not in registry._remediates_index
        assert mock_logger.warning.call_count == 1


# ID: a70e5a4f-e575-4be0-85b3-9fd01248b48d
def test_ActionRegistry_get():
    # Normal case: an existing action definition is returned unchanged
    registry = ActionRegistry()
    sentinel = object()
    registry._actions["act-1"] = sentinel

    result = registry.get("act-1")
    assert result is sentinel

    # Missing ID returns None (early return via dict.get default)
    assert registry.get("missing-id") is None
    assert registry.get("act-1-extra") is None

    # Key lookup must be exact — reverse index entries must not leak in
    registry._remediates_index["check-1"] = "act-1"
    assert registry.get("check-1") is None

    # Registry is isolated: a freshly built instance has no entries
    assert ActionRegistry().get("act-1") is None

    # Empty string key behaves like any other lookup
    registry._actions[""] = sentinel
    assert registry.get("") is sentinel


# ID: 9ae1bf17-17b7-48f1-8c72-a247c1d06ef6
def test_ActionRegistry_get_by_category() -> None:
    registry = ActionRegistry()

    # Empty registry returns an empty list
    assert registry.get_by_category("security") == []

    sec_a = SimpleNamespace(category="security", action_id="sec-a")
    sec_b = SimpleNamespace(category="security", action_id="sec-b")
    perf_a = SimpleNamespace(category="performance", action_id="perf-a")

    registry._actions["sec-a"] = sec_a
    registry._actions["perf-a"] = perf_a
    registry._actions["sec-b"] = sec_b

    # Normal case: returns only matching category, preserving insertion order
    result = registry.get_by_category("security")
    assert result == [sec_a, sec_b]
    assert all(a.category == "security" for a in result)

    assert registry.get_by_category("performance") == [perf_a]
    assert registry.get_by_category("documentation") == []

    # Removing the last matching action yields an empty list
    del registry._actions["perf-a"]
    assert registry.get_by_category("performance") == []

    # Category comparison is strict equality: a non-matching category is excluded
    registry._actions["sec-c"] = SimpleNamespace(
        category="documentation", action_id="sec-c"
    )
    result = registry.get_by_category("security")
    assert result == [sec_a, sec_b]
    assert all(a.category == "security" for a in result)


# ID: 87c088bc-5c11-46de-81e9-6fd41c74a716
def test_list_all():
    registry = ActionRegistry()

    # Empty registry returns an empty list
    assert registry.list_all() == []
    assert isinstance(registry.list_all(), list)

    # Populate internal actions mapping directly
    action_a = object()
    action_b = object()
    registry._actions["a"] = action_a
    registry._actions["b"] = action_b

    result = registry.list_all()
    assert isinstance(result, list)
    assert result == [action_a, action_b]
    assert len(result) == 2

    # Returned list must be a new copy, not the internal storage
    result.append(object())
    assert len(result) == 3
    assert len(registry.list_all()) == 2

    # The internal dict itself is untouched by mutating the returned list
    assert set(registry._actions.keys()) == {"a", "b"}
    assert registry.list_all() == [action_a, action_b]


# ID: 71e133cb-e0b8-433d-b07e-780d8e7c77fe
def test_ActionRegistry_apply_risk_config():
    registry = ActionRegistry()
    action_a = MagicMock()
    action_a.impact_level = None
    action_a.artifact_type = ()
    action_b = MagicMock()
    action_b.impact_level = None
    action_b.artifact_type = ()
    registry._actions = {"ACT_A": action_a, "ACT_B": action_b}

    with (
        patch(
            "shared.infrastructure.intent.action_risk._extract_impact_level",
            side_effect=lambda action_id, raw: (
                raw if isinstance(raw, str) else raw["impact_level"]
            ),
        ),
        patch(
            "shared.infrastructure.intent.action_risk._extract_artifact_types",
            side_effect=lambda raw: (
                () if isinstance(raw, str) else tuple(raw.get("artifact_types", []))
            ),
        ),
    ):
        # Failure case: missing action_id from mapping raises ConstitutionalError
        with pytest.raises(ConstitutionalError) as exc_info:
            registry.apply_risk_config({"ACT_A": "high"})
        message = str(exc_info.value)
        assert "ACT_B" in message
        assert "missing impact_level" in message

        # Normal case: both flat-string and dict formats are applied
        registry.apply_risk_config(
            {
                "ACT_A": "high",
                "ACT_B": {"impact_level": "medium", "artifact_types": ["code"]},
            }
        )

    assert action_a.impact_level == "high"
    assert action_a.artifact_type == ()
    assert action_b.impact_level == "medium"
    assert action_b.artifact_type == ("code",)


from body.atomic.registry import register_action


# ID: 9defb5cf-5f1d-4b49-b52a-c8a9c6e4d44d
def test_register_action():
    import body.atomic.registry as registry_mod

    # --- Normal case: valid async action gets registered, func returned ---
    # ID: 4352c8f9-0d2e-4a3a-b0f8-3bc6254bf8ca
    async def good_action(ctx=None):
        return None

    registry_mock = MagicMock()
    logger_mock = MagicMock()

    with (
        patch.object(registry_mod, "action_registry", registry_mock),
        patch.object(registry_mod, "logger", logger_mock),
        patch.object(
            registry_mod, "_validate_action_signature", return_value=None
        ) as validate_mock,
        patch.object(
            registry_mod, "ActionDefinition", wraps=registry_mod.ActionDefinition
        ) as defn_cls,
    ):
        decorator = register_action(
            action_id="act.one",
            description="does a thing",
            category="read",
            policies=["p1"],
            requires_db=True,
            requires_vectors=True,
            remediates=None,
            runs_candidate_code=True,
        )

        returned = decorator(good_action)

        # The original function is returned unchanged
        assert returned is good_action

        # Signature validation was performed exactly once on the function
        assert validate_mock.call_count == 1
        assert validate_mock.call_args[0][0] is good_action

        # ActionDefinition constructed with expected fields (remediates None -> [])
        assert defn_cls.call_count == 1
        kwargs = defn_cls.call_args.kwargs
        assert kwargs["action_id"] == "act.one"
        assert kwargs["description"] == "does a thing"
        assert kwargs["category"] == "read"
        assert kwargs["policies"] == ["p1"]
        assert kwargs["executor"] is good_action
        assert kwargs["requires_db"] is True
        assert kwargs["requires_vectors"] is True
        assert kwargs["remediates"] == []
        assert kwargs["runs_candidate_code"] is True

        # Registry received the definition
        assert registry_mock.register.call_count == 1
        registered = registry_mock.register.call_args[0][0]
        assert registered.action_id == "act.one"

        # Debug log emitted with the action id
        assert logger_mock.debug.call_count == 1

    # --- remediates list is passed through when provided ---
    # ID: df981bec-1dc6-45b0-ace8-dc06eacc650d
    async def good_action_two(ctx=None):
        return None

    registry_mock2 = MagicMock()
    logger_mock2 = MagicMock()

    with (
        patch.object(registry_mod, "action_registry", registry_mock2),
        patch.object(registry_mod, "logger", logger_mock2),
        patch.object(registry_mod, "_validate_action_signature", return_value=None),
        patch.object(
            registry_mod, "ActionDefinition", wraps=registry_mod.ActionDefinition
        ) as defn_cls2,
    ):
        decorator2 = register_action(
            action_id="act.two",
            description="fixes things",
            category="write",
            policies=["p2"],
            remediates=["purity.stable_id_anchor", "linkage.assign_ids"],
        )
        decorator2(good_action_two)

        kwargs2 = defn_cls2.call_args.kwargs
        assert kwargs2["remediates"] == [
            "purity.stable_id_anchor",
            "linkage.assign_ids",
        ]
        assert kwargs2["requires_db"] is False
        assert kwargs2["requires_vectors"] is False
        assert kwargs2["runs_candidate_code"] is False
        assert registry_mock2.register.call_count == 1

    # --- Failure case: validation raising TypeError is wrapped with action id ---
    # ID: 0c966832-8dd9-42b5-959d-8970d4197689
    def bad_func():
        return None  # not async, but validation is mocked to fail

    registry_mock3 = MagicMock()
    logger_mock3 = MagicMock()

    # ID: 6ae8d4a1-ef30-44b3-bcbe-52d90d0b0b48
    def failing_validate(fn):
        raise TypeError("must be async")

    with (
        patch.object(registry_mod, "action_registry", registry_mock3),
        patch.object(registry_mod, "logger", logger_mock3),
        patch.object(
            registry_mod, "_validate_action_signature", side_effect=failing_validate
        ),
    ):
        decorator3 = register_action(
            action_id="act.bad",
            description="bad one",
            category="read",
            policies=[],
        )

        with pytest.raises(TypeError) as excinfo:
            decorator3(bad_func)

        msg = str(excinfo.value)
        assert "Cannot register action 'act.bad'" in msg
        assert "must be async" in msg

        # Registration never happened on validation failure
        assert registry_mock3.register.call_count == 0
        assert logger_mock3.debug.call_count == 0
