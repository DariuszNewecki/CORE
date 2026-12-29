from __future__ import annotations

from shared.infrastructure.intent.target_class import TargetClassBoundariesError


# ID: 4cc07374-4df3-45bb-8306-8a7dd9edcae9
def test_TargetClassBoundariesError():
    error = TargetClassBoundariesError("boundaries unavailable")
    assert isinstance(error, TargetClassBoundariesError)
    assert str(error) == "boundaries unavailable"


from shared.infrastructure.intent.target_class import TargetClassBoundary


# ID: 045411d1-a73f-4a74-919e-4d08257de57c
def test_TargetClassBoundary():
    boundary = TargetClassBoundary(prefix="src/domain/", target_class="DomainLayer")

    assert boundary.prefix == "src/domain/"
    assert boundary.target_class == "DomainLayer"


from unittest.mock import MagicMock

from shared.infrastructure.intent.target_class import TargetClassBoundaries


# ID: ad527192-9ad3-408d-abd2-425f7bd9a79e
def test_TargetClassBoundaries():
    boundary_a = MagicMock()
    boundary_a.TargetClassBoundary = object
    boundary_b = MagicMock()
    boundary_b.TargetClassBoundary = object

    boundaries = TargetClassBoundaries(
        boundaries=(boundary_a, boundary_b),
        default="default_class",
    )

    assert boundaries.boundaries == (boundary_a, boundary_b)
    assert boundaries.default == "default_class"
    assert len(boundaries.boundaries) == 2


from unittest.mock import patch

from shared.infrastructure.intent.target_class import load_target_class_boundaries


# ID: 6efa1ef1-43bd-45bd-8240-c09d172a9b9e
def test_load_target_class_boundaries(tmp_path):
    document = {
        "boundaries": [
            {"prefix": "src/app/", "target_class": "APPLICATION"},
            {"prefix": "src/domain/", "target_class": "DOMAIN"},
        ],
        "default": "APPLICATION",
    }
    valid_classes = {"APPLICATION", "DOMAIN"}

    with (
        patch(
            "shared.infrastructure.intent.target_class._load_target_class_enum",
            return_value=valid_classes,
        ),
        patch(
            "shared.infrastructure.intent.target_class._load_document",
            return_value=document,
        ),
    ):
        result = load_target_class_boundaries(tmp_path)

    assert result.default == "APPLICATION"
    assert len(result.boundaries) == 2
    assert result.boundaries[0].prefix == "src/app/"
    assert result.boundaries[0].target_class == "APPLICATION"
    assert result.boundaries[1].prefix == "src/domain/"
    assert result.boundaries[1].target_class == "DOMAIN"


from shared.infrastructure.intent.target_class import resolve_target_class


# ID: ac16ce46-d272-4e3c-b2e3-7f3b149d8fa4
def test_resolve_target_class():
    entry_var_tmp = MagicMock(prefix="var/tmp/", target_class="sandbox")
    entry_src = MagicMock(prefix="src/", target_class="production")
    boundaries = MagicMock(
        boundaries=[entry_var_tmp, entry_src], default="default_class"
    )

    with (
        patch(
            "shared.infrastructure.intent.target_class.load_target_class_boundaries",
            return_value=boundaries,
        ) as mock_load,
        patch(
            "shared.infrastructure.intent.target_class._CACHED_BOUNDARIES",
            None,
        ),
    ):
        result = resolve_target_class("src/bar.py")

    assert result == "production"
    mock_load.assert_called_once()


from shared.infrastructure.intent.target_class import reset_target_class_cache


# ID: 6ef006a2-501c-4384-894c-3caf8ef20904
def test_reset_target_class_cache() -> None:
    import shared.infrastructure.intent.target_class as target_class_module

    with patch.object(target_class_module, "_CACHED_BOUNDARIES", object()):
        reset_target_class_cache()

    assert target_class_module._CACHED_BOUNDARIES is None
