# src/shared/models/dead_code_baseline.py

"""The dead-code baseline's entries: which vulture findings the law tolerates.

Each entry names a symbol ("src/path.py::name"), why it stays, and, when its
fate is still open, the date it must be decided by (``until``). An entry
whose ``until`` has passed no longer suppresses its finding, so the date
blocks by itself instead of waiting to be remembered. An entry without
``until`` is a symbol that is used in a way vulture cannot see.

Read by the dead-code check (what to suppress) and by the law warnings
(what a change to the baseline weakens), so both read it the same way.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
# ID: 4c1d7b2e-8a3f-4e6b-9d15-2f7a0c9e8b31
class BaselineEntry:
    """One tolerated dead-code finding."""

    symbol: str
    reason: str
    until: dt.date | None


# ID: 9e2a6f4d-1b7c-4d38-a5e9-6c3b8f0d2a17
def parse_baseline(doc: Any) -> dict[str, BaselineEntry]:
    """{symbol: entry} from the baseline document; ValueError when malformed."""
    entries = doc.get("baseline") if isinstance(doc, dict) else None
    if not isinstance(entries, list):
        raise ValueError("'baseline' must be a list")
    out: dict[str, BaselineEntry] = {}
    for raw in entries:
        if not isinstance(raw, dict) or not raw.get("symbol") or not raw.get("reason"):
            raise ValueError(f"entry needs 'symbol' and 'reason': {raw!r}")
        until = raw.get("until")
        if isinstance(until, str):
            until = dt.date.fromisoformat(until)
        if until is not None and not isinstance(until, dt.date):
            raise ValueError(f"{raw['symbol']}: 'until' must be a date")
        symbol = str(raw["symbol"])
        out[symbol] = BaselineEntry(symbol, str(raw["reason"]), until)
    return out


# ID: 3b8f1e6a-7d2c-4a95-b0e4-5f9c2d7a1e68
def tolerated(entries: dict[str, BaselineEntry], today: dt.date) -> set[str]:
    """The symbols whose finding is still suppressed on *today*."""
    return {e.symbol for e in entries.values() if e.until is None or today <= e.until}
