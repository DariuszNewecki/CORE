# src/will/workers/coherence_sensor.py
"""
CoherenceSensorWorker - Returning-Fault Detection Worker (ADR-027).

Responsibility: see a fault that comes back. Two cases, both by the finding's
subject, which is its identity (ADR-091 D2):

- it came back after a proposal that repaired it;
- it is opened and closed again and again, with or without a proposal.

Posts one open `python::coherence.incoherence::<rule>::<subject_hash>` finding
per returning subject into the governor's inbox, and again only when it returned
since the last post. Closes it when the finding is no longer active and has not
returned within `repeated_failure_lookback_sec`; the governor can close it at any
time.

Constitutional standing:
- Declaration:      .intent/workers/coherence_sensor.yaml
- Class:            sensing
- Phase:            audit
- Permitted tools:  none
- Approval:         false (detection only; remediation is upstream)

LAYER: will/workers. Reads through body.services.returning_faults and git; posts
to the blackboard; no file writes.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import Any

from shared.infrastructure.git_service import GitService
from shared.infrastructure.intent.law_roots import configured_repo_root, law_path
from shared.infrastructure.intent.operational_config import load_operational_config
from shared.infrastructure.intent.test_namespaces import handed_on_like_patterns
from shared.logger import getLogger
from shared.processors.yaml_processor import strict_yaml_processor
from shared.workers.base import Worker


logger = getLogger(__name__)

_THRESHOLDS_REL = ".intent/cim/thresholds.yaml"
_LOOKBACK_KEY = "coherence_lookback_seconds"
_CFG = load_operational_config().workers.coherence_sensor
# The thresholds that already say when a repeated failure is one (ADR-027 uses
# the same meaning of "again and again").
_REPEAT_CFG = load_operational_config().workers.proposal_pipeline_shop
_OPEN_LIMIT = 1000
_UNAVAILABLE = "coherence_sensor.instrument_unavailable"


# ID: e1f2a3b4-c5d6-4e7f-8a9b-0c1d2e3f4a5b
class CoherenceSensorWorker(Worker):
    """
    Sensing worker. Detects findings that come back: after a repair, or again
    and again. Detection only: it changes no proposal and no other finding.
    """

    declaration_name = ""

    def __init__(self, **kwargs: Any) -> None:
        # Forward only declaration_name to super; ignore other daemon
        # kwargs (e.g. cognitive_service) that this worker does not use.
        super().__init__(declaration_name=kwargs.get("declaration_name", ""))

        # ADR-091 D1: artifact_type + rule_namespace required on class:sensing.
        scope = self._declaration["mandate"]["scope"]
        self._artifact_type: str = scope["artifact_type"][0]
        self._rule_namespace: str = scope["rule_namespace"]

    # ID: a2b3c4d5-e6f7-4a8b-9c0d-1e2f3a4b5c6d
    async def run(self) -> None:
        """
        One detection cycle. The heartbeat comes first, so that a failure does
        not read as a silent worker; a cycle that fails posts that it could not
        look, so that it does not read as "nothing came back".
        """
        await self.post_heartbeat()
        try:
            await self._look()
        except Exception as exc:
            logger.error("CoherenceSensorWorker: cycle failed: %s", exc, exc_info=True)
            await self._say_it_could_not_look(exc)

    async def _look(self) -> None:
        from body.services.returning_faults import find_returning_faults
        from body.services.service_registry import service_registry

        own = f"{self._artifact_type}::{self._rule_namespace}::"
        git = GitService(configured_repo_root())
        async with service_registry.session() as session:
            look = await find_returning_faults(
                session,
                left_out=[f"{own}%", *handed_on_like_patterns()],
                repair_lookback_sec=self._load_lookback_seconds(),
                repeat_lookback_sec=_REPEAT_CFG.repeated_failure_lookback_sec,
                repeat_threshold=_REPEAT_CFG.repeated_failure_threshold,
                arrivals=git.arrivals,
            )

        blackboard = await service_registry.get_blackboard_service()
        keys = {fault.subject: _identity_key(fault) for fault in look.faults}
        last_posts = await blackboard.fetch_latest_finding_payloads(
            [f"{own}{key}" for key in keys.values()], resolution_mechanism="human"
        )
        posted = 0
        for fault in look.faults:
            key = keys[fault.subject]
            last_returned_at = fault.last_returned_at.isoformat()
            if last_posts.get(f"{own}{key}", {}).get("last_returned_at") == (
                last_returned_at
            ):
                continue
            await self.post_artifact_finding(
                artifact_type=self._artifact_type,
                sub_namespace=self._rule_namespace,
                identity_key_value=key,
                payload={
                    "message": _in_plain_words(fault),
                    "cases": list(fault.cases),
                    "returning_subject": fault.subject,
                    "rule": fault.rule,
                    "file_path": fault.file_path,
                    "times_returned": fault.times_returned,
                    "first_returned_at": fault.first_returned_at.isoformat(),
                    "last_returned_at": last_returned_at,
                    "proposal_id": fault.proposal_id,
                    "detected_at": datetime.now(UTC).isoformat(),
                },
                resolution_mechanism="human",
            )
            posted += 1
            logger.warning(
                "CoherenceSensorWorker: %s came back %d time(s) (%s)",
                fault.subject,
                fault.times_returned,
                ", ".join(fault.cases),
            )

        closed = await self._close_what_stayed_away(blackboard, own)
        await blackboard.adjudicate_indeterminate_findings(
            subject_prefix=_UNAVAILABLE,
            current_violation_subjects=set(),
            resolved_by="coherence_sensor",
        )
        await self.post_report(
            subject="coherence_sensor.run.complete",
            payload={
                "subjects_looked_at": look.subjects_seen,
                "repairs_looked_at": look.repairs_seen,
                "repairs_not_arrived": look.repairs_waiting,
                "returning": len(look.faults),
                "posted": posted,
                "closed": closed,
            },
        )
        logger.info(
            "CoherenceSensorWorker: cycle complete — %d subject(s), %d repair(s), "
            "%d returning, %d posted",
            look.subjects_seen,
            look.repairs_seen,
            len(look.faults),
            posted,
        )

    async def _close_what_stayed_away(self, blackboard: Any, own: str) -> int:
        """Close the entries whose fault is gone: no active finding, and none
        posted within the time in which a fault counts as coming back."""
        from body.services.returning_faults import subjects_still_returning
        from body.services.service_registry import service_registry

        quiet_sec = _REPEAT_CFG.repeated_failure_lookback_sec
        entries = {
            row["subject"]: row["payload"].get("returning_subject")
            for row in await blackboard.fetch_open_findings(
                prefix=f"{own}%", limit=_OPEN_LIMIT
            )
        }
        if not entries:
            return 0
        async with service_registry.session() as session:
            still = await subjects_still_returning(
                session, [s for s in entries.values() if s], quiet_sec=quiet_sec
            )
        closed = 0
        for subject, returning in entries.items():
            if returning and returning not in still:
                closed += await blackboard.resolve_open_findings_by_subject(
                    subject,
                    reason="the finding is gone and did not come back",
                    resolved_by="coherence_sensor",
                    evidence={
                        "returning_subject": returning,
                        "active_finding": False,
                        "not_returned_for_sec": quiet_sec,
                    },
                )
        return closed

    async def _say_it_could_not_look(self, exc: Exception) -> None:
        """One standing entry: the publisher refuses a second one while the
        first is there, and the next cycle that can look closes it."""
        try:
            await self.post_unavailable(
                _UNAVAILABLE, reason=f"{type(exc).__name__}: {exc}"[:500]
            )
        except ValueError:
            logger.info("CoherenceSensorWorker: already said that it cannot look")
        except Exception:
            logger.error(
                "CoherenceSensorWorker: could not record the failure", exc_info=True
            )

    # ID: b3c4d5e6-f7a8-4b9c-8d0e-1f2a3b4c5d6e
    def _load_lookback_seconds(self) -> int:
        """
        Read coherence_lookback_seconds from .intent/cim/thresholds.yaml.
        Returns _CFG.lookback_seconds on any load or coercion failure
        so a malformed threshold file does not prevent the cycle from
        running with a sensible default.
        """
        thresholds_path = law_path(configured_repo_root(), _THRESHOLDS_REL)
        try:
            data = strict_yaml_processor.load_strict(thresholds_path)
            value = data.get(_LOOKBACK_KEY, _CFG.lookback_seconds)
            return int(value)
        except Exception as exc:
            logger.warning(
                "CoherenceSensorWorker: could not read %s from %s (%s); "
                "using default %ds",
                _LOOKBACK_KEY,
                thresholds_path,
                exc,
                _CFG.lookback_seconds,
            )
            return _CFG.lookback_seconds


def _in_plain_words(fault: Any) -> str:
    """The line the governor reads."""
    where = f" in {fault.file_path}" if fault.file_path else ""
    times = "once" if fault.times_returned == 1 else f"{fault.times_returned} times"
    line = f"{fault.rule}{where} came back {times}."
    if fault.proposal_id:
        line += f" The repair in proposal {fault.proposal_id} did not hold."
    return line


def _identity_key(fault: Any) -> str:
    """One key per returning subject."""
    digest = hashlib.md5(fault.subject.encode("utf-8"), usedforsecurity=False)
    return f"{fault.rule}::{digest.hexdigest()[:8]}"
