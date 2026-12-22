# src/body/sandbox/evidence.py
"""
Which isolation makes a result of candidate code evidence (review F1, #1609).

``service``: always. The code ran under an account that holds nothing.

``local``: only on a host whose root-owned principals file says ``mode: solo``
(governor 2026-12-22). There the owner, the assistant and CORE are one OS
account, so running the code as that account gives it nothing its author did
not already have. The file alone decides: never CORE_SANDBOX_MODE, a request
or ``.intent/``. A host with separate accounts, and one whose file is missing
or refused, still needs ``service``.

A result accepted this way always carries ``LOCAL_EVIDENCE_NOTE``: on the
validation run, the proposal and what the approver sees.
"""

from __future__ import annotations

from shared.infrastructure.principal_binding import SOLO, load_principal_binding


SERVICE = "service"
LOCAL = "local"

LOCAL_EVIDENCE_NOTE = (
    "The change's code ran under the owner's account while CORE checked it, "
    "not in the separate sandbox service (solo mode)"
)


# ID: 8838220f-9548-486e-acf5-49b487d7e49b
def is_evidence(isolation: str | None) -> bool:
    """May a result produced under *isolation* count on this host?"""
    if isolation == SERVICE:
        return True
    if isolation != LOCAL:
        return False
    binding = load_principal_binding()
    return binding.error is None and binding.mode == SOLO


# ID: 717df4ab-b6ef-4e2a-b790-b8317b6c5f8b
def evidence_problem(isolation: str | None) -> str | None:
    """Why a result produced under *isolation* does not count, or None."""
    if is_evidence(isolation):
        return None
    return (
        f"candidate code ran with isolation {isolation!r}, not {SERVICE!r}: "
        "without the sandbox service's walls its result is not evidence (F1). "
        f"Only a root-owned principals file that says 'mode: {SOLO}' accepts "
        f"{LOCAL!r}"
    )


# ID: 524fa742-928b-42c3-8ac1-340846bc27cf
def evidence_note(*isolations: str | None) -> str | None:
    """What the approver must be told about these runs, or None."""
    if LOCAL in isolations and is_evidence(LOCAL):
        return LOCAL_EVIDENCE_NOTE
    return None
