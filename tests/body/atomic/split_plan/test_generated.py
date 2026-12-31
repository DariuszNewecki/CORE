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
