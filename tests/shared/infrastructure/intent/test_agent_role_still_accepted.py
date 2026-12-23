# tests/shared/infrastructure/intent/test_agent_role_still_accepted.py

"""CORE dropped `agent_role`, which nothing read; projects may keep it (#906)."""

from __future__ import annotations

import shutil
from pathlib import Path

from shared.infrastructure.intent.intent_validator import validate_intent_tree


INTENT = Path(__file__).resolve().parents[4] / ".intent"


def test_core_itself_no_longer_declares_agent_role() -> None:
    declared = [
        path.name
        for folder in ("phases", "workflows/stages")
        for path in (INTENT / folder).glob("*.yaml")
        if "agent_role" in path.read_text(encoding="utf-8")
    ]
    assert declared == []


def test_a_project_that_still_declares_agent_role_validates(tmp_path: Path) -> None:
    root = tmp_path / ".intent"
    shutil.copytree(INTENT, root)
    for rel in ("phases/parse.yaml", "workflows/stages/parse.plan_actions.yaml"):
        path = root / rel
        path.write_text(
            path.read_text(encoding="utf-8") + "\nagent_role: WorkflowPlanner\n",
            encoding="utf-8",
        )

    report = validate_intent_tree(root, strict=False)

    assert report.errors == []
