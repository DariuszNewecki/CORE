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
