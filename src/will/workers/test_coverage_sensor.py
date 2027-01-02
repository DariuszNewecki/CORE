# src/will/workers/test_coverage_sensor.py
"""
TestCoverageSensor - Test Coverage Gap Sensing Worker.

Responsibility: Scan the declared source root for Python files with no
corresponding test file and post a `python::test.coverage::<source_file>`
finding for each gap (ADR-091 D2 canonical subject format).
TestRunnerSensor consumes these findings, confirms the gap via pytest,
and posts `python::test.runner.missing` for downstream remediation by
TestRemediatorWorker.

A file is handed on once. While TestRunnerSensor's answer for it stands
(`test.runner.missing` or `test.runner.failure`, in any active status), it is
handed on again only when the source or its test file changed (#1787).

Scan behaviour is governed entirely by
.intent/enforcement/config/test_coverage.yaml — no paths or exclusions
are hardcoded in this file. All source->test mapping flows through
shared.infrastructure.intent.test_coverage_paths.source_to_test_path.

Constitutional standing:
- Declaration:      .intent/workers/test_coverage_sensor.yaml
- Class:            sensing
- Phase:            audit
- Permitted tools:  none — filesystem scan only
- Approval:         false — findings are observations only

Self-scheduling: manages its own asyncio loop via run_loop().
Sanctuary starts run_loop() once on bootstrap.

LAYER: will/workers — sensing worker. Reads filesystem and .intent/.
Posts findings to Blackboard. No LLM. No file writes.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from shared.infrastructure.intent.test_coverage_paths import (
    InstrumentUnavailable,
    load_test_coverage_config,
    source_to_test_path,
    uncovered_source_files,
)
from shared.logger import getLogger
from shared.workers.scheduled_worker import ScheduledWorker


logger = getLogger(__name__)

_UNAVAILABLE = "test_coverage_sensor.instrument_unavailable"

# What TestRunnerSensor answers to a file that was handed on.
_ANSWER_MISSING = "python::test.runner.missing::"
_ANSWER_FAILURE = "python::test.runner.failure::"


# ID: f7e8d9c0-b1a2-4345-8901-234567890abc
class TestCoverageSensor(ScheduledWorker):
    """
    Sensing worker. Scans the declared source root for Python source files
    with no corresponding test file, and posts a `python::test.coverage`
    finding for each gap (ADR-091 D2 canonical subject format). Scan
    config is read from .intent/ at runtime.

    No LLM calls. No file writes. approval_required: false.
    """

    declaration_name = "test_coverage_sensor"

    def __init__(self, core_context: Any = None) -> None:
        super().__init__()

        # ADR-091 D1: artifact_type and rule_namespace are required on every
        # class:sensing worker. D5 Phase 5 routes subject construction through
        # the declared values rather than a hardcoded prefix; the canonical
        # subject becomes `<artifact_type>::<rule_namespace>::<source_file>`.
        scope = self._declaration["mandate"]["scope"]
        self._artifact_type: str = scope["artifact_type"][0]
        self._rule_namespace: str = scope["rule_namespace"]

        from shared.infrastructure.bootstrap_registry import BootstrapRegistry

        self._repo_root: Path = BootstrapRegistry.get_repo_path()
        self._core_context = core_context

    # ID: dc35a349-04f5-479d-87a2-f222d4bd0751
    async def run(self) -> None:
        """
        Execute one coverage-sensing cycle:
        1. Post heartbeat
        2. Load scan config from .intent/
        3. Scan source root for untested files
        4. Leave out files that are on their way, or that have an answer
           and did not change since
        5. Post findings for new gaps
        6. Post completion report
        """
        await self.post_heartbeat()

        config = self._load_coverage_config()

        # #765/T1.3: distinguish "scanned, genuinely clean" from "couldn't
        # scan". A missing source root raises InstrumentUnavailable rather
        # than returning [] — post an instrument-unavailable observation
        # instead of a false "all files covered" all-clear.
        try:
            uncovered = self._scan_uncovered_files(config)
        except InstrumentUnavailable as exc:
            await self.post_unavailable(
                subject=_UNAVAILABLE,
                reason=str(exc),
            )
            logger.warning("TestCoverageSensor: coverage scan unavailable — %s", exc)
            return
        await self._close_could_not_look()

        if not uncovered:
            await self.post_report(
                subject="test_coverage_sensor.run.complete",
                payload={
                    "uncovered": 0,
                    "message": "All source files have test files covering their public symbols.",
                },
            )
            logger.info("TestCoverageSensor: no coverage gaps found.")
            return

        logger.info(
            "TestCoverageSensor: %d uncovered file(s) detected.", len(uncovered)
        )

        existing = await self._fetch_existing_subjects()

        answered = await self._fetch_answered(uncovered, config)

        posted = 0
        skipped = 0
        skipped_answered = 0

        for source_file in sorted(uncovered):
            subject = f"{self._artifact_type}::{self._rule_namespace}::{source_file}"
            digest = self._content_digest(source_file, config)
            if subject in existing:
                skipped += 1
                logger.debug("TestCoverageSensor: skipping already-posted %s", subject)
                continue
            if source_file in answered and answered[source_file] == digest:
                skipped_answered += 1
                continue

            await self.post_artifact_finding(
                artifact_type=self._artifact_type,
                sub_namespace=self._rule_namespace,
                identity_key_value=source_file,
                payload={
                    "rule": self._rule_namespace,
                    "file_path": source_file,
                    "source_file": source_file,
                    "content_digest": digest,
                },
            )
            posted += 1
            logger.debug("TestCoverageSensor: posted finding for %s", source_file)

        await self.post_report(
            subject="test_coverage_sensor.run.complete",
            payload={
                "uncovered": len(uncovered),
                "posted": posted,
                "skipped_dedup": skipped,
                "skipped_answered": skipped_answered,
            },
        )
        logger.info(
            "TestCoverageSensor: cycle complete — %d posted, %d skipped (dedup), "
            "%d skipped (answered, unchanged).",
            posted,
            skipped,
            skipped_answered,
        )

    # -------------------------------------------------------------------------
    # Config loader — thin wrapper around the shared policy-governed helper
    # -------------------------------------------------------------------------

    # ID: a74416e9-ec45-4398-a5ed-2e27c8df39f5
    def _load_coverage_config(self) -> dict[str, Any]:
        """
        Load scan configuration from
        .intent/enforcement/config/test_coverage.yaml.

        Delegates to shared.infrastructure.intent.test_coverage_paths so
        all config access flows through the same policy-governed helper.
        """
        return load_test_coverage_config()

    # -------------------------------------------------------------------------
    # Filesystem scan
    # -------------------------------------------------------------------------

    # ID: c1316b74-a7ed-4715-b522-df39ae6718b4
    def _scan_uncovered_files(self, config: dict[str, Any]) -> list[str]:
        """
        Walk source_root and return relative paths (from repo root) for
        Python source files that have no corresponding test file.

        Delegates to shared.infrastructure.intent.test_coverage_paths
        .uncovered_source_files — same helper is used by TestRunnerSensor
        to build current_subjects for the `python::test.runner.missing`
        quarantine drain (ADR-072 D5).
        """
        return uncovered_source_files(self._repo_root, config)

    # -------------------------------------------------------------------------
    # Blackboard helpers
    # -------------------------------------------------------------------------

    async def _close_could_not_look(self) -> None:
        """The scan works again: what said that it could not look is over."""
        from body.services.service_registry import service_registry

        svc = await service_registry.get_blackboard_service()
        await svc.adjudicate_indeterminate_findings(
            subject_prefix=_UNAVAILABLE,
            current_violation_subjects=set(),
            resolved_by="test_coverage_sensor",
        )

    # ID: 6045bb50-ef1d-4c28-a6f1-8528937303fa
    async def _fetch_existing_subjects(self) -> set[str]:
        """
        Fetch active `python::test.coverage::*` subjects from the Blackboard.
        Dedup is by subject content across all workers, not by this
        worker's UUID — prevents re-posting across daemon restarts.
        ADR-091 D2 canonical format: keys are
        `<artifact_type>::<rule_namespace>::%`.
        """
        from body.services.service_registry import service_registry

        svc = await service_registry.get_blackboard_service()
        return await svc.fetch_active_finding_subjects_by_prefix(
            f"{self._artifact_type}::{self._rule_namespace}::%"
        )

    async def _fetch_answered(
        self, source_files: list[str], config: dict[str, Any]
    ) -> dict[str, str | None]:
        """The files whose answer from TestRunnerSensor still stands, with the
        content digest they had when they were last handed on.

        An answer that waits for the governor or for a proposal stands too. A
        failure counts like a missing test: without that, a failing test file
        was run again every ten minutes and its failure posted each time.
        """
        from body.services.service_registry import service_registry

        svc = await service_registry.get_blackboard_service()
        missing = await svc.fetch_active_finding_subjects_by_prefix(
            f"{_ANSWER_MISSING}%"
        )
        failing = await svc.fetch_active_finding_subjects_by_prefix(
            f"{_ANSWER_FAILURE}%"
        )
        failing_test_files = {
            subject.removeprefix(_ANSWER_FAILURE).split("::", 1)[0]
            for subject in failing
        }
        standing = [
            source_file
            for source_file in source_files
            if f"{_ANSWER_MISSING}{source_file}" in missing
            or _test_file_of(source_file, config) in failing_test_files
        ]
        prefix = f"{self._artifact_type}::{self._rule_namespace}::"
        last = await svc.fetch_latest_finding_payloads(
            [f"{prefix}{source_file}" for source_file in standing]
        )
        return {
            source_file: last.get(f"{prefix}{source_file}", {}).get("content_digest")
            for source_file in standing
        }

    def _content_digest(self, source_file: str, config: dict[str, Any]) -> str | None:
        """Digest of the source and its test file together; None when there is
        no test file, because then there is nothing to run again."""
        test_file = _test_file_of(source_file, config)
        if test_file is None:
            return None
        try:
            test_bytes = (self._repo_root / test_file).read_bytes()
            source_bytes = (self._repo_root / source_file).read_bytes()
        except FileNotFoundError:
            return None
        digest = hashlib.sha256(hashlib.sha256(source_bytes).digest())
        digest.update(test_bytes)
        return digest.hexdigest()


def _test_file_of(source_file: str, config: dict[str, Any]) -> str | None:
    try:
        return source_to_test_path(source_file, config)
    except ValueError:
        return None
