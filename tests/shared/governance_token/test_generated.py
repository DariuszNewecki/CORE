from __future__ import annotations

import pytest

from shared.governance_token import GovernanceBypassError


# ID: 2d0b4a49-27ba-4625-984b-25a72ef75ee2
def test_GovernanceBypassError():
    with pytest.raises(GovernanceBypassError, match="bypass"):
        raise GovernanceBypassError("atomic action bypassed the Executor")


from shared.governance_token import _executor_token, authorize_execution


# ID: 68ac204f-4ccd-4a7f-a44f-d45aeda1e636
def test_authorize_execution():
    assert _executor_token.get() is None
    with authorize_execution("action-123"):
        assert _executor_token.get() == "action-123"
    # Token is reset after exiting the context manager
    assert _executor_token.get() is None


from shared.governance_token import current_capability


# ID: 9685b1bc-e4a5-4eb3-81db-926e7a5baf74
def test_current_capability():
    assert current_capability() is None


from shared.governance_token import _approval_authority, approval_scope


# ID: cf41e483-a5a0-49bf-aa0e-e8fec390c9e4
def test_approval_scope():
    assert _approval_authority.get() is None

    with approval_scope("safe-auto-approval"):
        assert _approval_authority.get() == "safe-auto-approval"

    assert _approval_authority.get() is None

    with approval_scope(None):
        assert _approval_authority.get() is None

    with approval_scope("governor"):
        assert _approval_authority.get() == "governor"

    assert _approval_authority.get() is None


from shared.governance_token import current_approval_authority


# ID: 568fddf6-1cde-4850-a13d-085c91f3935f
def test_current_approval_authority():
    assert current_approval_authority() is None


from shared.governance_token import verify_authorization


# ID: 12a36900-8aa7-4624-b5a2-ce73f430b39f
def test_verify_authorization():
    # Root authority exemption: action.execute is exempt and returns without raising
    assert verify_authorization("action.execute") is None
