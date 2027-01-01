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
