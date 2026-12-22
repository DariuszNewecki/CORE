from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from mind.governance.enforcement_loader import EnforcementMappingLoader


# ID: 0625abb6-f5c9-46b4-921b-35ce9ce63937
def test_EnforcementMappingLoader_get_enforcement_strategy():
    from mind.governance.enforcement_loader import EnforcementMappingLoader

    loader = EnforcementMappingLoader(intent_root=Path("/fake/.intent"))

    # Pre-populate the mappings cache so load_all_mappings() is NOT triggered,
    # isolating the happy-path behavior of get_enforcement_strategy.
    expected = {"strategy": "block", "level": "hard"}
    loader._mappings_cache = {"architecture.max_file_size": expected}

    with patch.object(loader, "load_all_mappings", MagicMock()) as mock_load:
        result = loader.get_enforcement_strategy("architecture.max_file_size")

    assert result == expected
    assert result is expected

    # Cache was non-empty, so loader should not have reloaded.
    mock_load.assert_not_called()

    # Unmapped rule returns None.
    assert loader.get_enforcement_strategy("unknown.rule") is None


# ID: 932c1ec8-f85d-45e7-b8cd-f7be6069e91c
def test_EnforcementMappingLoader_load_all_mappings(tmp_path: Path) -> None:
    intent_root = tmp_path / ".intent"
    enforcement_dir = intent_root / "enforcement"
    mappings_dir = enforcement_dir / "mappings"
    domain_dir = mappings_dir / "domain_a"
    domain_dir.mkdir(parents=True)

    yaml_file = domain_dir / "rules.yaml"
    yaml_file.write_text("placeholder: true\n", encoding="utf-8")

    loader = EnforcementMappingLoader(intent_root)

    fake_mappings = {
        "rule.one": {"strategy": "implement", "handler": "h1"},
        "rule.two": {"strategy": "declared_only"},
    }

    with patch.object(
        loader, "_load_mapping_file", return_value=fake_mappings
    ) as mock_load:
        result = loader.load_all_mappings()

    mock_load.assert_called_once_with(yaml_file)
    assert result == fake_mappings
    assert result is loader._mappings_cache
    assert yaml_file in loader._loaded_files





# ID: 3f922343-7425-45b7-b785-a212a80a9c0f
def test_EnforcementMappingLoader(tmp_path: Path) -> None:
    intent_root = tmp_path / ".intent"
    mappings_dir = intent_root / "enforcement" / "mappings"
    presets_dir = intent_root / "enforcement" / "presets"
    mappings_dir.mkdir(parents=True)
    presets_dir.mkdir(parents=True)

    # Create the real preset file on disk so _load_preset finds it
    preset_file = presets_dir / "python_source.yaml"
    preset_file.write_text("name: python_source\napplies_to:\n  - src/**/*.py\n")

    mapping_file = mappings_dir / "architecture.yaml"
    mapping_file.write_text("mappings: {}\n")

    preset_data = {"name": "python_source", "applies_to": ["src/**/*.py"]}
    mapping_data = {
        "presets": {"python_source": "python_source"},
        "mappings": {
            "architecture.max_file_size": {
                "scope": "!ref python_source",
                "action": "warn",
            }
        },
    }

    # ID: 35c98734-98c5-4a6d-ab9d-a564e6f976d2
    def fake_load_strict(path: Path) -> dict:
        if path == mapping_file:
            return mapping_data
        if path == preset_file:
            return preset_data
        raise AssertionError(f"Unexpected path: {path}")

    loader = EnforcementMappingLoader(intent_root)

    with patch(
        "mind.governance.enforcement_loader.strict_yaml_processor.load_strict",
        side_effect=fake_load_strict,
    ) as mock_load:
        result = loader.load_all_mappings()

    mock_load.assert_called()
    assert "architecture.max_file_size" in result
    strategy = result["architecture.max_file_size"]
    assert strategy["action"] == "warn"
    assert strategy["scope"] == preset_data

    # Cached on second call
    cached = loader.load_all_mappings()
    assert cached is result

    # get_enforcement_strategy returns the resolved strategy
    got = loader.get_enforcement_strategy("architecture.max_file_size")
    assert got is strategy
