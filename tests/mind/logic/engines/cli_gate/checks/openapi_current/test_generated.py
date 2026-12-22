from __future__ import annotations

from unittest.mock import MagicMock

from mind.logic.engines.cli_gate.checks.openapi_current import OpenApiCurrentCheck


# ID: 9f50e244-77b3-4a28-9278-6c64d660ca00
def test_OpenApiCurrentCheck_verify(tmp_path):
    api_main = tmp_path / "src" / "api" / "main.py"
    api_main.parent.mkdir(parents=True, exist_ok=True)
    api_main.write_text("# api main\n", encoding="utf-8")

    doc_path = "docs/openapi.json"
    expected_doc = '{"openapi": "3.1.0"}'
    target = tmp_path / doc_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(expected_doc, encoding="utf-8")

    path_resolver = MagicMock()
    path_resolver.repo_root = tmp_path

    render = MagicMock(return_value=(doc_path, expected_doc))
    imported_api_main = MagicMock(return_value=str(api_main))

    check = OpenApiCurrentCheck(
        path_resolver=path_resolver,
        render=render,
        imported_api_main=imported_api_main,
    )

    findings = check.verify(commands=[], params={})

    assert findings == []
    render.assert_called_once()
    imported_api_main.assert_called_once()


# ID: d902419d-fc7d-41c5-8c7e-211da57d5390
def test_OpenApiCurrentCheck(tmp_path):
    # Arrange: repo root with an API main and a matching generated contract
    repo_root = tmp_path / "repo"
    api_main = repo_root / "src" / "api" / "main.py"
    api_main.parent.mkdir(parents=True)
    api_main.write_text("# api main\n", encoding="utf-8")

    rel_path = "docs/openapi.json"
    contract = repo_root / rel_path
    contract.parent.mkdir(parents=True)
    expected_doc = '{"openapi": "3.1.0"}'
    contract.write_text(expected_doc, encoding="utf-8")

    path_resolver = MagicMock()
    path_resolver.repo_root = repo_root

    check = OpenApiCurrentCheck(
        path_resolver=path_resolver,
        render=lambda: (rel_path, expected_doc),
        imported_api_main=lambda: str(api_main),
    )

    # Act
    findings = check.verify([], {})

    # Assert: contract matches the rendered document, so no findings
    assert findings == []


from unittest.mock import patch

from mind.logic.engines.cli_gate.checks.openapi_current import live_openapi_document


# ID: de0d97ec-2a0f-4788-a441-c1b349af94c7
def test_live_openapi_document():
    """Test happy path: returns tuple of (rel_path, document) from render function."""
    with (
        patch("api.openapi_document.OPENAPI_DOCUMENT", "openapi/schema.json"),
        patch(
            "api.openapi_document.render_openapi_document",
            return_value='{"openapi": "3.0"}',
        ) as mock_render,
    ):
        result = live_openapi_document()

    assert isinstance(result, tuple)
    assert len(result) == 2
    assert result[0] == "openapi/schema.json"
    assert result[1] == '{"openapi": "3.0"}'
    mock_render.assert_called_once_with()
