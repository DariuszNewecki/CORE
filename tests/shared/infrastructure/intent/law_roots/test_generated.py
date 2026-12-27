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


# ID: 0d20043a-8e88-48f1-9f77-69de253603bf
def test_law_path():
    from shared.infrastructure.intent.law_roots import law_path

    repo_root = Path("/tmp/repo")
    with (
        patch(
            "shared.infrastructure.intent.law_roots.intent_root_for",
            return_value=repo_root / ".intent",
        ),
        patch(
            "shared.infrastructure.intent.law_roots.specs_root_for",
            return_value=repo_root / ".specs",
        ),
    ):
        intent_result = law_path(repo_root, Path(".intent/architecture/ADR-133.md"))
        specs_result = law_path(repo_root, ".specs/features/widget.md")
        other_result = law_path(repo_root, "README.md")

    assert intent_result == repo_root / ".intent" / "architecture" / "ADR-133.md"
    assert specs_result == repo_root / ".specs" / "features" / "widget.md"
    assert other_result == repo_root / "README.md"


from shared.infrastructure.intent.law_roots import configured_repo_root


# ID: 88803691-6c73-486e-93ee-76f477514e2f
def test_configured_repo_root():
    discovered = Path("/tmp/discovered-law-root")
    with patch(
        "shared.config.discover_law_root", return_value=discovered
    ) as mock_discover:
        result = configured_repo_root()

    mock_discover.assert_called_once_with()
    assert result == discovered
