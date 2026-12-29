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


from shared.infrastructure.intent.law_roots import law_relpath


# ID: 2f518765-47fc-49df-b713-de9fb86b66cc
def test_law_relpath(tmp_path):
    repo_root = tmp_path / "repo"
    intent_root = repo_root / ".intent"
    specs_root = repo_root / ".specs"
    other_file = repo_root / "src" / "app.py"
    repo_root.mkdir()
    (intent_root / "law").mkdir(parents=True)
    (specs_root / "spec").mkdir(parents=True)
    other_file.parent.mkdir(parents=True)
    other_file.write_text("print('hi')\n")

    with (
        patch(
            "shared.infrastructure.intent.law_roots.intent_root_for",
            return_value=intent_root,
        ),
        patch(
            "shared.infrastructure.intent.law_roots.specs_root_for",
            return_value=specs_root,
        ),
    ):
        assert (
            law_relpath(repo_root, intent_root / "law" / "file.md")
            == ".intent/law/file.md"
        )
        assert (
            law_relpath(repo_root, specs_root / "spec" / "file.md")
            == ".specs/spec/file.md"
        )
        assert law_relpath(repo_root, other_file) == "src/app.py"


from shared.infrastructure.intent.law_roots import law_glob


# ID: 50711276-8be4-406b-b57f-d96d14efa2c3
def test_law_glob(tmp_path):
    law_dir = tmp_path / ".intent"
    law_dir.mkdir()
    target = law_dir / "some_law.md"
    target.write_text("content")
    nested_dir = law_dir / "sub"
    nested_dir.mkdir()
    nested_target = nested_dir / "nested.md"
    nested_target.write_text("nested")

    with patch("shared.infrastructure.intent.law_roots.law_path", return_value=law_dir):
        result = law_glob(tmp_path, ".intent/**/*.md")

    result_paths = {p.resolve() for p in result}
    assert target.resolve() in result_paths
    assert nested_target.resolve() in result_paths

    direct = tmp_path / "direct.md"
    direct.write_text("direct")
    direct_results = law_glob(tmp_path, "*.md")
    assert {p.resolve() for p in direct_results} == {direct.resolve()}
