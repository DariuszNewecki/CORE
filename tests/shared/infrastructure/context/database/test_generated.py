from __future__ import annotations

from shared.infrastructure.context.database import ContextDatabase


# ID: 0cc707bb-d9ca-452c-a895-a977275bde5d
def test_ContextDatabase():
    db = ContextDatabase()
    assert db.db is None
