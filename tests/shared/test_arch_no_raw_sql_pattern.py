"""arch.no_raw_sql_in_routes ignores SQL words inside identifiers (#1517).

Proof run 12: bitcart/bitcart @d593a3f2 api/views/manage.py:41 was reported.
The second group had no word boundaries, so "set" matched inside "settings",
and (?i) let Python's dict .update() count as UPDATE.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[2]
PACK = ROOT / "src/shared/_packs/architectural_boundaries.yaml"


def _pattern() -> str:
    doc = yaml.safe_load(PACK.read_text())
    [pattern] = doc["enforcement_mappings"]["arch.no_raw_sql_in_routes"]["params"][
        "forbidden_patterns"
    ]
    return pattern


@pytest.mark.parametrize(
    "line",
    [
        'cur.execute("UPDATE users SET name = %s WHERE id = %s")',
        'db.execute("SELECT id FROM orders")',
        'sql = "INSERT INTO items (a) VALUES (1)"',
        'conn.execute("DELETE FROM sessions WHERE expired")',
        'q = "update users set active = false"',
    ],
)
# ID: 6b0f4f7e-3d8a-4c55-9a43-2f7d0c6e1b19
def test_raw_sql_is_found(line: str) -> None:
    assert re.search(_pattern(), line, re.MULTILINE)


@pytest.mark.parametrize(
    "line",
    [
        # the proof-run case, bitcart api/views/manage.py:41
        "    policies.update(admin_url=settings.admin_url, ...)",
        "config.update(reset_token=None)",
        "selected = select_fromage(item)",
    ],
)
# ID: 0d5a8e21-7c4b-4f6e-8b39-5e2a91c7d460
def test_sql_words_inside_identifiers_are_not_found(line: str) -> None:
    assert not re.search(_pattern(), line, re.MULTILINE)
