# src/will/autonomy/proposal_factory.py
"""
Shared human-gated PENDING proposal construction (ADR-154 D1/D3).

The governed shape a `ValidatedRemediationCandidate` becomes is identical
regardless of which lane produced the candidate: `assisted.apply_diff`
carrying the exact validated patch, `approval_required=True` (ADR-109 D3 —
no lane may auto-approve an unmapped/judgment-dependent change), and the
candidate's own recorded evidence (validation_checks/results, finding_ids,
rule_ids, candidate_id, candidate_created_at) — never a caller-asserted
substitute. Extracted so the external-assisted lane (`LaneService
.propose_validated_diff`) and the ceremony lane (ADR-154 D3) cannot drift
into two different proposal shapes for what is constitutionally the same
form. Callers differ only in `goal`, `created_by`, and the lineage marker
threaded through `extra_constraints` (see `proposal_lineage.py`) — nothing
else about the proposal itself should differ by lane.
"""

from __future__ import annotations

from typing import Any

from shared.models.validated_remediation_candidate import (
    ValidatedRemediationCandidate,
)
from will.autonomy.proposal import (
    Proposal,
    ProposalAction,
    ProposalProvenance,
    ProposalScope,
    ProposalStatus,
)


def _check_notes(
    candidate: ValidatedRemediationCandidate,
) -> dict[str, str]:
    """How the change was checked, kept on the proposal.

    ``isolation_note`` (how its code ran) and ``tests_note`` (files no test
    covers) are what ``Proposal.compute_risk`` puts in front of the approver; ``isolation`` is what ``assisted.apply_diff`` checks again.
    """
    record = {
        "isolation": candidate.isolation,
        "isolation_note": candidate.isolation_note,
        "tests_note": candidate.tests_note,
    }
    return {key: value for key, value in record.items() if value}


# ID: 52201a7d-9380-484f-91b3-9afdec2c9c33
def build_assisted_lane_proposal(
    candidate: ValidatedRemediationCandidate,
    *,
    goal: str,
    created_by: str,
    producer: str,
    extra_constraints: dict[str, Any] | None = None,
) -> Proposal:
    """Build the ADR-109 human-gated proposal for a validated candidate.

    Created directly in PENDING (#885) — the state the approval queue lists.

    *extra_constraints* is merged into `constitutional_constraints` after
    the candidate's own evidence fields — a lane's lineage marker (e.g.
    ``{"assisted_lane": True}`` or ``{"proposal_origin": "ceremony"}``)
    must never be able to shadow or override the candidate's recorded
    finding_ids/rules/candidate_id/patch_digest/validated_base_sha, so
    callers should not attempt to pass those keys in *extra_constraints*.
    """
    constraints: dict[str, Any] = {
        "finding_ids": candidate.finding_ids,
        "rules": candidate.rule_ids,
        "candidate_id": candidate.candidate_id,
        "patch_digest": candidate.patch_digest,
        "validated_base_sha": candidate.validated_base_sha,
        "candidate_created_at": candidate.created_at.isoformat(),
        **_check_notes(candidate),
    }
    constraints.update(extra_constraints or {})

    # ADR-168 Amendment 2026-10-10 A2: both lanes this factory serves work a
    # finding CORE raised, so CORE owns the problem; the producer is whoever
    # wrote the patch.
    provenance = ProposalProvenance(
        anchor_kind="finding",
        anchor_refs=list(candidate.finding_ids),
        problem_owner="core",
        producer=producer,
    )
    problems = provenance.problems()
    if problems:
        raise ValueError("; ".join(problems))

    proposal = Proposal(
        goal=goal,
        actions=[
            ProposalAction(
                action_id="assisted.apply_diff",
                parameters={
                    "patch": candidate.patch,
                    "patch_digest": candidate.patch_digest,
                    "validated_base_sha": candidate.validated_base_sha,
                    "write": True,
                },
                order=0,
            )
        ],
        scope=ProposalScope(files=list(candidate.production_set)),
        status=ProposalStatus.PENDING,
        created_by=created_by,
        validation_checks=candidate.validation_checks,
        validation_results=candidate.validation_results,
        # ADR-109 D3 — mandatory for every lane this factory serves; neither
        # lane qualifies for Lane 1's deterministic-mapping safe_auto_approval.
        approval_required=True,
        constitutional_constraints=constraints,
        provenance=provenance,
    )
    if candidate.isolation_note or candidate.tests_note:
        # The approval view prints the risk factors, so the remarks go there;
        # approval stays required whatever the computed risk is.
        proposal.compute_risk()
        proposal.approval_required = True
    return proposal


# ID: e0da2f2f-6a53-47a7-96ac-ceae2ee8806c
def build_general_proposal(
    candidate: ValidatedRemediationCandidate,
    *,
    goal: str,
    created_by: str,
    provenance: ProposalProvenance,
    step_zero: dict[str, Any],
    tests_note: str | None = None,
) -> Proposal:
    """The human-gated proposal for a change not born from a finding.

    ADR-168 Amendment 2026-10-10 A2/A3: same governed shape as the finding
    lanes — ``assisted.apply_diff`` with the exact validated patch, its
    digest and base SHA, approval always required (A7: never auto-approved)
    — anchored by *provenance* instead of finding ids, carrying the step-0
    report (R4) for the approver. *tests_note* is shown to the approver like the
    candidate's own.
    """
    if candidate.finding_ids:
        raise ValueError("A general proposal carries no finding ids.")
    problems = provenance.problems()
    if problems:
        raise ValueError("; ".join(problems))
    return Proposal(
        goal=goal,
        actions=[
            ProposalAction(
                action_id="assisted.apply_diff",
                parameters={
                    "patch": candidate.patch,
                    "patch_digest": candidate.patch_digest,
                    "validated_base_sha": candidate.validated_base_sha,
                    "write": True,
                },
                order=0,
            )
        ],
        scope=ProposalScope(files=list(candidate.production_set)),
        status=ProposalStatus.PENDING,
        created_by=created_by,
        validation_checks=candidate.validation_checks,
        validation_results=candidate.validation_results,
        approval_required=True,
        constitutional_constraints={
            "candidate_id": candidate.candidate_id,
            "patch_digest": candidate.patch_digest,
            "validated_base_sha": candidate.validated_base_sha,
            "candidate_created_at": candidate.created_at.isoformat(),
            **_check_notes(candidate),
            **({"tests_note": tests_note} if tests_note else {}),
            "step_zero": step_zero,
        },
        provenance=provenance,
    )
