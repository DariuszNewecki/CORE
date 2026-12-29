from __future__ import annotations

import pytest

from shared.infrastructure.intent.errors import GovernanceError


# ID: fb853ce0-b51e-4533-a558-acad2ad415b6
def test_GovernanceError():
    err = GovernanceError("intent violates structural rules")
    assert isinstance(err, RuntimeError)
    assert str(err) == "intent violates structural rules"
    with pytest.raises(GovernanceError):
        raise GovernanceError("constitutional violation")
