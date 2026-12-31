from __future__ import annotations

from body.atomic.validation_details import DETAIL_MAX_CHARS, capped


# ID: a8dec868-db83-43ba-84d7-da78ed650f3f
def test_capped():
    # Short text is returned unchanged (but stripped).
    assert capped("  hello  ") == "hello"
    assert capped("") == ""

    # Exactly at the limit: no truncation, no marker.
    exact = "a" * DETAIL_MAX_CHARS
    assert capped(exact) == exact
    assert capped("  " + exact + "  ") == exact

    # Over the limit, keep_start (default): prefix + marker.
    over = "a" * (DETAIL_MAX_CHARS + 10)
    result = capped(over)
    assert result == "a" * DETAIL_MAX_CHARS + "\n..."
    assert result.startswith("a" * DETAIL_MAX_CHARS)
    assert result.endswith("\n...")

    # Over the limit with whitespace: stripped before measuring/cutting.
    result = capped("  " + over + "  ")
    assert result == "a" * DETAIL_MAX_CHARS + "\n..."
    assert len(result) == DETAIL_MAX_CHARS + len("\n...")

    # Over the limit, keep_end=True: marker + suffix.
    tail_text = "b" * (DETAIL_MAX_CHARS + 5)
    result = capped(tail_text, keep_end=True)
    assert result == "...\n" + "b" * DETAIL_MAX_CHARS
    assert result.startswith("...\n")
    assert result.endswith("b" * DETAIL_MAX_CHARS)
    assert len(result) == len("...\n") + DETAIL_MAX_CHARS

    # keep_end=True on short text behaves like the normal early return.
    assert capped("  short  ", keep_end=True) == "short"

    # keep_end=True guards the boundary exactly at the limit.
    assert capped(exact, keep_end=True) == exact


from body.atomic.validation_details import describe_findings


# ID: 4234c2c8-14aa-435c-bf43-cea34d029370
def test_describe_findings():
    # Dict finding with file path, line number, and sample issues in context.
    dict_finding = {
        "file_path": "a.py",
        "line_number": 10,
        "check_id": "R1",
        "message": "bad thing",
        "context": {"sample_issues": ["issue one", "issue two"]},
    }

    # Object finding without a line number and without a file path.
    # ID: 6f44968e-48c3-4e30-85d9-3fbdfe9efccb
    class Finding:
        file_path = None
        line_number = 0
        check_id = "R2"
        message = "other thing"
        context = None

    obj_finding = Finding()

    result = describe_findings([dict_finding, obj_finding])

    expected_lines = [
        "a.py:10 [R1] bad thing",
        "  issue one",
        "  issue two",
        "(no file) [R2] other thing",
    ]
    assert result == "\n".join(expected_lines)

    # Empty list returns an empty string.
    assert describe_findings([]) == ""

    # Findings beyond the cap are truncated with a summary line.
    many = [
        {
            "file_path": f"f{i}.py",
            "line_number": i,
            "check_id": "C",
            "message": "m",
        }
        for i in range(1, 26)
    ]
    capped_result = describe_findings(many)
    lines = capped_result.split("\n")
    assert lines[0] == "f1.py:1 [C] m"
    assert lines[-1] == "... and 5 more"
    assert "f25.py:25 [C] m" not in capped_result


from body.atomic.validation_details import nothing_executed


# ID: 20bd886a-52e5-46b1-9415-89a2bfd879dd
def test_nothing_executed():
    # Normal case: status "not_run" and exit code 0 -> nothing executed
    assert nothing_executed({"status": "not_run", "exit_code": 0}) is True
    # Normal case with the other allowed exit code (5) -> also nothing executed
    assert nothing_executed({"status": "not_run", "exit_code": 5}) is True

    # Failure case: status is "not_run" but exit code is not allowed
    assert nothing_executed({"status": "not_run", "exit_code": 1}) is False
    assert nothing_executed({"status": "not_run", "exit_code": 2}) is False

    # Failure case: exit code is allowed but status is not "not_run"
    assert nothing_executed({"status": "passed", "exit_code": 0}) is False
    assert nothing_executed({"status": "failed", "exit_code": 5}) is False

    # Failure case: both mismatched
    assert nothing_executed({"status": "failed", "exit_code": 1}) is False

    # Failure case: missing keys (data.get returns None)
    assert nothing_executed({}) is False
    assert nothing_executed({"status": "not_run"}) is False
    assert nothing_executed({"exit_code": 0}) is False

    # Failure case: None values explicitly
    assert nothing_executed({"status": None, "exit_code": 0}) is False
    assert nothing_executed({"status": "not_run", "exit_code": None}) is False


from body.atomic.validation_details import passed_what_was_asked


# ID: 1df324ce-1368-40a1-b2d7-bfff35638cf6
def test_passed_what_was_asked():
    # Normal case: status is exactly "passed"
    assert passed_what_was_asked({"status": "passed"}) is True

    # Failure/partial statuses must not count as passing
    assert passed_what_was_asked({"status": "partial"}) is False
    assert passed_what_was_asked({"status": "failed"}) is False
    assert passed_what_was_asked({"status": "error"}) is False

    # Missing key results in None != "passed"; also guard type/strictness
    assert passed_what_was_asked({}) is False

    # Non-string values must not be treated as passed
    assert passed_what_was_asked({"status": None}) is False
    assert passed_what_was_asked({"status": 1}) is False
    assert passed_what_was_asked({"status": True}) is False
