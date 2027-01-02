# src/will/workers/prompt_drift_sensor.py
# Constitutional compliance: Will-tier sensing worker. Inherits from Worker
# (shared/workers/base.py); blackboard posting routes through BlackboardPublisher.
# Baseline query routes through BlackboardQueryService (Body → allowed from Will).
# No direct DB import. No LLM calls. No file writes. ADR-134 D6.
"""
PromptDriftSensor — detects content changes in governed AI prompts.

Hashes system.txt (and user.txt when present) for every prompt listed in
governed_prompts.yaml, compares against a persisted baseline, and posts a
prompt::drift::<name> finding for any prompt whose content changed since the
last cycle. The baseline is stored as a blackboard report so the sensor
survives daemon restarts without false-drift alerts.

In an installed release CORE's own prompts come from that release, and its
promotion was the governor's review. There the sensor compares each prompt in
use with the release's commit instead: the same text is no alarm and closes an
open one, another text is an alarm that stays, and a commit that cannot be read
approves nothing. A prompt that is merged but not promoted is not in use.
"""

from __future__ import annotations

import asyncio
import hashlib
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import Any

from shared.infrastructure.bundled_prompts import (
    prompt_artifact,
    release_prompt,
    uses_release_prompts,
)
from shared.infrastructure.code_identity import (
    read_release_identity,
    release_metadata_path,
)
from shared.logger import getLogger
from shared.workers.scheduled_worker import ScheduledWorker
from will.autonomy.alarms import close_alarm


logger = getLogger(__name__)

_DRIFT = "prompt::drift::"
# One alarm for all prompts: none of them could be compared.
_RELEASE_UNREADABLE = "prompt::release_unreadable"


def _diff_file_hashes(prior: dict[str, str], current: dict[str, str]) -> list[str]:
    """Return filenames whose hash changed or that are new/removed."""
    all_keys = prior.keys() | current.keys()
    return [k for k in sorted(all_keys) if prior.get(k) != current.get(k)]


def _blob_ids(folder: Traversable, prefix: str = "") -> dict[str, str]:
    """Path inside *folder* -> git blob id, for every file under it."""
    ids: dict[str, str] = {}
    for entry in folder.iterdir():
        if entry.is_dir():
            if entry.name != "__pycache__":
                ids.update(_blob_ids(entry, f"{prefix}{entry.name}/"))
            continue
        content = entry.read_bytes()
        header = b"blob %d\0" % len(content)
        # git's own file id, not a security measure
        ids[prefix + entry.name] = hashlib.sha1(
            header + content, usedforsecurity=False
        ).hexdigest()
    return ids


