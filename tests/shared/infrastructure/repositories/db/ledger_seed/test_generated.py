from __future__ import annotations

from shared.infrastructure.repositories.db.ledger_seed import (
    SEED_BEGIN,
    SEED_END,
    SINGLETON_ROWS,
    render_ledger_seed,
)


# ID: 97516e6c-4efc-4403-a319-a354c0481911
def test_render_ledger_seed():
    result = render_ledger_seed(["0001_init", "0002_add_users"])

    assert SEED_BEGIN in result
    assert SEED_END in result
    assert SINGLETON_ROWS in result
    assert (
        "INSERT INTO core._migrations (id, reconciled) VALUES ('0001_init', false);"
        in result
    )
    assert (
        "INSERT INTO core._migrations (id, reconciled) VALUES ('0002_add_users', false);"
        in result
    )
    assert result.endswith("\n")
