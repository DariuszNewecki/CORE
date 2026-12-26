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


from types import SimpleNamespace


# ID: ae8f40f0-8c6b-42a0-8a26-13a0a9622622
def test_LoadedPack_rule_ids():
    rules = [
        {"id": "rule-1", "title": "First"},
        {"id": "rule-2"},
        {"title": "No id here"},
        {"id": "rule-3"},
    ]

    dummy = SimpleNamespace(rules=rules)
    result = LoadedPack.rule_ids.fget(dummy)

    assert result == {"rule-1", "rule-2", "rule-3"}