# ID: f837f009-1f3c-4c9c-a5a8-411f29fa9b6a
class PromptDriftSensor(ScheduledWorker):
    """
    Sensing worker. Detects drift in governed prompt artifacts (ADR-134 D6).

    Governed prompts are listed in .intent/enforcement/config/governed_prompts.yaml.
    A drift event fires when the SHA-256 of system.txt (or user.txt) changes
    between cycles. The baseline is persisted on the blackboard so restarts
    do not cause spurious alerts.

    No LLM calls. No file writes. approval_required: false.
    """

    declaration_name = "prompt_drift_sensor"

    def __init__(self, core_context: Any = None) -> None:
        super().__init__()
        self._core_context = core_context

    # ID: 9a53bb07-a3f4-4611-878f-c527f338f8ec
    async def run(self) -> None:
        """
        Execute one drift-sensing cycle:
        1. Post heartbeat
        2. Load governed prompt list from .intent/
        3. Hash current content of each governed prompt (combined + per-file)
        4. Recover stored baseline from blackboard
        5. Post prompt::drift::<name> findings for changed prompts
        6. Persist new baseline as a blackboard report
        """
        await self.post_heartbeat()

        governed = self._load_governed_prompts()
        if not governed:
            logger.warning(
                "PromptDriftSensor: governed_prompts.yaml is empty or missing."
            )
            await self.post_report(
                subject="prompt_drift_sensor.baseline",
                payload={"hashes": {}, "file_hashes": {}, "checked": 0, "drifted": []},
            )
            return

        anchors_by_name: dict[str, list[str]] = {
            entry["name"]: entry.get("anchors", [])
            for entry in governed
            if entry.get("name")
        }

        if self._core_context is not None and uses_release_prompts(
            self._prompts_root()
        ):
            await self._compare_with_release(anchors_by_name)
            return

        git_commit = self._get_current_commit()

        current_hashes: dict[str, str] = {}
        current_file_hashes: dict[str, dict[str, str]] = {}
        for name in anchors_by_name:
            combined, per_file = self._compute_hashes(name)
            if combined is not None:
                current_hashes[name] = combined
                current_file_hashes[name] = per_file

        baseline = await self._fetch_baseline()
        prior_hashes: dict[str, str] = baseline.get("hashes", {}) if baseline else {}
        prior_file_hashes: dict[str, dict[str, str]] = (
            baseline.get("file_hashes", {}) if baseline else {}
        )

        drifted: list[str] = []
        for name, digest in current_hashes.items():
            if name in prior_hashes and prior_hashes[name] != digest:
                drifted.append(name)
                changed_files = _diff_file_hashes(
                    prior_file_hashes.get(name, {}),
                    current_file_hashes.get(name, {}),
                )
                await self.post_finding(
                    subject=f"prompt::drift::{name}",
                    payload={
                        "prompt_name": name,
                        "adr_anchor": anchors_by_name.get(name, []),
                        "previous_hash": prior_hashes[name],
                        "current_hash": digest,
                        "changed_files": changed_files,
                        "git_commit": git_commit,
                        "rule": "ai.prompt.governed_change_requires_review",
                    },
                    resolution_mechanism="human",
                )
                logger.info(
                    "PromptDriftSensor: drift detected in governed prompt '%s'.", name
                )

        await self.post_report(
            subject="prompt_drift_sensor.baseline",
            payload={
                "hashes": current_hashes,
                "file_hashes": current_file_hashes,
                "checked": len(current_hashes),
                "drifted": drifted,
            },
        )

        if not drifted:
            logger.debug(
                "PromptDriftSensor: no drift in %d governed prompt(s).",
                len(current_hashes),
            )

    async def _compare_with_release(
        self, anchors_by_name: dict[str, list[str]]
    ) -> None:
        """Alarm on each prompt in use that is not the running release's, and
        close the alarms about those that are."""
        try:
            release, changed = await asyncio.to_thread(
                self._changed_since_release, list(anchors_by_name)
            )
        except (OSError, RuntimeError, ValueError) as exc:
            await self.post_finding(
                subject=_RELEASE_UNREADABLE,
                payload={
                    "message": (
                        "CORE could not compare the AI texts in use with the running "
                        f"release, so none of them counts as approved: {exc}"
                    ),
                    "rule": "ai.prompt.governed_change_requires_review",
                },
                resolution_mechanism="human",
            )
            return

        short = release[:12]
        for name, files in changed.items():
            if not files:
                continue
            await self.post_finding(
                subject=f"{_DRIFT}{name}",
                payload={
                    "message": (
                        f"The AI text '{name}' in use differs from the running "
                        f"release {short}: {', '.join(files)}. Nobody approved it."
                    ),
                    "prompt_name": name,
                    "adr_anchor": anchors_by_name[name],
                    "changed_files": files,
                    "git_commit": release,
                    "rule": "ai.prompt.governed_change_requires_review",
                },
                resolution_mechanism="human",
            )
        for subject in await self._open_alarms():
            name = subject.removeprefix(_DRIFT)
            if subject == _RELEASE_UNREADABLE:
                reason = f"the running release {short} can be read again"
            elif changed.get(name) == []:
                reason = (
                    f"the text in use is the one of the running release {short}, "
                    "approved with its promotion"
                )
            else:
                continue
            await close_alarm(
                subject,
                reason=reason,
                resolved_by=self.declaration_name,
                evidence={"release": release},
            )

        # The baseline goes on: an older release, after a rollback, reads it.
        hashes = {name: self._compute_hashes(name) for name in changed}
        await self.post_report(
            subject="prompt_drift_sensor.baseline",
            payload={
                "hashes": {n: h for n, (h, _) in hashes.items() if h is not None},
                "file_hashes": {n: f for n, (h, f) in hashes.items() if h is not None},
                "checked": len(changed),
                "drifted": [name for name, files in changed.items() if files],
                "release": release,
            },
        )

    def _changed_since_release(
        self, names: list[str]
    ) -> tuple[str, dict[str, list[str]]]:
        """The running release's commit, and per prompt in use the files that
        differ from that commit. Raises when the release cannot be read."""
        release = read_release_identity(release_metadata_path()).split(":")[1]
        git = self._core_context.git_service
        root = self._prompts_root()
        folder = root.relative_to(git.repo_path).as_posix()
        committed = git.ls_tree_blobs(release, folder)
        if not committed:
            raise ValueError(f"commit {release} has no {folder}")
        changed: dict[str, list[str]] = {}
        for name in names:
            artifact = prompt_artifact(root, name)
            in_use = _blob_ids(artifact) if artifact.is_dir() else {}
            prefix = f"{folder}/{name}/"
            approved = {
                path.removeprefix(prefix): blob
                for path, blob in committed.items()
                if path.startswith(prefix)
            }
            if not in_use and not approved:
                logger.warning("PromptDriftSensor: no prompt '%s' in use.", name)
                continue
            changed[name] = _diff_file_hashes(approved, in_use)
        return release, changed

    async def _open_alarms(self) -> set[str]:
        from body.services.blackboard_service import BlackboardQueryService

        return await BlackboardQueryService().fetch_open_finding_subjects_by_prefix(
            "prompt::%"
        )

    def _prompts_root(self) -> Path:
        from shared.path_resolver import PathResolver

        return PathResolver(self._core_context.git_service.repo_path).prompts_dir

    def _load_governed_prompts(self) -> list[dict[str, Any]]:
        from shared.infrastructure.intent.intent_repository import get_intent_repository

        try:
            doc = get_intent_repository().load_policy(
                "enforcement/config/governed_prompts"
            )
            return doc.get("governed_prompts", [])
        except Exception as exc:
            logger.error(
                "PromptDriftSensor: could not load governed_prompts.yaml: %s", exc
            )
            return []

    def _compute_hashes(self, prompt_name: str) -> tuple[str | None, dict[str, str]]:
        """Return (combined SHA-256, per-file SHA-256 map) for *prompt_name*.

        The combined hash covers system.txt, user.txt, and model.yaml (ADR-134)
        and is used for drift detection. The per-file map is stored in the
        baseline so that changed_files can be reported accurately on the next
        drift cycle.
        """
        root = self._prompts_root()
        prompt_dir = release_prompt(root, prompt_name) or root / prompt_name
        if not prompt_dir.is_dir():
            logger.warning(
                "PromptDriftSensor: prompt directory not found: %s", prompt_dir
            )
            return None, {}

        combined = hashlib.sha256()
        per_file: dict[str, str] = {}
        for filename in ("system.txt", "user.txt", "model.yaml"):
            candidate = prompt_dir / filename
            if candidate.is_file():
                content = candidate.read_bytes()
                combined.update(filename.encode())
                combined.update(content)
                per_file[filename] = hashlib.sha256(content).hexdigest()

        if not per_file:
            return None, {}
        return combined.hexdigest(), per_file

    def _get_current_commit(self) -> str:
        """Return HEAD commit hash, or 'unknown' if git is unavailable."""
        try:
            return self._core_context.git_service.get_current_commit()
        except Exception:
            return "unknown"

    async def _fetch_baseline(self) -> dict[str, Any] | None:
        from body.services.blackboard_service import BlackboardQueryService

        try:
            svc = BlackboardQueryService()
            return await svc.fetch_latest_report_payload("prompt_drift_sensor.baseline")
        except Exception as exc:
            logger.warning("PromptDriftSensor: could not fetch baseline: %s", exc)
            return None
