"""CORE's own prompts come from the running release, not from main (#1720)."""

from __future__ import annotations

from pathlib import Path

import pytest

from shared.ai.prompt_model import PromptModel
from shared.infrastructure import bundled_prompts, code_identity
from shared.path_resolver import PathResolver


NAME = "writer"


def _prompt(root: Path, text: str, name: str = NAME) -> None:
    folder = root / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "model.yaml").write_text(
        f'id: {name}\nversion: "1"\nrole: Coder\ninput:\n  required: []\n',
        encoding="utf-8",
    )
    (folder / "system.txt").write_text(text, encoding="utf-8")
    (folder / "user.txt").write_text("go", encoding="utf-8")


@pytest.fixture
def release(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An installed release that carries one prompt."""
    root = tmp_path / "release" / "shared" / "_prompts"
    _prompt(root, "RELEASED")
    identity = tmp_path / "core-release.json"
    identity.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(bundled_prompts, "bundled_prompts_root", lambda: root)
    monkeypatch.setattr(code_identity, "release_metadata_path", lambda: identity)
    return root


@pytest.fixture
def clone(tmp_path: Path) -> Path:
    """CORE's clone: it follows main, and its law names the packaged corpus."""
    repo = tmp_path / "repo"
    config = repo / ".intent" / "enforcement" / "config"
    config.mkdir(parents=True)
    (config / "governance_paths.yaml").write_text(
        'prompts:\n  root: "src/shared/_prompts"\n', encoding="utf-8"
    )
    _prompt(repo / "src" / "shared" / "_prompts", "MERGED")
    return repo


def _own(clone: Path) -> Path:
    return clone / "src" / "shared" / "_prompts"


def test_a_merged_prompt_is_not_used_before_its_promotion(
    release: Path, clone: Path
) -> None:
    assert PromptModel.load(NAME, _own(clone))._artifact.system_text == "RELEASED"


def test_the_second_loader_and_the_path_api_follow_the_same_rule(
    release: Path, clone: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from shared.models import prompt_model

    class _Settings:
        paths = PathResolver.from_repo(clone, intent_root=clone / ".intent")

    monkeypatch.setattr(prompt_model, "settings", _Settings)
    assert prompt_model.PromptModel.load(NAME)._system_prompt == "RELEASED"
    assert _Settings.paths.prompt(NAME) == release / NAME


def test_a_prompt_the_release_lacks_is_not_taken_from_main(
    release: Path, clone: Path
) -> None:
    _prompt(_own(clone), "MERGED", "brand_new")
    with pytest.raises(FileNotFoundError, match="release"):
        PromptModel.load("brand_new", _own(clone))


def test_an_adopters_own_prompt_still_wins_on_a_release(
    release: Path, tmp_path: Path
) -> None:
    theirs = tmp_path / "adopter" / "var" / "prompts"
    _prompt(theirs, "THEIRS")
    assert PromptModel.load(NAME, theirs)._artifact.system_text == "THEIRS"


def test_without_a_release_the_repository_still_wins(
    release: Path, clone: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        code_identity, "release_metadata_path", lambda: tmp_path / "absent"
    )
    assert PromptModel.load(NAME, _own(clone))._artifact.system_text == "MERGED"


def test_scout_and_the_external_runner_use_the_release(
    release: Path, clone: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from cli.logic import scout
    from cli.runtime_external_run import runner_prompt_root

    monkeypatch.setattr(scout, "_SCOUT_PROMPT", NAME)
    assert scout._scout_prompt_dir(clone) == release / NAME
    with runner_prompt_root(clone) as root:
        assert (root / NAME / "system.txt").read_text(encoding="utf-8") == "RELEASED"
