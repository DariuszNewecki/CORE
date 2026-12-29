from __future__ import annotations

from shared.infrastructure.validation.syntax_checker import check_syntax


# ID: b313682b-8601-41a0-aa72-c9f5df1dbd11
def test_check_syntax():
    # Valid Python code yields no violations
    assert check_syntax("example.py", "x = 1\nprint(x)\n") == []

    # Non-.py files are ignored
    assert check_syntax("README.md", "x = 1") == []

    # Invalid syntax yields a single E999 violation
    violations = check_syntax("broken.py", "def f(:\n    pass\n")
    assert len(violations) == 1
    violation = violations[0]
    assert violation["rule"] == "E999"
    assert violation["severity"] == "error"
    assert isinstance(violation["line"], int)
    assert "Invalid Python syntax" in violation["message"]
