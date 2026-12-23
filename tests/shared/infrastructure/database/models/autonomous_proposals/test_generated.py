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


from shared.infrastructure.database.models.autonomous_proposals import (
    ProposalConsequence,
)


# ID: 7b1ff4b5-c7a3-4811-9119-05dc8cfdf781
def test_ProposalConsequence():
    """Verify the ProposalConsequence ORM model metadata is configured correctly."""
    assert ProposalConsequence.__tablename__ == "proposal_consequences"
    assert ProposalConsequence.__table_args__ == ({"schema": "core"},)

    table = ProposalConsequence.__table__
    assert table.schema == "core"
    assert "proposal_id" in table.columns
    assert "recorded_at" in table.columns
    assert "pre_execution_sha" in table.columns
    assert "post_execution_sha" in table.columns
    assert "files_changed" in table.columns
    assert "findings_resolved" in table.columns
    assert "authorized_by_rules" in table.columns
    assert "declared_production" in table.columns

    # proposal_id is the primary key
    proposal_id_col = table.columns["proposal_id"]
    assert proposal_id_col.primary_key is True

    # recorded_at and JSONB columns are NOT NULL
    for col_name in (
        "recorded_at",
        "files_changed",
        "findings_resolved",
        "authorized_by_rules",
        "declared_production",
    ):
        assert table.columns[col_name].nullable is False

    # nullable SHA columns
    assert table.columns["pre_execution_sha"].nullable is True
    assert table.columns["post_execution_sha"].nullable is True

    # JSONB server defaults are empty arrays
    for col_name in (
        "files_changed",
        "findings_resolved",
        "authorized_by_rules",
        "declared_production",
    ):
        assert table.columns[col_name].server_default is not None
        assert str(table.columns[col_name].server_default.arg) == "[]"

    # Self-referential constructor allows building an instance without DB I/O
    instance = ProposalConsequence(
        proposal_id="prop-123",
        files_changed=["src/a.py"],
        findings_resolved=["F-1"],
        authorized_by_rules=["rule-1"],
        declared_production=["svc-x"],
    )
    assert instance.proposal_id == "prop-123"
    assert instance.files_changed == ["src/a.py"]
    assert instance.findings_resolved == ["F-1"]
    assert instance.authorized_by_rules == ["rule-1"]
    assert instance.declared_production == ["svc-x"]
