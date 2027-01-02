# src/body/services/blackboard_service/blackboard_proposal_service.py
# blackboard_proposal_service.py
"""Proposal-lifecycle methods that implement the finding↔proposal contract per CORE-Finding.md §7/§7a"""

from __future__ import annotations

from typing import Any

from sqlalchemy import text

from body.services.governor_inbox import LANE_WORK
from shared.logger import getLogger


logger = getLogger(__name__)

CORE_ROLE = "facade"  # ADR-095 D3


# ID: f83444e2-fae1-46f0-a704-d592d62a116e
class BlackboardProposalService:
    # ID: 7f2a3c51-b9d0-48e4-9d2b-4a6f1e8c0b52
    async def defer_entries_to_proposal(
        self, entry_ids: list[str], proposal_id: str
    ) -> int:
        """
        Transition findings to 'deferred_to_proposal' terminal status and
        write the proposal_id into each finding's payload.

        Implements CORE-Finding.md §7 row 4:
          > The rule has an active RemediationMap entry. A Proposal has been
          > created. The `proposal_id` field in the payload MUST be set to
          > the created Proposal's ID.

        Only transitions entries currently in 'open' or 'claimed' — matches
        the predicate used by resolve_entries. Entries in any other status
        are left untouched and not counted.

        Sets resolved_at because 'deferred_to_proposal' is terminal per
        the blackboard_entry_status enum declaration in
        .intent/META/enums.json.

        Payload merge uses the 'payload = payload || jsonb_build_object(...)'
        idiom already established elsewhere in this service. If an earlier
        proposal_id was written (e.g. in unusual retry flows), this call
        overwrites it with the current value — last-writer-wins, which
        matches the semantic "this finding is now linked to THIS proposal."

        Returns the count of rows actually updated.

        Covers:
          - ProposalPipelineShopManager._redrive_undeferred_findings (#764).
            No longer the mapped lane's happy path: since #886 that lane
            defers inside the Body-owned submission transaction
            (proposal_submission_service.submit_mapped_proposal), with an
            ownership-checked predicate — not this unguarded one.
        """
        if not entry_ids:
            return 0

        from body.services.service_registry import ServiceRegistry

        deferred_count = 0
        async with ServiceRegistry.session() as session:
            async with session.begin():
                for entry_id in entry_ids:
                    result = await session.execute(
                        text(
                            """
                            UPDATE core.blackboard_entries
                            SET status = 'deferred_to_proposal',
                                resolved_at = now(),
                                updated_at = now(),
                                payload = payload || jsonb_build_object(
                                    'proposal_id', cast(:proposal_id as text)
                                )
                            WHERE id = cast(:entry_id as uuid)
                              AND status IN ('open', 'claimed')
                            """
                        ),
                        {"entry_id": entry_id, "proposal_id": proposal_id},
                    )
                    deferred_count += result.rowcount
        return deferred_count

    # ID: 6b658019-7399-466b-bfc9-642f144cc03a
    async def claim_delegated_finding(self, entry_id: str, agent: str) -> int:
        """Mark a delegated finding as being worked by an external agent (ADR-109 §2).

        Claiming is a sub-state of 'delegated', not a status transition: the
        finding stays at ``indeterminate+human`` (still in the governor inbox /
        lane queue per the D4 lifecycle — ``indeterminate+human`` → agent claims
        and submits → ``deferred_to_proposal``), so the queue predicate is
        unchanged. We only stamp ``lane_claimed_by`` / ``lane_claimed_at`` into
        the payload so the work is visibly in-progress rather than parked.

        ``claimed_by`` (the column) is deliberately untouched: it is a worker
        UUID for the autonomous claim machinery, whereas an external agent
        identity is a free-form string that belongs in the payload. Last-writer
        -wins — re-claiming overwrites the prior agent stamp.

        Returns the count of rows updated (0 if the finding is not a live lane
        item).
        """
        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            async with session.begin():
                result = await session.execute(
                    text(
                        f"""
                        UPDATE core.blackboard_entries
                        SET updated_at = now(),
                            payload = payload || jsonb_build_object(
                                'lane_claimed_by', cast(:agent as text),
                                'lane_claimed_at', cast(now() as text)
                            )
                        WHERE {LANE_WORK}
                          AND id = cast(:entry_id as uuid)
                        """
                    ),
                    {"entry_id": entry_id, "agent": agent},
                )
                return result.rowcount

    # ID: d4f68a3e-5138-4e99-8b4b-7e9d2e43c415
    async def revive_delegated_findings_for_rejected_proposal(
        self, proposal_id: str, reason: str
    ) -> dict[str, Any] | None:
        """Revive an assisted-lane finding when its proposal is rejected (ADR-109 D4).

        The assisted-lane analogue of ``revive_findings_for_failed_proposal``.
        That method's predicate requires ``resolution_mechanism='reaudit'`` and
        lands findings in ``awaiting_reaudit`` for machine re-adjudication — the
        autonomous-loop contract. A delegated finding carries
        ``resolution_mechanism='human'``, so the generic path would match zero
        rows and strand it at ``deferred_to_proposal`` forever.

        ADR-109 D4 is explicit: rejecting the agent's *diff* does not rescind the
        *delegation*. The finding returns straight to the lane queue
        (``indeterminate+human``) for another attempt — it does NOT round-trip
        through machine re-checking. We flip status back to 'indeterminate',
        keep ``resolution_mechanism='human'``, clear any claim, and re-stamp
        ``resolved_at`` so the row matches a freshly-delegated finding (the
        governor-inbox predicate is status='indeterminate' AND
        resolution_mechanism='human'). ``payload.proposal_id`` is left as-is; the
        next deferral to a proposal overwrites it (last-writer-wins) if the
        finding is proposed again.

        "Clear any claim" means both claim surfaces: the worker
        ``claimed_by``/``claimed_at`` columns (unused on this lane, cleared for
        symmetry with the autonomous revival path) AND
        ``payload.lane_claimed_by``/``payload.lane_claimed_at`` — the marker
        ``claim_delegated_finding`` stamps when an external agent starts
        working the item (ADR-109 §2). A prior implementation cleared only the
        columns; a rejected item could return to the lane queue still showing
        the old agent's claim in its payload. Both are removed here.

        Returns None if nothing matched (the proposal was not an assisted-lane
        proposal, or its finding already moved on); otherwise a dict with
        ``proposal_id``, ``reason``, ``revived_count``, ``revived_finding_ids``,
        ``revived_subjects``.
        """
        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            async with session.begin():
                update_result = await session.execute(
                    text(
                        """
                        UPDATE core.blackboard_entries
                        SET status = 'indeterminate',
                            resolution_mechanism = 'human',  -- ADR-091 D2-A1: indeterminate is governor-closed; co-assign at the mutation site, not only in the filter guard below
                            claimed_by = NULL,
                            claimed_at = NULL,
                            resolved_at = now(),
                            updated_at = now(),
                            payload = (payload - 'lane_claimed_by' - 'lane_claimed_at')
                        WHERE entry_type = 'finding'
                          AND resolution_mechanism = 'human'
                          AND status = 'deferred_to_proposal'
                          AND payload->>'proposal_id' = :proposal_id
                        RETURNING id, subject
                        """
                    ),
                    {"proposal_id": proposal_id},
                )
                rows = update_result.fetchall()

        if not rows:
            return None
        return {
            "proposal_id": proposal_id,
            "reason": reason,
            "revived_count": len(rows),
            "revived_finding_ids": [str(row[0]) for row in rows],
            "revived_subjects": [str(row[1]) for row in rows],
        }

    # ID: 6197b964-0be4-4e3d-bca0-039ef88fb22e
    async def revive_delegated_findings_for_failed_proposal(
        self, proposal_id: str, failure_reason: str
    ) -> dict[str, Any] | None:
        """Revive an assisted-lane finding when its proposal fails at
        EXECUTION time (governor decision, 2026-08-23).

        Distinct from ``revive_delegated_findings_for_rejected_proposal``:
        that method represents an explicit governor rejection of the
        candidate diff — a human decision. This one represents an already-
        approved candidate failing to execute (``assisted.apply_diff``
        itself failed, or a later step in the proposal failed) — a
        different lifecycle event that happens to land at the same
        ``indeterminate+human`` state. They are kept as separate functions
        deliberately: reusing the rejection path for execution failure
        would conflate "a human said no" with "the machine could not do
        it," which the finding's audit trail should not blur.

        The delegation is preserved (this is not an autonomous-loop
        finding; a human explicitly asked an agent to work it, and that
        request stands). The agent's WORK CLAIM is not preserved — an agent
        that claimed this finding and submitted a diff that then failed to
        execute should not still appear to be actively working it, so
        ``payload.lane_claimed_by``/``payload.lane_claimed_at`` (the
        markers ``claim_delegated_finding`` stamps, ADR-109 §2) are
        removed. Distinct from the worker ``claimed_by``/``claimed_at``
        columns, also cleared here but irrelevant to this lane in practice
        (no autonomous worker ever claims a delegated finding).

        Deliberately does NOT accept a ``remediation_cap_n`` — this is NOT
        the autonomous reaudit/circuit-breaker lane. Per the governor
        decision, assisted-lane execution failure never enters
        remediation-cap/abandon handling; the delegation simply survives
        for another attempt, with the failure recorded as durable evidence
        by the caller's own revival report (same shape as the autonomous
        path — see ``revive_findings_for_failed_proposal``).

        Returns None if nothing matched; otherwise a dict with
        ``proposal_id``, ``failure_reason``, ``revived_count``,
        ``revived_finding_ids``, ``revived_subjects`` — the same key shape
        as ``revive_findings_for_failed_proposal`` so a caller can post an
        identical revival report regardless of which lane the proposal
        belonged to.
        """
        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            async with session.begin():
                update_result = await session.execute(
                    text(
                        """
                        UPDATE core.blackboard_entries
                        SET status = 'indeterminate',
                            resolution_mechanism = 'human',
                            claimed_by = NULL,
                            claimed_at = NULL,
                            resolved_at = now(),
                            updated_at = now(),
                            payload = (payload - 'lane_claimed_by' - 'lane_claimed_at')
                        WHERE entry_type = 'finding'
                          AND resolution_mechanism = 'human'
                          AND status = 'deferred_to_proposal'
                          AND payload->>'proposal_id' = :proposal_id
                        RETURNING id, subject
                        """
                    ),
                    {"proposal_id": proposal_id},
                )
                rows = update_result.fetchall()

        if not rows:
            return None
        return {
            "proposal_id": proposal_id,
            "failure_reason": failure_reason,
            "revived_count": len(rows),
            "revived_finding_ids": [str(row[0]) for row in rows],
            "revived_subjects": [str(row[1]) for row in rows],
        }

    # ID: a9f008d0-8cdb-49ae-8929-c0328c34c4b4
    async def revive_ceremony_findings_for_rejected_proposal(
        self, proposal_id: str, reason: str
    ) -> dict[str, Any] | None:
        """Hand a ceremony or autonomous finding to the governor when its
        proposal is explicitly rejected (ADR-154 D3; autonomous since #920).

        ``payload.rejection`` records the reason and the proposal, so the
        inbox shows why the fix was refused.

        The ceremony analogue of ``revive_delegated_findings_for_rejected_
        proposal`` — same destination state (indeterminate+human), for the
        same reason (an explicit human decision must not silently re-enter
        the autonomous generate-and-retry loop, and must not be
        rediscoverable as a fresh 'open' finding that would just regenerate
        the same rejected diff). Cannot reuse that method: its predicate
        requires ``resolution_mechanism = 'human'``, which a ceremony
        finding never has — it is born (and stays, while deferred)
        ``resolution_mechanism = 'reaudit'`` (its birth value; see
        ``indeterminate_human_checks.py``'s module docstring). Matching on
        'human' would find zero rows and silently strand the finding at
        'deferred_to_proposal' forever.

        Deliberately distinct from ``revive_findings_for_failed_proposal``
        (the EXECUTION-failure path a ceremony proposal shares with the
        plain autonomous lane, per ADR-038): rejection is a human decision
        about the concrete diff, not a machine failure, and ADR-154 D3
        settles that a rejected ceremony candidate must not simply return
        to the reaudit/circuit-breaker loop — it goes to the governor
        inbox, same as a rejected external-assisted candidate.

        Sets ``resolution_mechanism = 'human'`` explicitly (the transition
        away from 'reaudit' this rejection causes) and clears the worker
        claim columns — the deferred finding is no longer any worker's
        claimed work; a human now owns the next decision.

        Returns None if nothing matched; otherwise a dict with
        ``proposal_id``, ``reason``, ``revived_count``,
        ``revived_finding_ids``, ``revived_subjects`` — the same key shape
        as the other revival methods.
        """
        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            async with session.begin():
                update_result = await session.execute(
                    text(
                        """
                        UPDATE core.blackboard_entries
                        SET status = 'indeterminate',
                            resolution_mechanism = 'human',
                            claimed_by = NULL,
                            claimed_at = NULL,
                            resolved_at = now(),
                            updated_at = now(),
                            payload = jsonb_set(
                                payload,
                                '{rejection}',
                                jsonb_build_object(
                                    'reason', cast(:reason as text),
                                    'proposal_id', cast(:proposal_id as text)
                                ),
                                true
                            )
                        WHERE entry_type = 'finding'
                          AND resolution_mechanism = 'reaudit'
                          AND status = 'deferred_to_proposal'
                          AND payload->>'proposal_id' = :proposal_id
                        RETURNING id, subject
                        """
                    ),
                    {"proposal_id": proposal_id, "reason": reason},
                )
                rows = update_result.fetchall()

        if not rows:
            return None
        return {
            "proposal_id": proposal_id,
            "reason": reason,
            "revived_count": len(rows),
            "revived_finding_ids": [str(row[0]) for row in rows],
            "revived_subjects": [str(row[1]) for row in rows],
        }

    # ID: f2f3bc94-796e-46ae-abd7-68ae8f735224
    async def suppress_findings_for_rejected_proposal(
        self,
        proposal_id: str,
        reason: str,
        *,
        resolved_by: str,
        resolution_authority: str,
        resolved_by_original: str | None = None,
    ) -> list[str]:
        """Suppress the findings deferred to a proposal the governor rejected
        because the finding itself is wrong (#920). Returns their ids.

        ``suppressed`` keeps the subject in the sensors' dedup set, so the
        same rule on the same file is never posted again (#263). Any
        ``resolution_mechanism`` matches: the decision is about the finding,
        not about the lane that proposed the fix. The authority has no default
        (ADR-132 D10.4).
        """
        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            async with session.begin():
                result = await session.execute(
                    text(
                        """
                        UPDATE core.blackboard_entries
                        SET status = 'suppressed',
                            claimed_by = NULL,
                            claimed_at = NULL,
                            resolved_at = now(),
                            updated_at = now(),
                            payload = jsonb_set(
                                payload,
                                '{resolution}',
                                jsonb_build_object(
                                    'reason', cast(:reason as text),
                                    'resolved_by', cast(:resolved_by as text),
                                    'resolved_by_original',
                                        cast(:resolved_by_original as text),
                                    'resolution_authority', cast(:authority as text),
                                    'resolved_at', to_char(now() at time zone 'UTC',
                                                           'YYYY-MM-DD"T"HH24:MI:SS"Z"')
                                ),
                                true
                            )
                        WHERE entry_type = 'finding'
                          AND status = 'deferred_to_proposal'
                          AND payload->>'proposal_id' = :proposal_id
                        RETURNING id
                        """
                    ),
                    {
                        "proposal_id": proposal_id,
                        "reason": reason,
                        "resolved_by": resolved_by,
                        "resolved_by_original": resolved_by_original,
                        "authority": resolution_authority,
                    },
                )
                return [str(row[0]) for row in result.fetchall()]

    # ID: 5e2d8f1a-94c3-4b07-a8f2-3c7e9b1d6a45
    async def resolve_entries_for_proposal(
        self, entry_ids: list[str], proposal_id: str
    ) -> int:
        """
        Mark each entry in *entry_ids* as resolved AND store the subsuming
        *proposal_id* in its payload. Mirror of defer_entries_to_proposal,
        but with terminal status 'resolved' instead of 'deferred_to_proposal'.

        Used by ViolationRemediatorWorker's dedup-subsume path: when a
        finding is subsumed by an already-active proposal, it closes as
        'resolved' (the subsuming proposal does not track it in its scope,
        so the §7a revival path does not apply), but the payload pointer
        to the subsuming proposal_id makes the linkage auditable per URS
        Q1.F and ADR-015 D4.

        Bare resolve_entries (no proposal_id) remains in use by
        TestRemediatorWorker and TestRunnerSensor — those callers do not
        carry a proposal_id at the resolve site and should not be forced
        to invent one.

        Predicate matches resolve_entries and defer_entries_to_proposal:
        only entries currently in 'open' or 'claimed' transition; rows
        already terminalized or missing are not counted. All updates run
        inside a single transaction. Returns the count of rows actually
        updated.

        Covers:
          - ViolationRemediatorWorker._resolve_entries (dedup-subsume path)
        """
        if not entry_ids:
            return 0

        from body.services.service_registry import ServiceRegistry

        resolved_count = 0
        async with ServiceRegistry.session() as session:
            async with session.begin():
                for entry_id in entry_ids:
                    result = await session.execute(
                        text(
                            """
                            UPDATE core.blackboard_entries
                            SET status = 'resolved',
                                resolved_at = now(),
                                updated_at = now(),
                                payload = payload || jsonb_build_object(
                                    'proposal_id', cast(:proposal_id as text)
                                )
                            WHERE id = cast(:entry_id as uuid)
                              AND status IN ('open', 'claimed')
                            """
                        ),
                        {"entry_id": entry_id, "proposal_id": proposal_id},
                    )
                    resolved_count += result.rowcount
        return resolved_count

    # ID: e1c4b8a7-6f03-4d29-b8a2-9c5d7e0f3a14
    async def revive_findings_for_failed_proposal(
        self,
        proposal_id: str,
        failure_reason: str,
        remediation_cap_n: int | None = None,
    ) -> dict[str, Any] | None:
        """
        Restore findings that were deferred to a now-failed proposal back
        to active status, and return the revival outcome.

        Implements CORE-Finding.md §7a steps 1-2 (state transition only).
        §7a step 3 (posting a `report` entry recording the revival) is the
        calling Worker's responsibility per ADR-011 — this method is
        UPDATE-only. The Worker consumes this method's return value and
        posts the revival report via self.post_report() so the entry
        carries Worker attribution.

        Revival target is 'awaiting_reaudit', not 'open' (ADR-045). The
        finding's payload was authored when the violation was originally
        posted; after a proposal failure or rejection the underlying file
        may have been refactored, the rule's threshold may have moved, or
        the governor may judge the finding stale. Routing the finding
        through awaiting_reaudit gates the remediator's claim queue until
        AuditViolationSensor's next cycle re-evaluates the rule against
        the current file state and either releases the finding to 'open'
        (violation still holds) or resolves it (cleared). The previous
        immediate-revival-to-'open' behaviour produced a temporal race
        where the remediator could re-claim a stale finding before the
        audit sensor's next cycle ran.

        The UPDATE filter restricts to status = 'deferred_to_proposal'. This
        protects against retry races and against findings that drifted to
        some other status (abandoned, indeterminate) for unrelated reasons
        — only findings still parked on this proposal's deferral are
        revived. resolved_at is cleared so the row's terminal-state marker
        matches its new non-terminal status (ADR-010 hygiene rule, tracking
        the Option A+ convention from 2026-04-22).

        ``remediation_cap_n`` (ADR-104 D9 / #637) — the remediation-attempt
        rail. When None (the governor-reject path and any caller that does
        not count attempts), behaviour is exactly as above: every matching
        finding is revived, no counter touched. When an int, each finding's
        ``payload.remediation_attempt_count`` is incremented and, when this
        failure makes the count reach the cap, the finding is *delegated to
        the governor* (``indeterminate`` + ``human``) instead of revived —
        breaking the generate → fail → revive → regenerate loop without
        dropping responsibility (ADR-104 D9 as amended 2026-10-03; ADR-154
        rejection disposition). ``payload.delegation`` records the reason
        ``failure_cap_delegated``, the failure reason, the proposal and its
        attempted actions. ``indeterminate`` is in the sensor's dedup set, so
        the violation is not re-posted while delegated. Per
        ``architecture.blackboard.worker_only_inserts`` the cap observation
        (D4) is posted by the calling Worker, not here.

        Returns:
          None if nothing was revived or delegated — nothing to report.
          Otherwise a dict with ``proposal_id``, ``failure_reason``,
          ``revived_count`` / ``revived_finding_ids`` / ``revived_subjects``,
          ``delegated_count`` / ``delegated_finding_ids`` /
          ``delegated_subjects`` (empty on the uncapped path) and
          ``cap_reason``. Both id and subject lists are returned — IDs for precise
          downstream queries, subjects for human-readable audit trails.

        The caller MUST NOT rely on this method raising on partial failure.
        Zero rows touched is a legitimate outcome when the failed proposal
        had no findings deferred to it (e.g. proposals created by paths
        other than ViolationRemediatorWorker); the caller receives None
        and skips posting a revival report.
        """
        from body.services.service_registry import ServiceRegistry

        delegated_ids: list[str] = []
        delegated_subjects: list[str] = []

        async with ServiceRegistry.session() as session:
            async with session.begin():
                if remediation_cap_n is None:
                    # Uncapped path (governor reject / callers that do not
                    # count attempts): single query-and-reset, RETURNING
                    # id, subject. Behaviour unchanged from pre-#637.
                    #
                    # ADR-091 D2 Revision B reaudit guard:
                    #   AND resolution_mechanism = 'reaudit'
                    # Only findings whose emitter declared
                    # resolution_mechanism='reaudit' may be parked into
                    # awaiting_reaudit; the predicate makes the invariant
                    # structural in SQL. See ADR-091 (Revision B (b)).
                    update_result = await session.execute(
                        text(
                            """
                            UPDATE core.blackboard_entries
                            SET status = 'awaiting_reaudit',
                                claimed_by = NULL,
                                claimed_at = NULL,
                                resolved_at = NULL,
                                updated_at = now()
                            WHERE entry_type = 'finding'
                              AND resolution_mechanism = 'reaudit'
                              AND status = 'deferred_to_proposal'
                              AND payload->>'proposal_id' = :proposal_id
                            RETURNING id, subject
                            """
                        ),
                        {"proposal_id": proposal_id},
                    )
                    rows = update_result.fetchall()
                    revived_ids = [str(row[0]) for row in rows]
                    revived_subjects = [str(row[1]) for row in rows]
                else:
                    # ADR-104 D9 (#637) capped path: select the candidates
                    # with their current attempt count, partition by whether
                    # THIS failure (count + 1) reaches the cap, then revive
                    # the under-cap set and abandon the at-cap set. Mirrors
                    # release_orphaned_claims' SELECT-partition-two-UPDATE
                    # shape (D3), with the counter living in the JSONB payload
                    # rather than a dedicated column.
                    selected = await session.execute(
                        text(
                            """
                            SELECT id::text, subject,
                                   COALESCE(
                                       (payload->>'remediation_attempt_count')::int,
                                       0
                                   )
                            FROM core.blackboard_entries
                            WHERE entry_type = 'finding'
                              AND resolution_mechanism = 'reaudit'
                              AND status = 'deferred_to_proposal'
                              AND payload->>'proposal_id' = :proposal_id
                            """
                        ),
                        {"proposal_id": proposal_id},
                    )
                    rows = selected.fetchall()
                    # (count + 1) is the attempt this failure represents.
                    to_delegate = [
                        (r[0], r[1]) for r in rows if (r[2] + 1) >= remediation_cap_n
                    ]
                    to_revive = [
                        (r[0], r[1]) for r in rows if (r[2] + 1) < remediation_cap_n
                    ]

                    if to_revive:
                        # reaudit guard preserved in the UPDATE WHERE.
                        await session.execute(
                            text(
                                """
                                UPDATE core.blackboard_entries
                                SET status = 'awaiting_reaudit',
                                    claimed_by = NULL,
                                    claimed_at = NULL,
                                    resolved_at = NULL,
                                    payload = jsonb_set(
                                        payload,
                                        '{remediation_attempt_count}',
                                        to_jsonb(COALESCE(
                                            (payload->>'remediation_attempt_count')::int,
                                            0
                                        ) + 1)
                                    ),
                                    updated_at = now()
                                WHERE id = ANY(cast(:ids as uuid[]))
                                  AND resolution_mechanism = 'reaudit'
                                  AND status = 'deferred_to_proposal'
                                """
                            ),
                            {"ids": [i for i, _ in to_revive]},
                        )

                    if to_delegate:
                        # ADR-104 D9 as amended 2026-10-03: exhausting
                        # autonomous remediation hands the finding to the
                        # governor once (ADR-154 rejection disposition),
                        # never abandons it — an abandoned subject leaves the
                        # sensor's dedup set and is re-posted every cycle.
                        # 'human' is co-assigned here, literally (ADR-091 D2
                        # Amendment). The delegation carries the attempted
                        # actions and the last failure reason.
                        await session.execute(
                            text(
                                """
                                UPDATE core.blackboard_entries
                                SET status = 'indeterminate',
                                    resolution_mechanism = 'human',
                                    claimed_by = NULL,
                                    claimed_at = NULL,
                                    resolved_at = NULL,
                                    payload = jsonb_set(
                                        jsonb_set(
                                            payload,
                                            '{remediation_attempt_count}',
                                            to_jsonb(COALESCE(
                                                (payload->>'remediation_attempt_count')::int,
                                                0
                                            ) + 1)
                                        ),
                                        '{delegation}',
                                        jsonb_build_object(
                                            'reason', 'failure_cap_delegated',
                                            'detail', cast(:reason as text),
                                            'proposal_id', cast(:proposal_id as text),
                                            'attempted_actions', (
                                                SELECT a.actions
                                                FROM core.autonomous_proposals a
                                                WHERE a.proposal_id = cast(:proposal_id as text)
                                            ),
                                            'delegated_at', to_char(now() at time zone 'UTC',
                                                                    'YYYY-MM-DD"T"HH24:MI:SS"Z"')
                                        ),
                                        true
                                    ),
                                    updated_at = now()
                                WHERE id = ANY(cast(:ids as uuid[]))
                                  AND status = 'deferred_to_proposal'
                                """
                            ),
                            {
                                "ids": [i for i, _ in to_delegate],
                                "reason": failure_reason,
                                "proposal_id": proposal_id,
                            },
                        )

                    revived_ids = [i for i, _ in to_revive]
                    revived_subjects = [s for _, s in to_revive]
                    delegated_ids = [i for i, _ in to_delegate]
                    delegated_subjects = [s for _, s in to_delegate]

        logger.info(
            "Revived %d / delegated %d finding(s) for failed proposal %s (reason: %s)",
            len(revived_ids),
            len(delegated_ids),
            proposal_id,
            failure_reason,
        )

        if not revived_ids and not delegated_ids:
            return None

        return {
            "proposal_id": proposal_id,
            "failure_reason": failure_reason,
            "revived_count": len(revived_ids),
            "revived_finding_ids": revived_ids,
            "revived_subjects": revived_subjects,
            "delegated_count": len(delegated_ids),
            "delegated_finding_ids": delegated_ids,
            "delegated_subjects": delegated_subjects,
            "cap_reason": "failure_cap_delegated",
        }

    # ID: d6660208-ab59-4dca-9f41-e5881850037d
    async def revive_or_delegate_findings_for_noop_proposal(
        self,
        proposal_id: str,
        reason: str,
        remediation_cap_n: int,
    ) -> dict[str, Any] | None:
        """
        Revive findings deferred to a proposal that completed without
        changing anything, delegating those at the cap to the governor
        (ADR-104 D10, #901).

        The no-op counterpart of ``revive_findings_for_failed_proposal``
        with a different terminal. Below the cap the two are identical: the
        finding returns to ``awaiting_reaudit`` with
        ``remediation_attempt_count`` incremented, for the audit sensor to
        re-adjudicate. At the cap the finding is NOT abandoned — a fixer
        that ran clean ``remediation_cap_n`` times and changed nothing
        cannot touch this violation, which is a mapping error only a human
        can resolve — so it transitions to ``status='indeterminate'`` with
        ``resolution_mechanism='human'`` co-assigned in the same SET clause
        (``architecture.blackboard.indeterminate_requires_human_mechanism``;
        ADR-091 D2 Amendment; precedent ADR-150 D2). This is a dedicated
        method with the literal terminal in its own SQL, deliberately not a
        terminal-state parameter on the D9 predicate: the D9 failure path
        stays untouched by construction, and the two governed terminals read
        as two decisions in the source.

        ``indeterminate`` is in the sensor's active-subject dedup set, so the
        delegated finding is not re-posted while the violation persists;
        ADR-127's clean-pass drain is its sole automated exit. UPDATE-only;
        the calling Worker posts the cap observation and the revival report
        (``architecture.blackboard.worker_only_inserts``).

        Returns None when nothing was deferred to *proposal_id*; otherwise a
        dict shaped like the D9 predicate's, with ``delegated_*`` in place of
        ``abandoned_*``.
        """
        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            async with session.begin():
                selected = await session.execute(
                    text(
                        """
                        SELECT id::text, subject,
                               COALESCE(
                                   (payload->>'remediation_attempt_count')::int,
                                   0
                               )
                        FROM core.blackboard_entries
                        WHERE entry_type = 'finding'
                          AND resolution_mechanism = 'reaudit'
                          AND status = 'deferred_to_proposal'
                          AND payload->>'proposal_id' = :proposal_id
                        """
                    ),
                    {"proposal_id": proposal_id},
                )
                rows = selected.fetchall()
                # (count + 1) is the attempt this no-op represents.
                to_delegate = [
                    (r[0], r[1]) for r in rows if (r[2] + 1) >= remediation_cap_n
                ]
                to_revive = [
                    (r[0], r[1]) for r in rows if (r[2] + 1) < remediation_cap_n
                ]

                if to_revive:
                    # Identical to the D9 below-cap revival: reaudit guard
                    # preserved in the UPDATE WHERE.
                    await session.execute(
                        text(
                            """
                            UPDATE core.blackboard_entries
                            SET status = 'awaiting_reaudit',
                                claimed_by = NULL,
                                claimed_at = NULL,
                                resolved_at = NULL,
                                payload = jsonb_set(
                                    payload,
                                    '{remediation_attempt_count}',
                                    to_jsonb(COALESCE(
                                        (payload->>'remediation_attempt_count')::int,
                                        0
                                    ) + 1)
                                ),
                                updated_at = now()
                            WHERE id = ANY(cast(:ids as uuid[]))
                              AND resolution_mechanism = 'reaudit'
                              AND status = 'deferred_to_proposal'
                            """
                        ),
                        {"ids": [i for i, _ in to_revive]},
                    )

                if to_delegate:
                    # ADR-104 D10: hand to the governor. The delegation
                    # transition owns resolution_mechanism (ADR-091 D2
                    # Amendment) — 'human' is co-assigned here, literally.
                    await session.execute(
                        text(
                            """
                            UPDATE core.blackboard_entries
                            SET status = 'indeterminate',
                                resolution_mechanism = 'human',
                                claimed_by = NULL,
                                claimed_at = NULL,
                                resolved_at = NULL,
                                payload = jsonb_set(
                                    jsonb_set(
                                        payload,
                                        '{remediation_attempt_count}',
                                        to_jsonb(COALESCE(
                                            (payload->>'remediation_attempt_count')::int,
                                            0
                                        ) + 1)
                                    ),
                                    '{delegation}',
                                    jsonb_build_object(
                                        'reason', 'noop_cap_delegated',
                                        'detail', cast(:reason as text),
                                        'proposal_id', cast(:proposal_id as text),
                                        'delegated_at', to_char(now() at time zone 'UTC',
                                                                'YYYY-MM-DD"T"HH24:MI:SS"Z"')
                                    ),
                                    true
                                ),
                                updated_at = now()
                            WHERE id = ANY(cast(:ids as uuid[]))
                              AND status = 'deferred_to_proposal'
                            """
                        ),
                        {
                            "ids": [i for i, _ in to_delegate],
                            "reason": reason,
                            "proposal_id": proposal_id,
                        },
                    )

        revived_ids = [i for i, _ in to_revive]
        delegated_ids = [i for i, _ in to_delegate]
        logger.info(
            "Revived %d / delegated %d finding(s) for no-op proposal %s (reason: %s)",
            len(revived_ids),
            len(delegated_ids),
            proposal_id,
            reason,
        )

        if not revived_ids and not delegated_ids:
            return None

        return {
            "proposal_id": proposal_id,
            "failure_reason": reason,
            "revived_count": len(revived_ids),
            "revived_finding_ids": revived_ids,
            "revived_subjects": [s for _, s in to_revive],
            "delegated_count": len(delegated_ids),
            "delegated_finding_ids": delegated_ids,
            "delegated_subjects": [s for _, s in to_delegate],
            "cap_reason": "noop_cap_delegated",
        }

    # ID: 90c7c05a-a380-4d5a-9b1e-a911c3ed5d02
    async def resolve_deferred_entries_for_completed_proposal(
        self, proposal_id: str
    ) -> dict[str, Any] | None:
        """
        Mark findings deferred to a now-completed proposal as 'resolved'
        and return the resolution outcome.

        Success-side mirror of revive_findings_for_failed_proposal: flips
        every finding whose payload.proposal_id matches *proposal_id* and
        is still parked in 'deferred_to_proposal' to terminal 'resolved'
        status, closing the §7-style finding↔proposal lifecycle.

        The UPDATE filter restricts to status = 'deferred_to_proposal' so
        findings that drifted elsewhere (abandoned, manually overridden)
        are not retroactively re-terminalized. resolved_at is set per the
        ADR-010 hygiene rule for terminal-state rows.

        Unlike the failure-revival counterpart this method does not post
        a downstream report: no new entry is created (only existing rows
        are flipped), so the ADR-011 Worker-attribution rule does not
        apply. The caller (ProposalExecutor) is therefore not required
        to be a Worker subclass.

        Returns:
          None if no findings were resolved (resolved_count == 0) —
          nothing to report.
          dict with keys ``proposal_id``, ``resolved_count``,
          ``resolved_finding_ids``, ``resolved_subjects`` when one or
          more rows were resolved. Both id and subject lists are
          returned — IDs for precise downstream queries, subjects for
          human-readable audit trails.
        """
        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            async with session.begin():
                update_result = await session.execute(
                    text(
                        """
                        UPDATE core.blackboard_entries
                        SET status = 'resolved',
                            resolved_at = now(),
                            updated_at = now()
                        WHERE entry_type = 'finding'
                          AND status = 'deferred_to_proposal'
                          AND payload->>'proposal_id' = :proposal_id
                        RETURNING id, subject
                        """
                    ),
                    {"proposal_id": proposal_id},
                )
                rows = update_result.fetchall()
                resolved_ids = [str(row[0]) for row in rows]
                resolved_subjects = [str(row[1]) for row in rows]

        logger.info(
            "Resolved %d deferred finding(s) for completed proposal %s",
            len(resolved_ids),
            proposal_id,
        )

        if not resolved_ids:
            return None

        return {
            "proposal_id": proposal_id,
            "resolved_count": len(resolved_ids),
            "resolved_finding_ids": resolved_ids,
            "resolved_subjects": resolved_subjects,
        }

    # ID: fe689169-0fd6-490f-b097-afe69aee3784
    async def inherit_remediation_attempt_count(
        self, entry_ids: list[str], count: int
    ) -> None:
        """
        Set remediation_attempt_count = GREATEST(existing, count) in the
        payload of the given entries (ADR-104 D9 counter inheritance).

        Called by TestRemediatorWorker before deferring fresh findings to a
        new proposal so the accumulated count from prior abandoned cycles is
        carried forward. Only updates entries still in a pre-deferral status
        (open or claimed) to avoid touching entries mid-state-machine.
        """
        if not entry_ids or count <= 0:
            return

        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            async with session.begin():
                await session.execute(
                    text(
                        """
                        UPDATE core.blackboard_entries
                        SET payload = jsonb_set(
                            payload,
                            '{remediation_attempt_count}',
                            to_jsonb(GREATEST(
                                COALESCE(
                                    (payload->>'remediation_attempt_count')::int,
                                    0
                                ),
                                :count
                            ))
                        ),
                        updated_at = now()
                        WHERE id = ANY(cast(:ids as uuid[]))
                          AND status IN ('open', 'claimed')
                        """
                    ),
                    {"ids": entry_ids, "count": count},
                )

    # ID: 995d1685-c278-4992-bed8-8bfac48cd4f9
    async def delegate_remediation_capped_findings(
        self, entry_ids: list[str], count: int, delegation: dict[str, Any]
    ) -> list[str]:
        """
        Delegate to the governor the findings whose inherited
        remediation_attempt_count has reached the cap (ADR-104 D9 as amended
        2026-10-03; ADR-154 rejection disposition).

        Called when a re-posted finding's lineage has already exhausted
        autonomous remediation (the violation remediator's mapped path, the
        violation executor's unmapped path, the test remediator), so no new
        proposal or ceremony is attempted. The finding moves to
        ``status='indeterminate'`` with ``resolution_mechanism='human'``
        co-assigned (``indeterminate_requires_human_mechanism``), stamps
        ``remediation_attempt_count=count`` and records *delegation* (reason,
        last failure, attempted actions) under ``payload.delegation``.
        ``indeterminate`` is in the sensor's dedup set, so the violation is
        not re-posted while delegated. Only touches entries in 'open' or
        'claimed' status. Returns the entry IDs actually delegated.
        """
        if not entry_ids:
            return []

        import json

        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            async with session.begin():
                result = await session.execute(
                    text(
                        """
                        UPDATE core.blackboard_entries
                        SET status = 'indeterminate',
                            resolution_mechanism = 'human',
                            claimed_by = NULL,
                            claimed_at = NULL,
                            resolved_at = NULL,
                            payload = jsonb_set(
                                jsonb_set(
                                    payload,
                                    '{remediation_attempt_count}',
                                    to_jsonb(cast(:count as int))
                                ),
                                '{delegation}',
                                cast(:delegation as jsonb)
                                || jsonb_build_object(
                                    'delegated_at',
                                    to_char(now() at time zone 'UTC',
                                            'YYYY-MM-DD"T"HH24:MI:SS"Z"')
                                ),
                                true
                            ),
                            updated_at = now()
                        WHERE id = ANY(cast(:ids as uuid[]))
                          AND status IN ('open', 'claimed')
                        RETURNING id::text
                        """
                    ),
                    {
                        "ids": entry_ids,
                        "count": count,
                        "delegation": json.dumps(delegation),
                    },
                )
                return [row[0] for row in result.fetchall()]

    # ID: 6b0f5d1e-3c72-4a98-b5e4-d27f8a90c316
    async def reopen_capped_findings(self, entry_ids: list[str]) -> list[str]:
        """Take back from the governor findings whose tries were not used up
        after all (#1720), so that the worker that handed them over goes on.

        The reverse of ``delegate_remediation_capped_findings``, for the same
        rows only: delegated because the tries ran out, and not taken up in the
        assisted lane. They become ``open`` with their sensor as the closing
        authority again. Returns the entry IDs that were reopened.
        """
        if not entry_ids:
            return []

        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            async with session.begin():
                result = await session.execute(
                    text(
                        """
                        UPDATE core.blackboard_entries
                        SET status = 'open',
                            resolution_mechanism = 'reaudit',
                            claimed_by = NULL,
                            claimed_at = NULL,
                            resolved_at = NULL,
                            payload = payload - 'delegation'
                                - 'remediation_attempt_count',
                            updated_at = now()
                        WHERE id = ANY(cast(:ids as uuid[]))
                          AND entry_type = 'finding'
                          AND status = 'indeterminate'
                          AND resolution_mechanism = 'human'
                          AND payload->'delegation'->>'reason'
                              = 'failure_cap_delegated'
                          AND NOT payload ? 'lane_claimed_by'
                        RETURNING id::text
                        """
                    ),
                    {"ids": entry_ids},
                )
                return [row[0] for row in result.fetchall()]

    # ID: a3c2d5e7-f104-4b89-9c61-0d8a7b2e5f93
    async def abandon_entries_and_increment_attempt_count(
        self, entry_ids: list[str]
    ) -> None:
        """
        Abandon findings and atomically increment remediation_attempt_count by 1.

        Called by ViolationExecutorWorker._abandon_findings() so each ceremony
        failure accumulates a counter that the circuit breaker can query via
        query_max_attempt_count_by_file_path. Without this, ViolationExecutorWorker
        abandons findings on ceremony failure with no count record — sensors
        re-detect and the loop runs indefinitely.

        Only touches entries in 'open' or 'claimed' to avoid double-counting
        entries already in a terminal state.
        """
        if not entry_ids:
            return

        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            async with session.begin():
                await session.execute(
                    text(
                        """
                        UPDATE core.blackboard_entries
                        SET status = 'abandoned',
                            resolved_at = now(),
                            payload = jsonb_set(
                                payload,
                                '{remediation_attempt_count}',
                                to_jsonb(
                                    COALESCE(
                                        (payload->>'remediation_attempt_count')::int,
                                        0
                                    ) + 1
                                )
                            ),
                            updated_at = now()
                        WHERE id = ANY(cast(:ids as uuid[]))
                          AND status IN ('open', 'claimed')
                        """
                    ),
                    {"ids": entry_ids},
                )
