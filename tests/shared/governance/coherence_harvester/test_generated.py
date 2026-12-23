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


from unittest.mock import patch


# ID: 055f922f-5ac0-4126-8d18-d4c1a810f587
def test_NormativeMarkerRegister_from_yaml(tmp_path):
    from shared.governance.coherence_harvester import NormativeMarkerRegister

    yaml_file = tmp_path / "markers.yaml"
    yaml_file.write_text("markers: []\n", encoding="utf-8")

    sentinel = MagicMock(name="register_instance")

    with (
        patch.object(
            NormativeMarkerRegister,
            "_from_data",
            return_value=sentinel,
        ) as mock_from_data,
        patch(
            "shared.governance.coherence_harvester.yaml.safe_load",
            return_value={"markers": []},
        ) as mock_safe_load,
    ):
        result = NormativeMarkerRegister.from_yaml(yaml_file)

    assert result is sentinel
    mock_safe_load.assert_called_once_with("markers: []\n")
    mock_from_data.assert_called_once_with({"markers": []}, source=str(yaml_file))




# ID: d4483fd8-1586-40ba-bd63-1b5aed677a25
def test_NormativeMarkerRegister_from_intent():
    from shared.governance.coherence_harvester import NormativeMarkerRegister

    intent_repo = MagicMock()
    resolved_path = "/tmp/fake/enforcement/config/normative_markers.yaml"
    intent_repo.resolve_rel.return_value = resolved_path
    marker_data = {"markers": [{"id": "m1"}]}
    intent_repo.load_document.return_value = marker_data

    expected_register = MagicMock()
    with patch.object(
        NormativeMarkerRegister,
        "_from_data",
        return_value=expected_register,
    ) as mock_from_data:
        result = NormativeMarkerRegister.from_intent(intent_repo)

    intent_repo.resolve_rel.assert_called_once_with(
        "enforcement/config/normative_markers.yaml"
    )
    intent_repo.load_document.assert_called_once_with(resolved_path)
    mock_from_data.assert_called_once_with(marker_data, source=str(resolved_path))
    assert result is expected_register
