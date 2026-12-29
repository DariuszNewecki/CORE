from __future__ import annotations

from shared.infrastructure.intent.operational_capabilities import (
    OperationalCapabilityTaxonomyError,
)


# ID: dc1cca40-2bf5-4302-b644-5605863a6ea6
def test_OperationalCapabilityTaxonomyError():
    message = "taxonomy could not be loaded"
    error = OperationalCapabilityTaxonomyError(message)

    assert isinstance(error, OperationalCapabilityTaxonomyError)
    assert str(error) == message


from shared.infrastructure.intent.operational_capabilities import FsPatternEntry


# ID: ee221118-a59e-4a7a-bd3d-04382e27d6b9
def test_FsPatternEntry():
    entry = FsPatternEntry(path_pattern="src/**/*.py", modes=("read", "write"))

    assert entry.path_pattern == "src/**/*.py"
    assert entry.modes == ("read", "write")


from unittest.mock import MagicMock

from shared.infrastructure.intent.operational_capabilities import OperationalCapability


# ID: 1726a0aa-60f8-441d-8e00-94f8bb5c4448
def test_OperationalCapability():
    entry_a = MagicMock(name="entry_a")
    entry_b = MagicMock(name="entry_b")

    fs_profile = (
        ("read", (entry_a,)),
        ("write", (entry_b,)),
    )

    capability = OperationalCapability(
        id="cap-001",
        description="Example operational capability",
        risk="low",
        fs_profile=fs_profile,
        artifact_type=("artifact-1",),
    )

    assert capability.id == "cap-001"
    assert capability.description == "Example operational capability"
    assert capability.risk == "low"
    assert capability.artifact_type == ("artifact-1",)
    assert capability.fs_profile == fs_profile

    mapping = capability.as_mapping
    assert isinstance(mapping, dict)
    assert set(mapping.keys()) == {"read", "write"}
    assert mapping["read"] == (entry_a,)
    assert mapping["write"] == (entry_b,)


from pathlib import Path
from unittest.mock import patch

from shared.infrastructure.intent.operational_capabilities import (
    load_operational_capabilities,
)


# ID: 1d692d2e-4b08-4a14-9a44-7f5dcedac15b
def test_load_operational_capabilities():
    fake_capability = object()
    with (
        patch(
            "shared.infrastructure.intent.operational_capabilities._load_enums",
            return_value=(frozenset({"class_a"}), frozenset({"mode_a"})),
        ),
        patch(
            "shared.infrastructure.intent.operational_capabilities._load_action_risk",
            return_value={"some_action": "high"},
        ),
        patch(
            "shared.infrastructure.intent.operational_capabilities._load_document",
            return_value={"capabilities": {"cap_1": {"some": "entry"}}},
        ),
        patch(
            "shared.infrastructure.intent.operational_capabilities._build_capability",
            return_value=fake_capability,
        ) as mock_build,
        patch(
            "shared.infrastructure.intent.operational_capabilities.configured_repo_root",
            return_value=Path("/tmp/repo"),
        ),
    ):
        result = load_operational_capabilities()

    assert isinstance(result, frozenset)
    assert result == frozenset({fake_capability})
    mock_build.assert_called_once_with(
        cap_id="cap_1",
        entry={"some": "entry"},
        fs_op_classes=frozenset({"class_a"}),
        valid_modes=frozenset({"mode_a"}),
        action_risk_map={"some_action": "high"},
    )
