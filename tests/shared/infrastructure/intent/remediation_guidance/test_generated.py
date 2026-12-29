from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch


# ID: ed0d5f83-4f88-4174-8f2c-adbfe9176ef9
def test_load_remediation_guidance(tmp_path: Path):
    from shared.infrastructure.intent.remediation_guidance import (
        load_remediation_guidance,
    )

    map_file = tmp_path / "remediation-map.yaml"
    map_file.write_text(
        "mappings:\n"
        "  RULE-1:\n"
        "    description: Fix the thing\n"
        "    status: open\n"
        "    confidence: high\n",
        encoding="utf-8",
    )

    resolver = MagicMock()
    resolver.remediation_map_path = map_file

    with patch(
        "shared.infrastructure.intent.remediation_guidance.PathResolver",
        return_value=resolver,
    ):
        result = load_remediation_guidance("RULE-1", repo_root=tmp_path)

    assert result == {
        "description": "Fix the thing",
        "status": "open",
        "confidence": "high",
    }
