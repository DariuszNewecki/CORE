from __future__ import annotations

from shared.infrastructure.intent.pack_loader import LoadedPack


# ID: 0aeaf314-3045-423d-b5cb-85839313584f
def test_LoadedPack():
    pack = LoadedPack(
        pack_id="core-governance",
        version="1.0.0",
        title="Core Governance Pack",
        description="Baseline governance rules",
        level="standard",
        target_language="python",
        compatibility_floor="1.0.0",
        supersedes=None,
        rules=[
            {"id": "rule-001", "title": "First rule"},
            {"id": "rule-002", "title": "Second rule"},
            {"title": "Rule without id"},
        ],
        enforcement_mappings={
            "rule-001": {"enforcement": "block"},
        },
    )

    assert pack.pack_id == "core-governance"
    assert pack.version == "1.0.0"
    assert pack.level == "standard"
    assert pack.target_language == "python"
    assert pack.compatibility_floor == "1.0.0"
    assert pack.supersedes is None
    assert len(pack.rules) == 3
    assert pack.enforcement_mappings == {"rule-001": {"enforcement": "block"}}
    assert pack.rule_ids == {"rule-001", "rule-002"}
