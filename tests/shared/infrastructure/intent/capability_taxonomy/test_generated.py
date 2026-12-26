from __future__ import annotations

from shared.infrastructure.intent.capability_taxonomy import CapabilityTaxonomyError


# ID: ee1db0b7-76d2-4cc0-940f-3995099f2480
def test_CapabilityTaxonomyError():
    message = "taxonomy load failed"
    err = CapabilityTaxonomyError(message)
    assert isinstance(err, Exception)
    assert message in str(err)


from unittest.mock import MagicMock, patch

from shared.infrastructure.intent.capability_taxonomy import load_capability_taxonomy


# ID: 160993cb-1b24-4a6d-ae43-6dfacb50e973
def test_load_capability_taxonomy(tmp_path, tmp_path_factory):
    yaml_text = (
        "families:\n"
        "  core:\n"
        "    capabilities:\n"
        "      cap_one: {}\n"
        "      cap_two: {}\n"
        "  edge:\n"
        "    capabilities:\n"
        "      cap_three: {}\n"
    )

    taxonomy_path = tmp_path / "capability_taxonomy.yaml"
    taxonomy_path.write_text(yaml_text, encoding="utf-8")

    fake_path = MagicMock()
    fake_path.is_file.return_value = True
    fake_path.read_text.return_value = yaml_text

    with (
        patch(
            "shared.infrastructure.intent.capability_taxonomy.configured_repo_root",
            return_value=tmp_path,
        ),
        patch(
            "shared.infrastructure.intent.capability_taxonomy.law_path",
            return_value=fake_path,
        ),
    ):
        result = load_capability_taxonomy(repo_root=tmp_path)

    assert result == frozenset({"cap_one", "cap_two", "cap_three"})
    fake_path.read_text.assert_called_once_with(encoding="utf-8")
