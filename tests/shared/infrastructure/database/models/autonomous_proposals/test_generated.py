from __future__ import annotations

from shared.infrastructure.database.models.autonomous_proposals import (
    AutonomousProposal,
)


# ID: 5e5ac8b7-8cc0-4848-b607-b83c8cb37487
def test_AutonomousProposal():
    proposal = AutonomousProposal(
        proposal_id="prop-001",
        goal="Format repository code",
        actions=[{"action_id": "fix.format", "parameters": {}, "order": 0}],
        scope={"files": [], "modules": [], "symbols": [], "policies": []},
        risk={
            "overall_risk": "safe",
            "action_risks": {},
            "risk_factors": [],
            "mitigation": [],
        },
        created_by="autonomous",
        validation_checks=[],
        validation_results={},
        execution_results={},
        constitutional_constraints={},
        approval_required=False,
        version=0,
    )

    assert proposal.proposal_id == "prop-001"
    assert proposal.goal == "Format repository code"
    assert proposal.actions == [
        {"action_id": "fix.format", "parameters": {}, "order": 0}
    ]
    assert proposal.scope == {"files": [], "modules": [], "symbols": [], "policies": []}
    assert proposal.risk["overall_risk"] == "safe"
    assert proposal.created_by == "autonomous"
    assert proposal.validation_checks == []
    assert proposal.validation_results == {}
    assert proposal.execution_results == {}
    assert proposal.constitutional_constraints == {}
    assert proposal.approval_required is False
    assert proposal.version == 0
    assert proposal.approval_authority is None
