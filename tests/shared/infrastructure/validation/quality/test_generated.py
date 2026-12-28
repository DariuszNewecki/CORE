from __future__ import annotations

from shared.infrastructure.validation.quality import QualityChecker


# ID: b623f21f-175d-4749-a90d-769494afc8c3
def test_QualityChecker():
    checker = QualityChecker()
    code = (
        "def foo():\n"
        "    # FUTURE: implement this properly\n"
        "    x = 1  # normal comment\n"
        "    y = 2  # PENDING review\n"
    )

    violations = checker.check_for_todo_comments(code)

    assert len(violations) == 2
    assert violations[0]["rule"] == "clarity.no_todo_comments"
    assert violations[0]["line"] == 2
    assert violations[0]["severity"] == "warning"
    assert "FUTURE" in violations[0]["message"]
    assert violations[1]["line"] == 4
    assert "PENDING" in violations[1]["message"]
