from __future__ import annotations

from shared.infrastructure.repositories.db import schema_dump as schema_dump_module
from shared.infrastructure.repositories.db.schema_dump import normalise_schema_dump


# ID: cc862096-4bf1-4f8b-9862-92a9c54510c3
def test_normalise_schema_dump():
    dump = "\n".join(
        [
            "-- comment line",
            "SET statement_timeout = 0;",
            "SELECT pg_catalog.set_config('search_path', '', false);",
            "\\restrict abc123",
            "CREATE TABLE users (id int);",
            "",
            "   ",
            "CREATE TABLE orders (id int);",
            schema_dump_module.SEED_BEGIN,
            "INSERT INTO users VALUES (1);",
            schema_dump_module.SEED_END,
            "ALTER TABLE users ADD CONSTRAINT pk PRIMARY KEY (id);",
            "\\unrestrict abc123",
        ]
    )

    result = normalise_schema_dump(dump)

    assert result == [
        "CREATE TABLE users (id int);",
        "CREATE TABLE orders (id int);",
        "ALTER TABLE users ADD CONSTRAINT pk PRIMARY KEY (id);",
    ]


from shared.infrastructure.repositories.db.schema_dump import diff_schema_dumps


# ID: 4663d4d5-7890-4c84-8ef9-8255170c6c5c
def test_diff_schema_dumps():
    expected = ["CREATE TABLE users (", "  id int", ");"]
    actual = ["CREATE TABLE users (", "  id bigint", ");"]

    lines = diff_schema_dumps(
        expected, actual, expected_label="expected.sql", actual_label="actual.sql"
    )

    assert lines[0] == "--- expected.sql"
    assert lines[1] == "+++ actual.sql"
    assert "@@" in "".join(lines)
    assert "-  id int" in lines
    assert "+  id bigint" in lines
    assert (
        diff_schema_dumps(
            expected, expected, expected_label="same", actual_label="same"
        )
        == []
    )
