"""#1483 — the schema gate's probes run at every service start.

The 20260722_active_finding_dedup.sql probe also checked every blackboard row
(``to_jsonb(t) ->> 'last_seen_at'``): 32 s on 4M rows per process, and with
all units starting at once, startup passed systemd's watchdog. The NOT NULL
check on the column already proves what the row scan did.
"""

from __future__ import annotations

from shared.infrastructure.repositories.db.manifest import load_manifest


def test_dedup_probe_reads_the_catalog_not_the_rows() -> None:
    verify = load_manifest().entry("20260722_active_finding_dedup.sql").verify
    assert verify is not None
    assert "is_nullable = 'NO'" in verify
    assert "from core.blackboard_entries" not in verify
