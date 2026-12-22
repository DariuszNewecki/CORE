from __future__ import annotations

from unittest.mock import patch

from shared.infrastructure.specs.specs_repository import get_specs_repository


# ID: 80cf71fa-4403-489a-98b6-cb0e4a8750ef
def test_get_specs_repository():
    sentinel = object()
    with (
        patch(
            "shared.infrastructure.specs.specs_repository._specs_repo_instance", None
        ),
        patch(
            "shared.infrastructure.specs.specs_repository.SpecsRepository",
            return_value=sentinel,
        ) as ctor,
    ):
        result = get_specs_repository()
        assert result is sentinel
        ctor.assert_called_once_with()
        # Subsequent calls return the same cached instance without re-constructing.
        assert get_specs_repository() is sentinel
        ctor.assert_called_once()
