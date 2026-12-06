"""Proof run 12 (#1517, gap 6): the summary row of a rule showed the first
finding's message only. flask's starter.no_bare_except row read "Line 1662:
bare 'except:' catches everything ... 8" while seven of the eight were
"'except Exception' that only passes". A row now names each kind."""

from __future__ import annotations

import io

import pytest
from rich.console import Console

from cli.commands.check import formatters
from shared.models import AuditFinding, AuditSeverity


_BARE = "bare 'except:' catches everything; name the exception."
_PASS = "'except Exception' that only passes swallows the error."


def _finding(line: int, text: str) -> AuditFinding:
    return AuditFinding(
        "starter.no_bare_except",
        AuditSeverity.BLOCK,
        f"Line {line}: {text}",
        file_path="app.py",
        line_number=line,
    )


def test_one_kind_shows_its_message_without_a_line() -> None:
    found = [_finding(1, _BARE), _finding(9, _BARE)]
    assert formatters._summary_message(found) == _BARE


def test_mixed_kinds_show_each_with_its_count_most_common_first() -> None:
    found = [_finding(1662, _BARE)] + [_finding(n, _PASS) for n in range(7)]
    assert formatters._summary_message(found) == f"7x {_PASS}\n1x {_BARE}"


def test_more_than_three_kinds_are_capped() -> None:
    found = [_finding(n, f"kind {n}") for n in range(5)]
    lines = formatters._summary_message(found).splitlines()
    assert len(lines) == 4
    assert lines[-1] == "+2 more kinds (--verbose)"


def test_the_summary_table_names_both_kinds(monkeypatch: pytest.MonkeyPatch) -> None:
    buf = io.StringIO()
    monkeypatch.setattr(formatters, "console", Console(file=buf, width=200))
    formatters.print_summary_findings(
        [_finding(1662, _BARE)] + [_finding(n, _PASS) for n in range(7)]
    )
    out = buf.getvalue()
    assert "7x 'except Exception' that only passes" in out
    assert "1x bare 'except:'" in out
    assert "Line 1662" not in out
