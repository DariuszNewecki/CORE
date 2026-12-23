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


from unittest.mock import MagicMock

from shared.governance.coherence_harvester import NormativeMarkerRegister


# ID: 26fc2931-3431-47ba-8439-466271046448
def test_NormativeMarkerRegister():
    mock_path = MagicMock()
    mock_path.__str__ = lambda self: "normative_markers.yaml"
    mock_repo = MagicMock()
    mock_repo.resolve_rel.return_value = mock_path
    mock_repo.load_document.return_value = {
        "markers": ["MUST", "SHALL"],
        "action_verbs": ["verify", "enforce"],
        "aspirational_markers": ["SHOULD", "MAY"],
    }

    register = NormativeMarkerRegister.from_intent(mock_repo)

    mock_repo.resolve_rel.assert_called_once_with(
        "enforcement/config/normative_markers.yaml"
    )
    mock_repo.load_document.assert_called_once_with(mock_path)

    assert register.markers == ("MUST", "SHALL")
    assert register.action_verbs == ("verify", "enforce")
    assert register.aspirational_markers == ("SHOULD", "MAY")
    assert register.marker_pattern.search("this MUST pass") is not None
    assert register.marker_pattern.search("nothing here") is None
