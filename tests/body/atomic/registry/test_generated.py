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
