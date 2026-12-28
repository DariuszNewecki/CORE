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


# ID: c4c03bb7-15cd-4b58-a60f-20c4e0ae3f5a
def test_parse_ledger_seed():
    from shared.infrastructure.repositories.db.ledger_seed import parse_ledger_seed

    schema_text = "\n".join(
        [
            "-- some preamble",
            "-- CORE-LEDGER-SEED-BEGIN",
            "INSERT INTO core.system_config (id) VALUES (gen_random_uuid());",
            "INSERT INTO core._migrations (id, reconciled) VALUES ('seed-0001', false);",
            "INSERT INTO core._migrations (id, reconciled) VALUES ('seed-0002', false);",
            "INSERT INTO core._migrations (id, reconciled) VALUES ('o''brien', false);",
            "-- CORE-LEDGER-SEED-END",
            "-- trailing content",
        ]
    )

    result = parse_ledger_seed(schema_text)

    assert result == ["seed-0001", "seed-0002", "o'brien"]


from shared.infrastructure.repositories.db.ledger_seed import (
    _HEADER,
    strip_ledger_seed,
)


# ID: b4e9ebf2-1ebb-4537-8425-1a7ebb571bd5
def test_strip_ledger_seed():
    schema = "CREATE TABLE t (id INT);\n"
    seed = (
        _HEADER.strip()
        + "\n-- some seed statements\nINSERT INTO t VALUES (1);\n"
        + SEED_END
        + "\n"
    )
    schema_text = schema + "\n" + seed + "\nCREATE INDEX idx_t ON t(id);\n"

    result = strip_ledger_seed(schema_text)

    assert _HEADER.strip() not in result
    assert SEED_END not in result
    assert "INSERT INTO t VALUES (1);" not in result
    assert result == schema + "CREATE INDEX idx_t ON t(id);\n"

    # No seed block present: text is returned unchanged.
    assert strip_ledger_seed(schema) == schema
