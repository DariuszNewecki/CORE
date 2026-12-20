from __future__ import annotations

from unittest.mock import patch

from shared.infrastructure.intent.cognitive_roles import (
    load_cognitive_role_descriptions,
)


# ID: 30532977-72a1-4ba2-a43b-080bae303910
def test_load_cognitive_role_descriptions():
    fake_roles_block = {
        "planner": {"description": "Plans the work"},
        "reviewer": {"description": "Reviews the work"},
        "empty_role": {},
        "none_role": {"description": None},
    }

    with patch(
        "shared.infrastructure.intent.cognitive_roles._load_roles_block",
        return_value=fake_roles_block,
    ):
        result = load_cognitive_role_descriptions()

    assert result == {
        "planner": "Plans the work",
        "reviewer": "Reviews the work",
        "empty_role": "",
        "none_role": "",
    }


from shared.infrastructure.intent.cognitive_roles import (
    load_cognitive_role_capabilities,
)


# ID: e3b600a6-3b35-48f3-863e-6af4d69896e7
def test_load_cognitive_role_capabilities(tmp_path):
    roles_block = {
        "architect": {"required_capabilities": ["design", "review"]},
        "reviewer": {"required_capabilities": ["review"]},
        "observer": {},
    }

    with patch(
        "shared.infrastructure.intent.cognitive_roles._load_roles_block",
        return_value=roles_block,
    ):
        result = load_cognitive_role_capabilities(tmp_path)

    assert result == {
        "architect": frozenset({"design", "review"}),
        "reviewer": frozenset({"review"}),
        "observer": frozenset(),
    }


from shared.infrastructure.intent.cognitive_roles import load_cognitive_roles


# ID: b3b03f3a-c9f2-4e80-b42d-b1380b7d6fd0
def test_load_cognitive_roles():
    roles_block = {"architect": {}, "reviewer": {}, "implementer": {}}

    with patch(
        "shared.infrastructure.intent.cognitive_roles._load_roles_block",
        return_value=roles_block,
    ):
        result = load_cognitive_roles()

    assert isinstance(result, frozenset)
    assert result == frozenset({"architect", "reviewer", "implementer"})


from shared.infrastructure.intent.cognitive_roles import CognitiveRolesTaxonomyError


# ID: 33049d5f-4b4d-4bee-a520-6c4936006f95
def test_CognitiveRolesTaxonomyError():
    message = "Taxonomy cannot be loaded"
    error = CognitiveRolesTaxonomyError(message)

    assert isinstance(error, CognitiveRolesTaxonomyError)
    assert isinstance(error, Exception)
    assert str(error) == message
