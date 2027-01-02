# src/body/services/governor_inbox.py
"""What waits for the governor: the one definition (CORE-REQ-004, #1713, #1782).

Every screen that counts or lists it reads this module: the dashboard and the
ObserverWorker (`GOVERNOR_INBOX_SQL`), `GET /v1/lane` and `core-admin runtime
status`. They count subjects, not rows, because a subject with several rows is
still one thing to decide.
"""

from __future__ import annotations

import json
from typing import Any


# A finding that a person closes and that is not closed. `open` and `claimed`
# count as much as `indeterminate`: an alarm is posted as `open`.
WAITS_FOR_GOVERNOR = """(
    entry_type = 'finding'
    AND resolution_mechanism = 'human'
    AND status IN ('open', 'claimed', 'indeterminate')
)"""

# The part of it that the assisted lane may hand to an outside AI: delegated,
# and about a file that a patch can change. An alarm is neither.
LANE_WORK = """(
    entry_type = 'finding'
    AND resolution_mechanism = 'human'
    AND status = 'indeterminate'
    AND COALESCE(
        payload->>'file_path', payload->>'source_file', payload->>'file', ''
    ) <> ''
)"""

GOVERNOR_INBOX_SQL = f"""
SELECT
    COUNT(DISTINCT subject) AS governor_inbox,
    MIN(created_at) AS oldest_delegate
FROM core.blackboard_entries
WHERE {WAITS_FOR_GOVERNOR}
"""

# One item per subject: its oldest row, and how many rows the subject has. The
# item is work for the lane when any of its rows is.
GOVERNOR_INBOX_ITEMS_SQL = f"""
SELECT DISTINCT ON (subject)
    id, subject, payload, created_at, status,
    COUNT(*) OVER (PARTITION BY subject) AS copies,
    BOOL_OR({LANE_WORK}) OVER (PARTITION BY subject) AS for_lane
FROM core.blackboard_entries
WHERE {WAITS_FOR_GOVERNOR}
ORDER BY subject, {LANE_WORK} DESC, created_at ASC
"""


# ID: 5b54d7b4-9d3d-4950-ab07-d56b667bc3e5
def close_command(entry_id: str) -> str:
    """The command with which the governor closes an inbox item."""
    return f'core-admin workers resolve {entry_id} --reason "<why>"'


# ID: 4258e126-5757-4c5f-979a-1f4dd3044d5e
def inbox_item(row: Any) -> dict[str, Any]:
    """One row of ``GOVERNOR_INBOX_ITEMS_SQL`` as an inbox item."""
    payload = row.payload
    if isinstance(payload, str):
        payload = json.loads(payload)
    return {
        "id": str(row.id),
        "subject": row.subject,
        "payload": payload or {},
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "status": row.status,
        "copies": row.copies,
        "for_lane": row.for_lane,
        "close_command": close_command(str(row.id)),
    }
