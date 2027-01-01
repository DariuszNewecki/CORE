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
