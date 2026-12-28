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


# ID: 9b7b57dc-6ff2-45ef-bc9f-fdac349c6ca5
def test_QualityChecker_check_for_todo_comments():
    checker = QualityChecker.__new__(QualityChecker)

    code = "x = 1\ny = 2  # FUTURE: clean this up\nz = 3  # PENDING review\nw = 4  # normal comment"

    violations = QualityChecker.check_for_todo_comments(checker, code)

    assert isinstance(violations, list)
    assert len(violations) == 2

    first, second = violations
    assert first == {
        "rule": "clarity.no_todo_comments",
        "message": "Unresolved 'FUTURE: clean this up' on line 2",
        "line": 2,
        "severity": "warning",
    }
    assert second == {
        "rule": "clarity.no_todo_comments",
        "message": "Unresolved 'PENDING review' on line 3",
        "line": 3,
        "severity": "warning",
    }
