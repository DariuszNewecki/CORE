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


from pathlib import Path

from shared.governance.coherence_harvester import GovernanceClaimHarvester


# ID: 8dccf247-5c0d-4dba-b0d3-e73dc007abb9
def test_GovernanceClaimHarvester(tmp_path: Path):
    # Prepare repository layout with a DECISIONS.md file
    specs_root = tmp_path / ".specs"
    specs_root.mkdir()
    decisions_file = specs_root / "DECISIONS.md"
    long_paragraph = (
        "This governance decision MUST be enforced everywhere because it is "
        "important and clearly normative for all adopters of the system."
    )
    decisions_file.write_text(long_paragraph + "\n", encoding="utf-8")

    # Mock the intent repository
    intent_repo = MagicMock()
    intent_repo.iter_documents.return_value = iter([])

    # Mock the register with a marker pattern that matches normative text
    register = MagicMock()
    register.marker_pattern = MagicMock()
    register.marker_pattern.search = MagicMock(return_value=MagicMock())

    with (
        patch(
            "shared.governance.coherence_harvester.specs_root_for",
            return_value=specs_root,
        ),
        patch(
            "shared.governance.coherence_harvester.law_relpath",
            return_value=".specs/DECISIONS.md",
        ),
        patch(
            "shared.governance.coherence_harvester.document_status",
            return_value="accepted",
        ),
    ):
        harvester = GovernanceClaimHarvester(
            repo_root=tmp_path,
            register=register,
            intent_repo=intent_repo,
        )
        claims = list(harvester.harvest())

    assert len(claims) == 1
    claim = claims[0]
    assert claim.text == long_paragraph
    assert claim.category == "adr"
    assert claim.source_path == ".specs/DECISIONS.md"
    intent_repo.iter_documents.assert_called_once_with(skip_components={"META"})


# ID: 53ce2ec4-0570-43c8-b7b2-3ee8a5b4548b
def test_GovernanceClaimHarvester_harvest(tmp_path: Path):
    repo_root = tmp_path / "repo"
    repo_root.mkdir()

    intent_repo = MagicMock()
    intent_repo.iter_documents.return_value = iter([])

    register = MagicMock()

    harvester = GovernanceClaimHarvester(
        repo_root=repo_root,
        register=register,
        intent_repo=intent_repo,
    )

    adr_claim = MagicMock()
    harvester._extract_markdown = MagicMock(return_value=iter([adr_claim]))
    harvester._extract_structured = MagicMock(return_value=iter([]))

    decisions_file = tmp_path / "specs" / "DECISIONS.md"

    import shared.governance.coherence_harvester as coherence_harvester_module

    original_specs_root = coherence_harvester_module.specs_root_for
    coherence_harvester_module.specs_root_for = lambda _root: decisions_file.parent
    try:
        decisions_file.parent.mkdir(parents=True, exist_ok=True)
        decisions_file.write_text("# Decisions\n", encoding="utf-8")

        claims = list(harvester.harvest())
    finally:
        coherence_harvester_module.specs_root_for = original_specs_root

    assert claims == [adr_claim]
    harvester._extract_markdown.assert_called_once_with(decisions_file, "adr")
    intent_repo.iter_documents.assert_called_once_with(skip_components={"META"})


from shared.governance.coherence_harvester import document_status


# ID: 56e0b635-a738-41dd-a493-54155da7e4fe
def test_document_status():
    content = "---\nstatus: Active\ntitle: hello\n---\nbody text\n"
    assert document_status(content) == "active"
