# src/will/autonomy/proposal_mapper.py

"""
Proposal Mapper - Domain/Database Model Conversion

CONSTITUTIONAL ALIGNMENT:
- Single Responsibility: Convert between Proposal and AutonomousProposal
- Stateless utility class
- No database access

Extracted from ProposalRepository to separate data transformation concerns.
"""

from __future__ import annotations

from typing import Any

from shared.workers.blackboard_publisher import _sanitize_payload
from will.autonomy.proposal import Proposal


# ID: 892f687e-d67f-40ae-a688-5f81adc64352
class ProposalMapper:
    """Converts between Proposal domain model and AutonomousProposal database model."""

    @staticmethod
    # ID: 254effef-2065-48a9-b29b-f3a1970aeb85
    def to_db_model(proposal: Proposal, db_class: type) -> Any:
        """
        Convert domain Proposal to database AutonomousProposal.

        Args:
            proposal: Domain model
            db_class: AutonomousProposal class (passed to avoid import)

        Returns:
            Database model instance
        """
        return db_class(
            proposal_id=proposal.proposal_id,
            goal=proposal.goal,
            status=proposal.status.value,
            actions=[
                {
                    "action_id": a.action_id,
                    "flow_id": a.flow_id,
                    "parameters": a.parameters,
                    "order": a.order,
                }
                for a in proposal.actions
            ],
            scope={
                "files": proposal.scope.files,
                "modules": proposal.scope.modules,
                "symbols": proposal.scope.symbols,
                "policies": proposal.scope.policies,
            },
            risk=(
                {
                    "overall_risk": proposal.risk.overall_risk,
                    "action_risks": proposal.risk.action_risks,
                    "risk_factors": proposal.risk.risk_factors,
                    "mitigation": proposal.risk.mitigation,
                }
                if proposal.risk
                else None
            ),
            created_at=proposal.created_at,
            created_by=proposal.created_by,
            # ADR-032+/#274 (#291): every JSONB write on this path runs
            # through _sanitize_payload — the parent fix 830cc798 covered
            # only execution_results; validation_checks / validation_results
            # / constitutional_constraints carry the same SQL_ASCII risk
            # because audit messages routinely contain em-dashes.
            validation_checks=_sanitize_payload(proposal.validation_checks),
            validation_results=_sanitize_payload(proposal.validation_results),
            execution_started_at=proposal.execution_started_at,
            execution_completed_at=proposal.execution_completed_at,
            execution_results=_sanitize_payload(proposal.execution_results),
            constitutional_constraints=_sanitize_payload(
                proposal.constraints_for_storage()
            ),
            approval_required=proposal.approval_required,
            approved_by=proposal.approved_by,
            approved_at=proposal.approved_at,
            approval_authority=proposal.approval_authority,
            failure_reason=proposal.failure_reason,
        )

    @staticmethod
    # ID: e997a6e0-0a79-4cc9-aabf-04d39c8639b7
    def from_db_model(db_proposal: Any) -> Proposal:
        """
        Convert database AutonomousProposal to domain Proposal.

        Args:
            db_proposal: Database model instance

        Returns:
            Domain model
        """
        data = {
            "proposal_id": db_proposal.proposal_id,
            "goal": db_proposal.goal,
            "actions": db_proposal.actions,
            "scope": db_proposal.scope,
            "risk": db_proposal.risk,
            "status": db_proposal.status,
            "created_at": db_proposal.created_at.isoformat(),
            "created_by": db_proposal.created_by,
            "validation_checks": db_proposal.validation_checks,
            "validation_results": db_proposal.validation_results,
            "execution_started_at": (
                db_proposal.execution_started_at.isoformat()
                if db_proposal.execution_started_at
                else None
            ),
            "execution_completed_at": (
                db_proposal.execution_completed_at.isoformat()
                if db_proposal.execution_completed_at
                else None
            ),
            "execution_results": db_proposal.execution_results,
            "constitutional_constraints": db_proposal.constitutional_constraints,
            "approval_required": db_proposal.approval_required,
            "approved_by": db_proposal.approved_by,
            "approved_at": (
                db_proposal.approved_at.isoformat() if db_proposal.approved_at else None
            ),
            "approval_authority": db_proposal.approval_authority,
            "failure_reason": db_proposal.failure_reason,
        }
        return Proposal.from_dict(data)
