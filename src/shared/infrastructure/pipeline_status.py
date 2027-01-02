# src/shared/infrastructure/pipeline_status.py
"""core-pipeline's status file: where it is, and what it says waits for approval.

core-pipeline (infra/core-pipeline, as core-runner) writes the file on every
run; everyone can read it. Read-only here.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path


PIPELINE_STATUS = Path("/var/lib/core-pipeline/status.json")

# The same limit as in infra/scripts/core_alert_check.py, which runs without CORE.
STALL_AFTER = timedelta(minutes=15)

_WAITING = "waiting for approval"
# States that say that no promotion waits for an approval. Any other one, such
# as "error" or "rate limited", says nothing about it.
_NOT_WAITING = ("idle", "waiting for CI", "retrying", "deploying")


@dataclass(frozen=True)
# ID: 3828119c-ebd5-4b24-8aca-ed71b12a1942
class PromotionsWaiting:
    """The commits that wait for the approval of their promotion. ``problem``
    says why the file does not tell; ``note`` why there is nothing to read."""

    commits: tuple[str, ...] = ()
    problem: str | None = None
    note: str | None = None


# ID: b88a4e6c-0823-4ffb-9dc8-fe7981ae5e10
def promotions_waiting(path: Path, now: datetime) -> PromotionsWaiting:
    """What *path* says at *now*; never raises."""
    try:
        if not path.parent.is_dir():
            return PromotionsWaiting(
                note="This installation has no core-pipeline, so it has no promotions."
            )
        status = json.loads(path.read_text(encoding="utf-8"))
        # While "retrying" this is the time of the next try, so it can lie ahead.
        age = now - datetime.fromisoformat(status["at"])
        state = status["state"]
        waiting_on = status.get("waiting_on")
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        return PromotionsWaiting(
            problem=f"core-pipeline's status cannot be read ({type(exc).__name__})."
        )
    if age > STALL_AFTER:
        return PromotionsWaiting(
            problem=f"core-pipeline's status is too old: {status['at']}."
        )
    if state in _NOT_WAITING:
        return PromotionsWaiting()
    if state != _WAITING or not isinstance(waiting_on, list) or not waiting_on:
        return PromotionsWaiting(
            problem=f"core-pipeline's state does not tell what waits: {state}."
        )
    return PromotionsWaiting(commits=tuple(map(str, waiting_on)))
