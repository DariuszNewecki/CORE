# src/will/workers/repo_crawler.py
"""
Repo Crawler Worker — structural self-model builder.

- Declaration:  .intent/workers/repo_crawler.yaml
- Class:        sensing
- Phase:        audit
- Schedule:     max_interval=86400s, glide_off=8640s (10% default)

Responsibilities (one per run):
  1. Delegate full crawl orchestration to CrawlService.run_crawl().
  2. Post blackboard report with summary stats.

Crawl logic (scope config, call-graph extraction, artifact registration)
now lives in body.services.crawl_service and is imported here for
backward-compatibility access via this module's namespace.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

# Re-exported from crawl_service so any code that previously imported these
# from this module continues to resolve them without changes.
from shared.logger import getLogger
from shared.workers.scheduled_worker import ScheduledWorker


logger = getLogger(__name__)


def _safety_stop_message(guard: dict[str, Any]) -> str:
    """What is wrong, in one sentence the governor can decide on."""
    sample = ", ".join(guard.get("sample_paths", [])[:3]) or "no examples"
    if "walk_too_small" in str(guard.get("trigger")):
        return (
            f"CORE found only {guard.get('total_walked')} files where its index "
            f"lists {guard.get('total_known')}, so it removed nothing. Part of the "
            "repository could not be read."
        )
    return (
        f"CORE's index lists {guard.get('proposed_reaps')} files that are not on "
        f"disk and that git does not report as deleted, for example: {sample}. "
        "Nothing of these was removed."
    )


# ID: 25405909-9e2e-405a-b636-53a75283be38
class RepoCrawlerWorker(ScheduledWorker):
    """
    Sensing worker. Delegates crawl orchestration to CrawlService.run_crawl()
    and posts the result to the blackboard.
    """

    declaration_name = "repo_crawler"

    def __init__(self, cognitive_service: Any = None) -> None:
        from shared.infrastructure.bootstrap_registry import BootstrapRegistry

        super().__init__()
        self._cognitive_service = cognitive_service
        self._repo_root: Path = BootstrapRegistry.get_repo_path()

    # ID: f931507a-8f3a-49d9-96aa-beed85728f9d
    async def run(self) -> None:
        """Crawl repository — delegate to CrawlService.run_crawl."""
        await self.post_heartbeat()
        from body.services.service_registry import service_registry

        logger.info("RepoCrawlerWorker: starting crawl pass")
        svc = await service_registry.get_crawl_service()
        stats = await svc.run_crawl(self._repo_root, self._cognitive_service)

        completed_at = datetime.now(UTC).isoformat()

        # ADR-070 D8 writer-as-sensor: emit a coherence.repo_artifacts.drift
        # finding when this cycle skipped a reap because a safety guard tripped
        # (status=open), else when it reaped orphans (status=resolved). A cycle
        # can do both: what git deleted is reaped, the rest waits.
        orphans_reaped = stats.get("orphans_reaped", 0)
        guard_raw = stats.get("coherence_guard")
        guard: dict[str, Any] = guard_raw if isinstance(guard_raw, dict) else {}

        if guard.get("triggered"):
            # Safety rail tripped — that reap was SKIPPED. Post an OPEN finding
            # so a governor inspects the candidate list before any rows
            # are removed. This is the "system noticed and stopped" signal.
            await self._blackboard._post_entry(
                entry_type="finding",
                subject="coherence.repo_artifacts.drift",
                payload={
                    "rule": "coherence.repo_artifacts.drift",
                    "message": _safety_stop_message(guard),
                    "severity": "high",
                    "drift_class": "excessive_or_partial_walk",
                    "trigger": guard.get("trigger"),
                    "proposed_reaps": guard.get("proposed_reaps"),
                    "total_known": guard.get("total_known"),
                    "total_walked": guard.get("total_walked"),
                    "walk_floor_required": guard.get("walk_floor_required"),
                    "reap_hard_cap": guard.get("reap_hard_cap"),
                    "reap_fraction_cap": guard.get("reap_fraction_cap"),
                    "sample_paths": guard.get("sample_paths", []),
                    "remediation": "skipped",
                    "remediation_hint": (
                        "Reap exceeded the ADR-070 D8 safety bound. "
                        "Files that git deleted are removed without this "
                        "stop, so look for a narrowed crawl scope, a missing "
                        "mount or untracked files that went away. The stop "
                        "closes by itself when a crawl stays within bounds."
                    ),
                    "detected_at": completed_at,
                    "pair_id": "repo_artifacts ↔ filesystem",
                },
                status="open",
                # A tripped safety guard needs a governor to inspect the
                # candidate list before any destructive action — matches
                # this findings's own remediation_hint. entry_type='finding'
                # rows require a non-null resolution_mechanism from the
                # closed set (blackboard_entry_resolution_mechanism_closed_set).
                resolution_mechanism="human",
            )
        elif orphans_reaped > 0:
            # Normal inline reap completed — record audit-trail attribution
            # with status=resolved (the writer handled remediation in-cycle,
            # ADR-070 D4 inline-remediation pattern).
            await self._blackboard._post_entry(
                entry_type="finding",
                subject="coherence.repo_artifacts.drift",
                payload={
                    "rule": "coherence.repo_artifacts.drift",
                    "severity": "medium",
                    "drift_class": "reaped_inline",
                    "orphan_count": orphans_reaped,
                    "remediation": "inline-reap",
                    "remediated_at": completed_at,
                    "pair_id": "repo_artifacts ↔ filesystem",
                },
                status="resolved",
                # The writer resolved this in-cycle (ADR-070 D4 inline
                # remediation) — no reaudit or human step involved.
                # entry_type='finding' rows require a non-null
                # resolution_mechanism from the closed set.
                resolution_mechanism="self_resolve",
            )

        # An open safety stop closes only on evidence: this crawl completed,
        # saw files, and its guard did not trip (no guard state means there
        # was no row to remove). Never by elapsed time (CORE-REQ-018); the
        # governor's own closure goes through resolve_indeterminate_entry.
        if (
            not guard.get("triggered")
            and stats.get("terminal_status") == "completed"
            and stats.get("files_scanned", 0) > 0
        ):
            await self._close_safety_stop(stats, guard)

        await self.post_report(
            subject="repo.crawl.complete",
            payload={
                **stats,
                "completed_at": completed_at,
            },
        )
        logger.info("RepoCrawlerWorker: crawl complete — %s", stats)

    async def _close_safety_stop(
        self, stats: dict[str, Any], guard: dict[str, Any]
    ) -> None:
        """Close the open drift finding and record what this crawl saw."""
        from body.services.service_registry import service_registry

        bb_svc = await service_registry.get_blackboard_service()
        closed = await bb_svc.resolve_open_findings_by_subject(
            "coherence.repo_artifacts.drift",
            reason="a later crawl completed and its safety guard was not triggered",
            resolved_by="repo_crawler",
            evidence={
                "files_scanned": stats.get("files_scanned"),
                "proposed_reaps": guard.get("proposed_reaps", 0),
                "orphans_reaped": stats.get("orphans_reaped", 0),
                "guard_triggered": False,
            },
        )
        if closed:
            logger.info("RepoCrawlerWorker: open safety stop closed on a clean crawl")
