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


from body.atomic.validation_details import could_not_run


# ID: c63509ef-7468-44e9-8169-57531927945d
def test_could_not_run() -> None:
    # Judged exit codes with a non-timeout status: the change was actually judged.
    assert could_not_run({"status": "ok", "exit_code": 1}) is False
    assert could_not_run({"status": "ok", "exit_code": 2}) is False
    assert could_not_run({"status": "failed", "exit_code": 1}) is False
    assert could_not_run({"status": "failed", "exit_code": 2}) is False

    # Timeout: the sandbox did not start it / it timed out -> could not run.
    assert could_not_run({"status": "timeout", "exit_code": 1}) is True
    assert could_not_run({"status": "timeout", "exit_code": 2}) is True
    assert could_not_run({"status": "timeout", "exit_code": 0}) is True
    assert could_not_run({"status": "timeout"}) is True

    # Exit codes outside the judged set (pytest itself broke, sandbox error, etc.).
    assert could_not_run({"status": "ok", "exit_code": 0}) is True
    assert could_not_run({"status": "ok", "exit_code": 3}) is True
    assert could_not_run({"status": "ok", "exit_code": 4}) is True
    assert could_not_run({"status": "ok", "exit_code": 5}) is True
    assert could_not_run({"status": "ok", "exit_code": None}) is True
    assert could_not_run({"status": "ok"}) is True

    # Missing status but a judged exit code -> not a could-not-run case.
    assert could_not_run({"exit_code": 1}) is False
    assert could_not_run({"exit_code": 2}) is False

    # Empty data -> exit code absent, not in judged codes -> could not run.
    assert could_not_run({}) is True

    # Non-standard status with a judged exit code is still judged.
    assert could_not_run({"status": "error", "exit_code": 1}) is False
    assert could_not_run({"status": "error", "exit_code": 0}) is True


from body.atomic.validation_details import describe_test_failure


# ID: e62348b3-0227-45bf-98b6-8ba5c68be707
def test_describe_test_failure():
    # Case 1: output present — summary then stripped output
    result = describe_test_failure(
        {"error": "2 failed", "stdout": "FAILED test_x.py::test_a\n"}
    )
    assert result == "2 failed\n\nFAILED test_x.py::test_a"

    # Case 2: output whitespace-only is stripped away -> treated as empty (not keep_end)
    result = describe_test_failure({"error": "boom", "stdout": "   \n\t  "})
    assert result == "boom"

    # Case 3: output missing -> summary only
    result = describe_test_failure({"error": "boom"})
    assert result == "boom"

    # Case 4: error missing and output missing -> default error message
    result = describe_test_failure({})
    assert result == "the tests did not pass"

    # Case 5: error empty string and output present -> default error message plus output
    result = describe_test_failure({"error": "", "stdout": "traceback here"})
    assert result == "the tests did not pass\n\ntraceback here"

    # Case 6: error None and output present -> default error message plus output
    result = describe_test_failure({"error": None, "stdout": "traceback here"})
    assert result == "the tests did not pass\n\ntraceback here"

    # Case 7: error non-string object -> coerced with str()
    result = describe_test_failure({"error": 42})
    assert result == "42"

    # Case 8: output non-string object -> coerced with str()
    result = describe_test_failure({"error": "e", "stdout": 123})
    assert result == "e\n\n123"

    # Case 9: output None -> summary only (early return path)
    result = describe_test_failure({"error": "only error", "stdout": None})
    assert result == "only error"

    # Case 10: very long output -> capped keeping the END of the combined string
    long_output = "HEAD_" + ("x" * 5000) + "_TAIL"
    result = describe_test_failure({"error": "long", "stdout": long_output})
    assert result.endswith("_TAIL")
    assert len(result) < len("long\n\n" + long_output)
    # keep_end=True: the head of the combined string is truncated away,
    # so neither the summary nor HEAD_ survives
    assert "HEAD_" not in result
    assert not result.startswith("long")
    assert not result.startswith("x")

    # Case 11: very long error with no output -> capped with default keep_end=False (head kept)
    long_error = "E_" + ("y" * 5000) + "_END"
    result = describe_test_failure({"error": long_error})
    assert result.startswith("E_")
    assert len(result) < len(long_error)
    assert not result.endswith("_END")


from body.atomic.validation_details import failure_message


# ID: ea38a903-32df-4013-8887-ff51c3813ed3
def test_failure_message():
    import body.atomic.validation_details as vd

    # Normal case: order preserved, one "check: text" line per detail, joined by newline.
    result = failure_message({"alpha": "first text", "beta": "second text"})
    assert result == "alpha: first text\nbeta: second text"

    # Single entry.
    assert failure_message({"only": "one"}) == "only: one"

    # Empty details -> empty string (join of nothing).
    assert failure_message({}) == ""

    # The result must be routed through capped().
    calls = []

    # ID: 82912e6c-b45f-426c-a561-4694e352d19b
    def fake_capped(text):
        calls.append(text)
        return text

    original_capped = vd.capped
    vd.capped = fake_capped
    try:
        details = {"check_a": "boom", "check_b": "bang"}
        out = failure_message(details)
    finally:
        vd.capped = original_capped

    assert calls == ["check_a: boom\ncheck_b: bang"]
    assert out == "check_a: boom\ncheck_b: bang"

    # capped() truncating result is propagated.
    vd.capped = lambda text: text[:5]
    try:
        assert failure_message({"check": "very long text"}) == "check"
    finally:
        vd.capped = original_capped
