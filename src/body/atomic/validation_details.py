# src/body/atomic/validation_details.py

"""Why a check of ``assisted.validate_diff`` failed, in words (#1684).

The verdict map says only which check failed. These helpers keep what the
check itself reported (the findings that remain, ruff's output, pytest's
failure report), capped, so that the author of the change and a person
reading the run see the same reason. They decide no verdict.

A failed check is one of two kinds, and the caller needs to know which:
the change is wrong, or the check could not run. ``could_not_run`` answers
that for a test run.
"""

from __future__ import annotations

from typing import Any


DETAIL_MAX_CHARS = 4000
_MAX_FINDINGS = 20

# pytest's exit codes: 1 = tests failed, 2 = interrupted (a test module that
# does not import), 0 and 5 = nothing failed. Everything else, -1 for "no exit
# code" included, means that pytest never got as far as judging the change.
_JUDGED_EXIT_CODES = (1, 2)
_NOTHING_EXECUTED_EXIT_CODES = (0, 5)


# ID: 8ec8c3db-2942-4525-b422-1b0d60958bc8
def capped(text: str, *, keep_end: bool = False) -> str:
    """*text* within ``DETAIL_MAX_CHARS``; a cut is marked."""
    text = text.strip()
    if len(text) <= DETAIL_MAX_CHARS:
        return text
    if keep_end:
        return "...\n" + text[-DETAIL_MAX_CHARS:]
    return text[:DETAIL_MAX_CHARS] + "\n..."


# ID: abe916c4-5943-44a5-9db0-bafef7a198f5
def describe_findings(findings: list[Any]) -> str:
    """One line per finding, ``path:line [rule] message``, and below it what the
    tool behind it reported. Takes the audit's dicts and ``AuditFinding`` objects
    alike."""

    def _get(finding: Any, name: str) -> Any:
        if isinstance(finding, dict):
            return finding.get(name)
        return getattr(finding, name, None)

    lines = []
    for finding in findings[:_MAX_FINDINGS]:
        where = str(_get(finding, "file_path") or "(no file)")
        line = _get(finding, "line_number")
        if line:
            where = f"{where}:{line}"
        lines.append(
            f"{where} [{_get(finding, 'check_id')}] {_get(finding, 'message')}"
        )
        # A tool's finding counts ("1 type error(s) in x.py"); what the tool said
        # is in its context, and without it nobody can act on it (#1690).
        issues = (_get(finding, "context") or {}).get("sample_issues") or []
        lines += [f"  {issue}" for issue in issues]
    if len(findings) > _MAX_FINDINGS:
        lines.append(f"... and {len(findings) - _MAX_FINDINGS} more")
    return capped("\n".join(lines))


# ID: c3ef6fb7-2627-4123-8d02-fce6194715ee
def nothing_executed(data: dict[str, Any]) -> bool:
    """The run finished and no test in it was selected (all deselected by the
    marker filter, or skipped). Not a failure, and not a pass either."""
    return (
        data.get("status") == "not_run"
        and data.get("exit_code") in _NOTHING_EXECUTED_EXIT_CODES
    )


# ID: e2345927-b1e8-4a12-afb6-1398c3c95ee6
def passed_what_was_asked(data: dict[str, Any]) -> bool:
    """Every test that ran passed, whether or not the sandbox left some out.

    The sandbox service marks a run ``partial``, never ok, when integration
    tests were left out. That is no failure where the caller's own marker
    filter leaves out those same tests; only such a caller may ask this."""
    return data.get("status") == "passed"


# ID: 4598eecf-0405-4dee-9261-c8a4b70027dc
def could_not_run(data: dict[str, Any]) -> bool:
    """A not-ok test run that says nothing about the change: the sandbox did
    not start it, it left tests out while the others passed, it timed out, or
    pytest itself broke. A test module that no longer imports is a failure of
    the change, not one of these."""
    return (
        data.get("status") == "timeout"
        or data.get("exit_code") not in _JUDGED_EXIT_CODES
    )


# ID: db6d50ff-b72e-4a00-a1ff-5cd7ad5ec707
def describe_test_failure(data: dict[str, Any]) -> str:
    """The summary, then the end of pytest's own output: it writes the failure
    report and the short summary last."""
    error = str(data.get("error") or "the tests did not pass")
    output = str(data.get("stdout") or "").strip()
    return capped(f"{error}\n\n{output}", keep_end=True) if output else capped(error)


# ID: f40c282f-b1a0-4146-87de-f7fa57af10f0
def failure_message(details: dict[str, str]) -> str:
    """The one-text form for a run's ``error`` field and a failure record."""
    return capped("\n".join(f"{check}: {text}" for check, text in details.items()))
