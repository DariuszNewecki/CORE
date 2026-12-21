"""Contracts and the remediation map are not harvested as claims (#1571).

CCC run ad1e8b0d (2026-12-20): remediation-map entries and schema field
descriptions, paired with the rule they belong to, read as admitted
violations; 3 of the 7 dismissed candidates came from them.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from shared.governance.coherence_harvester import (
    GovernanceClaimHarvester,
    NormativeMarkerRegister,
)


_TEXT = "The engine MUST NOT be instantiated at module import time, ever."


def test_contracts_and_remediation_map_yield_no_claims(tmp_path: Path) -> None:
    intent = tmp_path / ".intent"
    docs = [
        (intent / "rules" / "data" / "engine.json", {"statement": _TEXT}),
        (intent / "enforcement" / "config" / "x.yaml", {"description": _TEXT}),
        (intent / "enforcement" / "contracts" / "X.json", {"description": _TEXT}),
        (
            intent / "enforcement" / "remediation" / "auto_remediation.yaml",
            {"description": _TEXT},
        ),
    ]
    intent_repo = MagicMock()
    intent_repo.iter_documents.return_value = iter(docs)
    register = NormativeMarkerRegister._from_data({"markers": ["MUST"]}, source="t")
    harvester = GovernanceClaimHarvester(tmp_path, register, intent_repo)

    sources = {c.source_path for c in harvester.harvest()}

    assert sources == {
        ".intent/rules/data/engine.json",
        ".intent/enforcement/config/x.yaml",
    }
