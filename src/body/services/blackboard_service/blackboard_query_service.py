# src/body/services/blackboard_service/blackboard_query_service.py
"""Pure-read query methods — SELECT only, no mutations."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import text

from body.services.governor_inbox import (
    GOVERNOR_INBOX_ITEMS_SQL,
    LANE_WORK,
    inbox_item,
)
from shared.infrastructure.intent.operational_config import load_operational_config


_SLA: dict[str, int] = {
    "heartbeat": 600,
    "finding": 3600,
    "report": 7200,
    "proposal": 1800,
}

_CFG = load_operational_config().blackboard

CORE_ROLE = "facade"  # ADR-095 D3


# ADR-104 D9 as amended (2026-10-03): an exhausted cap lineage returns to
# autonomous eligibility only through a recorded changed condition, never
# elapsed time or a bare status change. The recognised conditions, as each
# stamps payload.resolution on the resolved finding:
#   - governor action on the delegated finding (resolve_indeterminate_entry):
#     resolution_authority = 'principal.governor';
#   - ADR-127 clean-pass drain (adjudicate_*_findings, violation gone):
#     resolution_authority = 'system.audit';
#   - rule retirement (resolve_findings_with_retired_rules):
#     resolved_by = 'rule_registry_sweep'.
# Abandoned rows older than the latest such event for the same key no longer
# count toward the inherited cap.
def _max_abandoned_count_since_rearm(key: str) -> str:
    """SQL for the max abandoned attempt count for one key (a ``{t}``-aliased
    predicate on ``core.blackboard_entries``) since its latest re-arm event."""
    return f"""
        SELECT COALESCE(MAX((a.payload->>'remediation_attempt_count')::int), 0)
        FROM core.blackboard_entries a
        WHERE a.entry_type = 'finding'
          AND a.status = 'abandoned'
          AND {key.format(t="a")}
          AND a.updated_at > COALESCE(
              (
                  SELECT max(r.resolved_at)
                  FROM core.blackboard_entries r
                  WHERE r.entry_type = 'finding'
                    AND r.status = 'resolved'
                    AND {key.format(t="r")}
                    AND (
                        r.payload->'resolution'->>'resolution_authority'
                            IN ('principal.governor', 'system.audit')
                        OR r.payload->'resolution'->>'resolved_by'
                            = 'rule_registry_sweep'
                    )
              ),
              '-infinity'::timestamptz
          )
    """


# ID: 0f7e0bf6-9fba-44b1-9605-b7dcadf97fac
class BlackboardQueryService:
    # ID: b980a1a9-eca8-4268-b8ba-86fbcf94b6ce
    async def fetch_open_finding_subjects_by_prefix(self, prefix: str) -> set[str]:
        """
        Return subjects of non-terminal finding entries whose subject matches
        *prefix* (SQL LIKE pattern — caller supplies the trailing wildcard).

        'suppressed' is treated as terminal and excluded — suppressed entries
        are not "open" by any definition. (See #263 for the suppressed/abandoned
        split: only ``fetch_active_finding_subjects_by_prefix`` keeps suppressed
        in its result set, because dedup-vs-permanent-skip is its purpose.)

        'awaiting_reaudit' (ADR-045) is NOT excluded — those rows are
        non-terminal and represent unresolved work that has not yet been
        adjudicated by the audit sensor's release pass.

        Covers:
          - AuditViolationSensor._fetch_existing_subjects
          - BlackboardShopManager._fetch_existing_findings
          - IntentInspector._fetch_existing_subjects
        """
        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            result = await session.execute(
                text(
                    """
                    SELECT subject FROM core.blackboard_entries
                    WHERE entry_type = 'finding'
                      AND subject LIKE :prefix
                      AND status NOT IN (
                          'resolved',
                          'abandoned',
                          'suppressed',
                          'dry_run_complete',
                          'deferred_to_proposal',
                          'indeterminate'
                      )
                    """
                ),
                {"prefix": prefix},
            )
            return {row[0] for row in result.fetchall()}

    # ID: 9c4e1f7a-2b3d-4e85-a6f7-90bc8d1e2f43
    async def fetch_awaiting_reaudit_subjects_by_prefix(self, prefix: str) -> set[str]:
        """
        Return subjects of awaiting_reaudit finding entries matching *prefix*.

        Used by quarantine drainers (ADR-072) to determine the scope of
        work for the current drain cycle — e.g. TestRunnerSensor uses this
        to enumerate test_files referenced by quarantined
        `python::test.runner.failure::*` rows so it can re-run pytest only
        for what is actually parked.
        """
        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            result = await session.execute(
                text(
                    """
                    SELECT subject FROM core.blackboard_entries
                    WHERE entry_type = 'finding'
                      AND status = 'awaiting_reaudit'
                      AND subject LIKE :prefix
                    """
                ),
                {"prefix": prefix},
            )
            return {row[0] for row in result.fetchall()}

    # ID: 1b8e7a4c-3f2d-4c5b-9a01-8e6d2f9b0a31
    async def fetch_active_finding_subjects_by_prefix(self, prefix: str) -> set[str]:
        """
        Return subjects of finding entries whose subject matches *prefix*
        that should be treated as "still on the board" for sensor dedup.

        Sensor-dedup contract (see #263 for the rationale):

        - 'resolved' is excluded: the issue is closed; the sensor MAY re-post
          if it re-detects the same subject (re-emergence is meaningful).
        - 'abandoned' is excluded: workers gave up on this entry without
          resolving the underlying issue, so a fresh detection deserves a
          fresh entry — re-emit is correct.
        - 'suppressed' is INTENTIONALLY KEPT in the result set: it is the
          governor's deliberate "do not surface this again" signal. Its
          subject must remain in the dedup set so sensors skip it
          permanently.
        - All other statuses (open, claimed, deferred_to_proposal,
          indeterminate, awaiting_reaudit per ADR-045) are included —
          those subjects are still on the board (active or quarantined)
          and a sensor must not pile on duplicates.

        Covers:
          - AuditViolationSensor._fetch_existing_subjects
        """
        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            result = await session.execute(
                text(
                    """
                    SELECT subject FROM core.blackboard_entries
                    WHERE entry_type = 'finding'
                      AND subject LIKE :prefix
                      AND status NOT IN ('resolved', 'abandoned')
                    """
                ),
                {"prefix": prefix},
            )
            return {row[0] for row in result.fetchall()}

    # ID: ebe20054-2553-4403-8f78-f498c9bf2f63
    async def fetch_resolved_finding_subjects_by_prefix(self, prefix: str) -> set[str]:
        """Return subjects of governor-resolved finding entries whose subject matches *prefix*.

        Only returns findings where resolution_mechanism = 'human' — i.e. the
        governor explicitly closed them. Machine-resolved findings
        (resolution_mechanism = 'self_resolve') are excluded so that an
        incorrect auto-remediation does not permanently suppress re-detection.

        Used by sensors where re-emergence after governor resolution is not
        meaningful — e.g. CommitReachabilityAuditor, where an orphaned commit
        can never become reachable again once a governor has acknowledged it.
        Callers combine this with fetch_active_finding_subjects_by_prefix and
        fetch_abandoned_finding_subjects_by_prefix to build a complete skip set.
        """
        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            result = await session.execute(
                text(
                    """
                    SELECT subject FROM core.blackboard_entries
                    WHERE entry_type = 'finding'
                      AND subject LIKE :prefix
                      AND status = 'resolved'
                      AND resolution_mechanism = 'human'
                    """
                ),
                {"prefix": prefix},
            )
            return {row[0] for row in result.fetchall()}

    # ID: c5648712-37cd-4d3e-bcb8-45a40111c741
    async def fetch_abandoned_finding_subjects_by_prefix(self, prefix: str) -> set[str]:
        """Return subjects of abandoned finding entries whose subject matches *prefix*.

        Used by sensors where a worker abandoning a finding should not cause
        re-detection on the next cycle — e.g. CommitReachabilityAuditor, where
        an orphaned commit is permanently unreachable regardless of whether a
        prior remediation attempt was abandoned. Callers combine this with
        fetch_active_finding_subjects_by_prefix and
        fetch_resolved_finding_subjects_by_prefix to build a complete skip set.
        """
        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            result = await session.execute(
                text(
                    """
                    SELECT subject FROM core.blackboard_entries
                    WHERE entry_type = 'finding'
                      AND subject LIKE :prefix
                      AND status = 'abandoned'
                    """
                ),
                {"prefix": prefix},
            )
            return {row[0] for row in result.fetchall()}

    # ID: d98fae16-259d-4993-9e10-4b18c7ea7a70
    async def fetch_open_finding_subjects_by_worker(
        self, worker_uuid: str, prefix: str
    ) -> set[str]:
        """
        Return subjects of non-terminal finding entries posted by *worker_uuid*
        whose subject matches *prefix*.

        'suppressed' is treated as terminal and excluded — see #263.

        Covers:
          - AuditIngestWorker._fetch_existing_subjects
        """
        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            result = await session.execute(
                text(
                    """
                    SELECT subject FROM core.blackboard_entries
                    WHERE worker_uuid = :worker_uuid
                      AND entry_type = 'finding'
                      AND subject LIKE :prefix
                      AND status NOT IN (
                          'resolved',
                          'abandoned',
                          'suppressed',
                          'dry_run_complete',
                          'deferred_to_proposal',
                          'indeterminate'
                      )
                    """
                ),
                {"worker_uuid": worker_uuid, "prefix": prefix},
            )
            return {row[0] for row in result.fetchall()}

    # ID: 8b732034-7e6f-435e-ad4b-1f09eb248878
    async def fetch_open_findings_by_patterns(
        self, patterns: list[str], limit: int
    ) -> list[dict[str, Any]]:
        """Return up to *limit* open finding entries matching any of *patterns*.

        Mirrors ``fetch_open_findings`` but accepts a list of SQL LIKE patterns
        — each pattern joined under ``LIKE ANY(:patterns)``. Used by ADR-091
        D5 Phase 3 consumers (`violation_remediator` chain) whose subject
        discriminator is the predicate-derived `audit_violation_like_patterns()`,
        not a single static prefix.

        An empty *patterns* list returns no rows without executing SQL.
        """
        if not patterns:
            return []

        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            result = await session.execute(
                text(
                    """
                    SELECT id, subject, payload
                    FROM core.blackboard_entries
                    WHERE entry_type = 'finding'
                      AND subject LIKE ANY(:patterns)
                      AND status = 'open'
                    ORDER BY created_at ASC
                    LIMIT :limit
                    """
                ),
                {"patterns": patterns, "limit": limit},
            )
            rows = result.fetchall()

        findings = []
        for row in rows:
            raw_payload = row[2]
            payload = (
                raw_payload
                if isinstance(raw_payload, dict)
                else json.loads(raw_payload)
            )
            findings.append(
                {
                    "id": str(row[0]),
                    "subject": row[1],
                    "payload": payload or {},
                }
            )
        return findings

    # ID: e38d5bb0-ad45-4d45-9350-28ca7d92f8de
    async def fetch_stale_entries(self) -> list[dict[str, Any]]:
        """
        Return blackboard entries whose age exceeds their constitutional SLA tier.

        Stale detection is for non-terminal stuck entries only. Every declared
        terminal status is excluded because terminal entries cannot be acted
        on further and must not trigger stale alerts. Per the canonical
        ``blackboard_entry_status`` enum (.intent/META/enums.json), the
        terminal set is:

          * resolved
          * abandoned
          * suppressed             (#263)
          * dry_run_complete       (#265 — historical; no new writers)
          * deferred_to_proposal
          * indeterminate

        Excludes self-referential stale-finding and silent-worker subjects.

        Covers:
          - BlackboardShopManager._fetch_stale_entries
        """
        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            result = await session.execute(
                text(
                    """
                    SELECT
                        id,
                        entry_type,
                        subject,
                        worker_uuid,
                        status,
                        -- Staleness is time since LAST OBSERVATION (last_seen_at),
                        -- NOT created_at (first raise) nor updated_at (generic
                        -- mutation — the touch trigger bumps it on claim/resolve,
                        -- which must not read as "recovered"). last_seen_at is set
                        -- only by the dedup upsert. A re-observed finding is live;
                        -- only one that stopped being observed is orphaned — the
                        -- inverse the recovered-target resolver invariant closes on.
                        EXTRACT(EPOCH FROM (now() - last_seen_at))::int AS age_seconds,
                        CASE entry_type
                            WHEN 'heartbeat' THEN CAST(:sla_heartbeat AS INT)
                            WHEN 'finding'   THEN CAST(:sla_finding AS INT)
                            WHEN 'report'    THEN CAST(:sla_report AS INT)
                            WHEN 'proposal'  THEN CAST(:sla_proposal AS INT)
                            ELSE CAST(:sla_default AS INT)
                        END AS sla_seconds
                    FROM core.blackboard_entries
                    WHERE status NOT IN (
                            'resolved',
                            'abandoned',
                            'suppressed',
                            'dry_run_complete',
                            'deferred_to_proposal',
                            'indeterminate'
                          )
                      AND entry_type IN ('finding', 'proposal')
                      -- What waits for the governor is in the inbox; waiting
                      -- for a person is not being stuck (#1713).
                      AND resolution_mechanism IS DISTINCT FROM 'human'
                      AND subject NOT LIKE 'blackboard.entry_stale::%'
                      AND subject NOT LIKE 'worker.silent::%'
                      AND EXTRACT(EPOCH FROM (now() - last_seen_at)) >
                        CASE entry_type
                            WHEN 'heartbeat' THEN CAST(:sla_heartbeat AS INT)
                            WHEN 'finding'   THEN CAST(:sla_finding AS INT)
                            WHEN 'report'    THEN CAST(:sla_report AS INT)
                            WHEN 'proposal'  THEN CAST(:sla_proposal AS INT)
                            ELSE CAST(:sla_default AS INT)
                        END
                    ORDER BY age_seconds DESC
                    """
                ),
                {
                    "sla_heartbeat": _SLA["heartbeat"],
                    "sla_finding": _SLA["finding"],
                    "sla_report": _SLA["report"],
                    "sla_proposal": _SLA["proposal"],
                    "sla_default": _CFG.sla_default_seconds,
                },
            )
            return [
                {
                    "id": row[0],
                    "entry_type": row[1],
                    "subject": row[2],
                    "worker_uuid": row[3],
                    "status": row[4],
                    "age_seconds": row[5] or 0,
                    "sla_seconds": row[6],
                }
                for row in result.fetchall()
            ]

    # ID: cdfba0a0-a746-4e3c-97a8-cc0a0eff2c59
    async def count_active_entries(self) -> int:
        """
        Count total non-terminal blackboard entries.

        Covers:
          - BlackboardShopManager._count_active_entries
        """
        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            result = await session.execute(
                text(
                    """
                    SELECT COUNT(*) FROM core.blackboard_entries
                    WHERE status NOT IN (
                        'resolved',
                        'abandoned',
                        'suppressed',
                        'dry_run_complete',
                        'deferred_to_proposal',
                        'indeterminate'
                    )
                    """
                )
            )
            return result.scalar() or 0

    # ID: 7e4f9a1b-2c3d-4e5f-8a6b-7c8d9e0f1a2b
    async def fetch_open_findings(
        self, prefix: str, limit: int
    ) -> list[dict[str, Any]]:
        """
        Return up to *limit* open finding entries whose subject matches *prefix*,
        ordered oldest-first.  Payload is always returned as a dict.

        Covers:
          - ViolationRemediatorWorker._load_open_findings
        """
        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            result = await session.execute(
                text(
                    """
                    SELECT id, subject, payload
                    FROM core.blackboard_entries
                    WHERE entry_type = 'finding'
                      AND subject LIKE :prefix
                      AND status = 'open'
                    ORDER BY created_at ASC
                    LIMIT :limit
                    """
                ),
                {"prefix": prefix, "limit": limit},
            )
            rows = result.fetchall()

        findings = []
        for row in rows:
            raw_payload = row[2]
            payload = (
                raw_payload
                if isinstance(raw_payload, dict)
                else json.loads(raw_payload)
            )
            findings.append(
                {
                    "id": str(row[0]),
                    "subject": row[1],
                    "payload": payload or {},
                }
            )
        return findings

    # ID: 9db32d1c-638b-4b1d-9309-7a8d3c3e017d
    async def fetch_governor_inbox(self, limit: int) -> list[dict[str, Any]]:
        """Everything that waits for the governor, oldest first, one item per
        subject (``body.services.governor_inbox``)."""
        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            result = await session.execute(
                text(
                    f"SELECT * FROM ({GOVERNOR_INBOX_ITEMS_SQL}) AS items"
                    " ORDER BY created_at ASC LIMIT :limit"
                ),
                {"limit": limit},
            )
            return [inbox_item(row) for row in result.fetchall()]

    # ID: 7a1656e3-2772-45f5-b07f-aaecc180919a
    async def fetch_delegated_findings(self, limit: int) -> list[dict[str, Any]]:
        """
        Return up to *limit* findings that the Assisted Remediation Lane may
        hand out (ADR-109 D1/D5, issue #652), oldest first.

        ``LANE_WORK`` is the part of the governor inbox that a patch can solve;
        alarms wait in the inbox only (``fetch_governor_inbox``).
        """
        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            result = await session.execute(
                text(
                    f"""
                    SELECT id, subject, payload, created_at
                    FROM core.blackboard_entries
                    WHERE {LANE_WORK}
                    ORDER BY created_at ASC
                    LIMIT :limit
                    """
                ),
                {"limit": limit},
            )
            rows = result.fetchall()

        findings = []
        for row in rows:
            raw_payload = row[2]
            payload = (
                raw_payload
                if isinstance(raw_payload, dict)
                else json.loads(raw_payload)
            )
            findings.append(
                {
                    "id": str(row[0]),
                    "subject": row[1],
                    "payload": payload or {},
                    "created_at": row[3].isoformat() if row[3] else None,
                }
            )
        return findings

    # ID: 0bad4a36-823e-494b-a1cb-42da1eb5fd19
    async def query_max_remediation_attempt_count(self, source_file: str) -> int:
        """
        Return the highest remediation_attempt_count from abandoned findings
        for the given source_file.

        Used by TestRemediatorWorker to seed fresh findings with the
        accumulated count from prior abandoned cycles so the cap cannot be
        bypassed by finding renewal (ADR-104 D9 counter inheritance).
        Only abandoned rows newer than the source file's latest re-arm event
        count (ADR-104 D9 as amended; see _max_abandoned_count_since_rearm).
        Returns 0 when no such abandoned findings exist for this source_file.
        """
        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            result = await session.execute(
                text(
                    _max_abandoned_count_since_rearm(
                        "{t}.payload->>'source_file' = :source_file"
                    )
                ),
                {"source_file": source_file},
            )
            row = result.fetchone()
            return int(row[0]) if row and row[0] is not None else 0

    # ID: b7e4f2a1-9c38-4d50-8e71-3f2a1b9c8d47
    async def query_max_attempt_count_by_file_path(self, file_path: str) -> int:
        """
        Return the highest remediation_attempt_count from abandoned findings
        for the given file_path (ViolationExecutorWorker grouping key).

        Mirrors query_max_remediation_attempt_count but queries payload->>'file_path'
        instead of payload->>'source_file'. Used by ViolationExecutorWorker's
        circuit breaker to detect when a file's remediation budget is exhausted
        across finding-renewal cycles (ADR-104 D9 extended to unmapped-rule path).
        Test findings carry a file_path too, but their attempts are the test
        remediator's (source_file, the query above): they are not counted here.
        Only abandoned rows newer than the file_path's latest re-arm event
        count (ADR-104 D9 as amended; see _max_abandoned_count_since_rearm).
        Returns 0 when no such abandoned findings exist for this file_path.
        """
        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            result = await session.execute(
                text(
                    _max_abandoned_count_since_rearm(
                        "{t}.payload->>'file_path' = :file_path "
                        "AND {t}.payload->>'source_file' IS NULL"
                    )
                ),
                {"file_path": file_path},
            )
            row = result.fetchone()
            return int(row[0]) if row and row[0] is not None else 0

    # ID: 659b618b-000c-4a15-bb93-f40b2480a05d
    async def query_last_failed_proposal_for_subject(
        self, subject: str
    ) -> dict[str, Any] | None:
        """The most recent failed proposal that a finding with *subject* was
        deferred to: ``{proposal_id, failure_reason, actions}``, or None.

        Gives a capped lineage's delegation its last failure reason and
        attempted actions (ADR-104 D9 as amended 2026-10-03).
        """
        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            result = await session.execute(
                text(
                    """
                    SELECT ap.proposal_id, ap.failure_reason, ap.actions
                    FROM core.blackboard_entries b
                    JOIN core.autonomous_proposals ap
                      ON ap.proposal_id = b.payload->>'proposal_id'
                    WHERE b.entry_type = 'finding'
                      AND b.subject = :subject
                      AND ap.status = 'failed'
                    ORDER BY ap.updated_at DESC
                    LIMIT 1
                    """
                ),
                {"subject": subject},
            )
            row = result.fetchone()
            if row is None:
                return None
            return {
                "proposal_id": row[0],
                "failure_reason": row[1],
                "actions": row[2],
            }

    # ID: d06e8aa7-68ae-4063-9abc-800f145aacab
    async def query_max_attempt_count_by_subject(self, subject: str) -> int:
        """
        Return the highest remediation_attempt_count from abandoned findings
        carrying exactly this *subject* (one violation class on one file
        under the ADR-091 D2 canonical ``<artifact>::<rule>::<path>`` form).

        Third shape of the ADR-104 D9 counter-inheritance query, for
        ViolationRemediatorWorker's mapped-rule path (#901): the sensor
        re-posts an abandoned violation as a fresh row every cycle, so the
        cap must be read from the abandoned lineage before a new proposal
        is minted. Scoped by subject rather than file so one exhausted
        rule on a file does not block other rules' remediation of it.
        Returns 0 when no abandoned findings exist for this subject since its
        latest re-arm event. There is no time window: elapsed time does not
        re-arm a capped lineage; only a recorded changed condition does (ADR-104
        D9 as amended 2026-10-03; see _max_abandoned_count_since_rearm).
        """
        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            result = await session.execute(
                text(_max_abandoned_count_since_rearm("{t}.subject = :subject")),
                {"subject": subject},
            )
            row = result.fetchone()
            return int(row[0]) if row and row[0] is not None else 0

    # ID: 80f3060d-f0bb-4974-913a-ee1b14d77263
    async def fetch_latest_report_payload(self, subject: str) -> dict[str, Any] | None:
        """Return the payload of the most recent report entry for *subject*, or None.

        Used by PromptDriftSensor (ADR-134 D6) to recover its persisted hash
        baseline between cycles without keeping in-process state.
        """
        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            result = await session.execute(
                text(
                    """
                    SELECT payload
                    FROM core.blackboard_entries
                    WHERE entry_type = 'report'
                      AND subject = :subject
                    ORDER BY created_at DESC
                    LIMIT 1
                    """
                ),
                {"subject": subject},
            )
            row = result.fetchone()

        if row is None:
            return None
        raw_payload = row[0]
        if isinstance(raw_payload, dict):
            return raw_payload
        return json.loads(raw_payload)

    # ID: d505b762-9b10-4f2b-b7cf-a234b92f1df6
    async def fetch_delegated_finding(self, entry_id: str) -> dict[str, Any] | None:
        """
        Return a single delegated finding by id, or None if it is not a
        delegated finding (ADR-109 #652).

        Same predicate as ``fetch_delegated_findings`` (``LANE_WORK``), so an
        alarm that waits for the governor, or a
        finding that has already been worked (deferred/resolved) or that was
        never delegated returns None. ``lane propose`` reads this to recover
        the finding's rule (for the validation gate and the proposal's
        constitutional constraints) and to confirm the target is still an open
        lane item before creating a proposal against it.
        """
        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            result = await session.execute(
                text(
                    f"""
                    SELECT id, subject, payload, created_at
                    FROM core.blackboard_entries
                    WHERE {LANE_WORK}
                      AND id = cast(:entry_id as uuid)
                    """
                ),
                {"entry_id": entry_id},
            )
            row = result.fetchone()

        if row is None:
            return None
        raw_payload = row[2]
        payload = (
            raw_payload if isinstance(raw_payload, dict) else json.loads(raw_payload)
        )
        return {
            "id": str(row[0]),
            "subject": row[1],
            "payload": payload or {},
            "created_at": row[3].isoformat() if row[3] else None,
        }

    # ID: 503a3ad3-2bb3-477b-8d37-f743024ffd66
    async def fetch_entry_by_id(self, entry_id: str) -> dict[str, Any] | None:
        """
        Return a single blackboard entry by id, in any status, or None if it
        does not exist.

        Unlike the status/type-scoped fetchers above, this has no predicate
        beyond the id — the generic exact-identity lookup this service was
        missing. Used by callers that already hold an entry id (e.g. from an
        earlier query in the same flow) and need its current status/payload
        after a subsequent transition, without re-deriving it from a
        status-filtered query that would no longer match.
        """
        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            result = await session.execute(
                text(
                    """
                    SELECT id, subject, status, payload, created_at
                    FROM core.blackboard_entries
                    WHERE id = cast(:entry_id as uuid)
                    """
                ),
                {"entry_id": entry_id},
            )
            row = result.fetchone()

        if row is None:
            return None
        raw_payload = row[3]
        payload = (
            raw_payload if isinstance(raw_payload, dict) else json.loads(raw_payload)
        )
        return {
            "id": str(row[0]),
            "subject": row[1],
            "status": row[2],
            "payload": payload or {},
            "created_at": row[4].isoformat() if row[4] else None,
        }

    # ID: adb80973-9ea9-47fe-917a-748ba980747d
    async def fetch_run_decisions(self, run_id: str) -> list[dict[str, Any]]:
        """Return the decision payloads one goal run posted, in their order.

        Matches on the subject alone (``goal_run.<run_id>.decision.<n>``), so
        the subject-prefix index serves it. ``run_id`` must hold no LIKE
        wildcard; the caller checks its form.
        """
        from body.services.service_registry import ServiceRegistry

        async with ServiceRegistry.session() as session:
            result = await session.execute(
                text(
                    """
                    SELECT payload
                    FROM core.blackboard_entries
                    WHERE entry_type = 'report'
                      AND subject LIKE :subject_prefix
                    """
                ),
                {"subject_prefix": f"goal_run.{run_id}.decision.%"},
            )
            rows = result.fetchall()

        payloads = [
            row[0] if isinstance(row[0], dict) else json.loads(row[0]) for row in rows
        ]
        return sorted(payloads, key=lambda payload: int(payload.get("index") or 0))

    # ID: e1390924-1ead-490c-a548-3397a00f662f
    async def fetch_latest_finding_payloads(
        self, subjects: list[str], *, resolution_mechanism: str | None = None
    ) -> dict[str, dict[str, Any]]:
        """The payload of the newest finding per subject in *subjects*, in any
        status (and with *resolution_mechanism*, when given); a subject without
        one is not in the answer."""
        from body.services.service_registry import ServiceRegistry

        if not subjects:
            return {}
        async with ServiceRegistry.session() as session:
            result = await session.execute(
                text(
                    """
                    SELECT DISTINCT ON (subject) subject, payload
                    FROM core.blackboard_entries
                    WHERE subject = ANY(:subjects) AND entry_type = 'finding'
                      AND (cast(:mechanism as text) IS NULL
                           OR resolution_mechanism = :mechanism)
                    ORDER BY subject, created_at DESC
                    """
                ),
                {"subjects": subjects, "mechanism": resolution_mechanism},
            )
            return {row.subject: row.payload or {} for row in result.fetchall()}

    # ID: 1f795cbe-a9c4-4d2d-a8d1-6f7c5d5af3a3
    async def fetch_entries_by_run_id(
        self, run_id: str, *, by_subject_only: bool = False
    ) -> list[dict[str, Any]]:
        """
        Return every blackboard entry correlated to one goal-driven run, as
        full rows, in posting order (``created_at`` ascending, tie-broken by
        ``id`` so the order is total and re-derivable) — the retrieval leg
        of the run-reconstruction record (#893, ADR-159 D6 C5).

        Run identity predicate (``core.blackboard_entries`` has no run_id
        column; GoalExecutionWorker stamps the id in both places):

            subject LIKE 'goal_run.<run_id>.%'  OR  payload->>'run_id' = <run_id>

        The disjunction is entry-type- and subject-agnostic on purpose: any
        future entry that carries ``run_id`` in its payload is picked up
        without re-plumbing this query. The payload half has no index, so
        the query reads the whole table (362 ms on 2.25M rows, 2026-09-14);
        accepted knowingly for a query that runs once per reconstruction.

        *by_subject_only* leaves the payload half out, for a reader that runs
        often and wants only what the run posted under its own name: the prefix
        index serves it.

        It returns the whole row: reconstructing a run wants the record, not a
        projection.
        """
        from body.services.service_registry import ServiceRegistry

        where = "subject LIKE :subject_prefix"
        params = {"subject_prefix": f"goal_run.{run_id}.%"}
        if by_subject_only:
            # An unescaped underscore is a wildcard and ends the index prefix.
            params = {"subject_prefix": rf"goal\_run.{run_id}.%"}
        else:
            where += " OR payload->>'run_id' = :run_id"
            params["run_id"] = run_id

        async with ServiceRegistry.session() as session:
            result = await session.execute(
                text(
                    f"""
                    SELECT id, worker_uuid, entry_type, phase, status, subject,
                           payload, first_payload, resolution_mechanism,
                           claimed_by, claimed_at, resolved_at,
                           created_at, updated_at, last_seen_at,
                           occurrence_count, orphan_release_count
                    FROM core.blackboard_entries
                    WHERE {where}
                    ORDER BY created_at ASC, id ASC
                    """
                ),
                params,
            )
            rows = result.fetchall()

        def _json(raw: Any) -> dict[str, Any] | None:
            if raw is None:
                return None
            return raw if isinstance(raw, dict) else json.loads(raw)

        def _ts(value: Any) -> str | None:
            return value.isoformat() if value else None

        return [
            {
                "id": str(row[0]),
                "worker_uuid": str(row[1]) if row[1] else None,
                "entry_type": row[2],
                "phase": row[3],
                "status": row[4],
                "subject": row[5],
                "payload": _json(row[6]) or {},
                "first_payload": _json(row[7]),
                "resolution_mechanism": row[8],
                "claimed_by": str(row[9]) if row[9] else None,
                "claimed_at": _ts(row[10]),
                "resolved_at": _ts(row[11]),
                "created_at": _ts(row[12]),
                "updated_at": _ts(row[13]),
                "last_seen_at": _ts(row[14]),
                "occurrence_count": row[15],
                "orphan_release_count": row[16],
            }
            for row in rows
        ]
