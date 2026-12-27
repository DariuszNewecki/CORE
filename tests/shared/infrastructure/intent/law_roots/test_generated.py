from __future__ import annotations

from unittest.mock import patch

from shared.infrastructure.intent.law_roots import intent_root_for


# ID: 05236b8d-831c-4789-8312-b561ad312cdc
def test_intent_root_for(tmp_path):
    repo_root = tmp_path / "repo"
    repo_root.mkdir()

    with (
        patch("shared.config.settings.MIND", str(repo_root / "mind")),
        patch("shared.infrastructure.intent.law_roots._beside", return_value=False),
        patch(
            "shared.infrastructure.intent.law_roots._inside_configured_repo",
            return_value=False,
        ),
    ):
        result = intent_root_for(repo_root)

    assert result == repo_root / ".intent"


from pathlib import Path

from shared.infrastructure.intent.law_roots import specs_root_for


# ID: 12400e9d-b938-4819-9a83-f84926a86043
def test_specs_root_for(tmp_path):
    repo_root = tmp_path / "repo"
    repo_root.mkdir()

    specs_dir = repo_root / ".specs"
    fake_settings = type(
        "S",
        (),
        {
            "SPECS": str(specs_dir),
            "REPO_PATH": str(repo_root),
        },
    )()

    with patch("shared.config.settings", fake_settings):
        result = specs_root_for(repo_root)

    assert isinstance(result, Path)
    assert result == specs_dir
