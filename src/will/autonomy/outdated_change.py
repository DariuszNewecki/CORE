# src/will/autonomy/outdated_change.py

"""A submitted change that another commit has overtaken (ADR-154 D2, #1648).

Such a change runs only on the exact commit it was checked against. This module
says so in the user's words, before an approval and after a failed execution,
with what to do next. It decides nothing: ``assisted.apply_diff`` enforces the
rule, and nothing here rebases, resubmits or approves again.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from typing import Any

from shared.infrastructure.bootstrap_registry import BootstrapRegistry
from shared.infrastructure.git_service import GitService
from shared.logger import getLogger
from will.autonomy.proposal import Proposal, ProposalStatus
from will.autonomy.proposal_repository import BASE_SHA_PARAMETER
from will.autonomy.proposal_service import ProposalService


logger = getLogger(__name__)

# How long the plain `proposals list` keeps naming an approved change that
# failed this way. As long as a pending proposal lives.
_NAMED_FOR = timedelta(hours=72)


# ID: 5c1e8f3a-d27b-4960-8a14-b3f07e6d92c5
def outdated_message(validated_sha: str, current_sha: str) -> str:
    """Why the change cannot run any more, and what to do next."""
    return (
        "This change can no longer run: it was checked on commit "
        f"{validated_sha[:8]}, and another commit landed since (now at "
        f"{current_sha[:8]}). What to do next: have the change checked again on "
        "the current code and submitted as a new proposal, then approve that one."
    )


# ID: e90b47d6-3f58-4c12-9d7e-62a8c5b1f043
def failed_outdated(results: dict[str, Any] | None) -> str | None:
    """The message when an execution failed for this reason, else None."""
    for outcome in (results or {}).values():
        data = outcome.get("data") if isinstance(outcome, dict) else None
        if not isinstance(data, dict) or outcome.get("ok"):
            continue
        validated, executing = data.get(BASE_SHA_PARAMETER), data.get("executing_sha")
        if validated and executing and validated != executing:
            return outdated_message(validated, executing)
    return None


# ID: 71d4a2be-08c6-4f9b-b5e3-9c60f8a7d312
def proposal_notice(proposal: Proposal) -> str | None:
    """What the user must know about *proposal*: it can no longer run, or it
    failed for that reason. None otherwise, or when git cannot tell."""
    if proposal.status is ProposalStatus.FAILED:
        return failed_outdated(proposal.execution_results)
    if proposal.status not in (ProposalStatus.PENDING, ProposalStatus.APPROVED):
        return None
    checked_on = {
        sha for a in proposal.actions if (sha := a.parameters.get(BASE_SHA_PARAMETER))
    }
    if not checked_on:
        return None
    try:
        current = GitService(BootstrapRegistry.get_repo_path()).get_current_commit()
    except Exception as exc:
        logger.warning("could not compare a proposal with the current commit: %s", exc)
        return None
    outdated = sorted(checked_on - {current})
    return outdated_message(outdated[0], current) if outdated else None


# ID: b83f60c9-5a1d-47e2-8f94-d1e7c2096ab8
def list_notices(
    proposals: Iterable[Proposal], *, now: datetime | None = None
) -> list[str]:
    """One line per listed proposal that needs one; an old failure is left out."""
    oldest = (now or datetime.now(UTC)) - _NAMED_FOR
    lines = []
    for p in proposals:
        done = p.execution_completed_at
        if p.status is ProposalStatus.FAILED and (done is None or done < oldest):
            continue
        if notice := proposal_notice(p):
            state = (
                "approved, but NOT carried out"
                if p.status is ProposalStatus.FAILED
                else p.status.value
            )
            lines.append(f"{p.proposal_id} ({p.goal[:50]}), {state}. {notice}")
    return lines


# ID: 2ad95c70-e6b4-4138-a0f2-57c8d3e19b6f
async def recently_failed(service: ProposalService) -> list[Proposal]:
    """Submitted changes that failed lately, for the plain list to name."""
    return await service.submitted_changes_failed_since(datetime.now(UTC) - _NAMED_FOR)


__all__ = [
    "failed_outdated",
    "list_notices",
    "outdated_message",
    "proposal_notice",
    "recently_failed",
]
