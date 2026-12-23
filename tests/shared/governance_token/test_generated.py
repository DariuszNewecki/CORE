from __future__ import annotations

import pytest

from shared.governance_token import GovernanceBypassError


# ID: 2d0b4a49-27ba-4625-984b-25a72ef75ee2
def test_GovernanceBypassError():
    with pytest.raises(GovernanceBypassError, match="bypass"):
        raise GovernanceBypassError("atomic action bypassed the Executor")
