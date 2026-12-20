# tests/mind/coherence/checker/test_decision_entries.py

"""The run's inputs list every decision in .specs/DECISIONS.md, and a new
decision there triggers adr_added (2026-12-20: the collapsed record was read
by the checks but listed nowhere: 'Inputs: 9 checked')."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

from mind.coherence.checker import CoherenceChecker


RECORD = """# Decisions

## Thesis and baselines (2026-10-13)

Not a decision.

## ADR-001 — First

Body one.

## ADR-002 — Second

Body two.

## Governor rulings

Not a decision either.
"""


def _checker(tmp_path: Path, record: str) -> CoherenceChecker:
    specs = tmp_path / ".specs"
    specs.mkdir(exist_ok=True)
    (specs / "DECISIONS.md").write_text(record, encoding="utf-8")
    checker = CoherenceChecker(
        cognitive_service=MagicMock(),
        coherence_service=MagicMock(),
        repo_root=tmp_path,
    )
    checker._adr_paths = MagicMock(return_value=[])
    return checker


# ID: 1599d049-aa06-4a8b-ad9d-f7d0f5b22048
def test_each_decision_section_is_an_input(tmp_path: Path) -> None:
    entries = _checker(tmp_path, RECORD)._decision_entries()
    assert [e["path"] for e in entries] == [
        ".specs/DECISIONS.md#ADR-001",
        ".specs/DECISIONS.md#ADR-002",
    ]
    assert {e["domain"] for e in entries} == {"adr"}
    assert {e["status"] for e in entries} == {"checked"}
    assert entries[0]["sha256"] != entries[1]["sha256"]


# ID: ecc08f11-8572-449b-890e-a8337d86db87
async def test_a_new_decision_triggers_adr_added(tmp_path: Path) -> None:
    previous = _checker(tmp_path, RECORD)._decision_entries()
    checker = _checker(tmp_path, RECORD + "\n## ADR-003 — Third\n\nBody three.\n")
    checker._northstar_paths = MagicMock(return_value=[])
    checker._coherence_service.get_latest_run = AsyncMock(
        return_value={"input_manifest": previous}
    )

    assert await checker._detect_trigger(full=False) == "adr_added"


# ID: d4e5979a-fe6a-4f1d-8bfc-04483f40e6fb
async def test_no_new_decision_is_not_adr_added(tmp_path: Path) -> None:
    checker = _checker(tmp_path, RECORD)
    checker._northstar_paths = MagicMock(return_value=[])
    checker._coherence_service.get_latest_run = AsyncMock(
        return_value={"input_manifest": checker._decision_entries()}
    )

    assert await checker._detect_trigger(full=False) == "manual"
