from __future__ import annotations

from shared.governance.coherence_harvester import Claim


# ID: e78f5431-3e75-4285-ad74-f385aa61fce4
def test_Claim():
    claim = Claim(
        text="All claims must be traceable.",
        source_path="docs/adr/0001.md",
        line=42,
        paragraph_index=3,
        category="normative",
        content_sha="abc123",
    )

    assert claim.text == "All claims must be traceable."
    assert claim.source_path == "docs/adr/0001.md"
    assert claim.line == 42
    assert claim.paragraph_index == 3
    assert claim.category == "normative"
    assert claim.content_sha == "abc123"
