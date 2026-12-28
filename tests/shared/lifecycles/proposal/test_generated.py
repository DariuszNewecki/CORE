from __future__ import annotations

from shared.lifecycles.proposal import ProposalStatus


# ID: 1ead1a54-d98f-411a-b08a-71142c835104
def test_ProposalStatus():
    assert ProposalStatus.PENDING.value == "pending"
    assert ProposalStatus.APPROVED.value == "approved"
    assert ProposalStatus.EXECUTING.value == "executing"
    assert ProposalStatus.FINALIZING.value == "finalizing"
    assert ProposalStatus.COMPLETED.value == "completed"
    assert ProposalStatus.FAILED.value == "failed"
    assert ProposalStatus.REJECTED.value == "rejected"

    assert ProposalStatus("pending") is ProposalStatus.PENDING
    assert isinstance(ProposalStatus.PENDING, str)
    assert {s.name for s in ProposalStatus} == {
        "PENDING",
        "APPROVED",
        "EXECUTING",
        "FINALIZING",
        "COMPLETED",
        "FAILED",
        "REJECTED",
    }
