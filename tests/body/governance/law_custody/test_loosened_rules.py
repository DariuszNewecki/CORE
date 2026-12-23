"""#1640: the rules a change loosens, read from a real git repository."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from body.governance.law_custody.loosened_rules import loosened_rules


RULES = ".intent/rules/r.json"


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def _write_rule(root: Path, level: str, rel: str = RULES) -> None:
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"rules": [{"id": "r.one", "enforcement": level}]}))


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _write_rule(repo, "blocking")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "base")
    return repo


def test_lowered_rule_is_listed_also_before_it_is_committed(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _write_rule(repo, "reporting")
    found = loosened_rules(repo, "main")
    assert found["compared"] is True
    assert found["base_commit"] == _git(repo, "rev-parse", "main")
    assert [r["message"] for r in found["rules"]] == [
        "rule r.one: blocking -> reporting (WEAKENING)"
    ]


def test_nothing_loosened_is_compared_and_empty(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    found = loosened_rules(repo, "main")
    assert (found["compared"], found["rules"]) == (True, [])
    # A stricter rule is not listed either.
    _write_rule(repo, "reporting")
    _git(repo, "commit", "-qam", "lower")
    _write_rule(repo, "blocking")
    assert loosened_rules(repo, "HEAD")["rules"] == []


def test_renamed_rule_file_is_not_a_removal(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    (repo / RULES).unlink()
    _write_rule(repo, "blocking", ".intent/rules/sub/moved.json")
    assert loosened_rules(repo, "main")["rules"] == []


def test_law_in_a_subdirectory_of_the_repository(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _write_rule(repo / "app", "blocking")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "app")
    _write_rule(repo / "app", "reporting")
    (rule,) = loosened_rules(repo / "app", "HEAD")["rules"]
    assert rule["path"] == RULES


def test_base_missing_from_a_one_commit_checkout_is_not_compared(
    tmp_path: Path,
) -> None:
    repo = _repo(tmp_path)
    base = _git(repo, "rev-parse", "HEAD")
    _write_rule(repo, "reporting")
    _git(repo, "commit", "-qam", "lower")
    shallow = tmp_path / "shallow"
    _git(tmp_path, "clone", "-q", "--depth=1", repo.as_uri(), str(shallow))
    found = loosened_rules(shallow, base)
    assert found["compared"] is False
    assert "does not hold" in found["reason"]


def test_an_option_as_base_is_only_an_unknown_ref(tmp_path: Path) -> None:
    assert loosened_rules(_repo(tmp_path), "--all")["compared"] is False


def test_no_git_or_unreadable_base_law_is_not_compared(tmp_path: Path) -> None:
    plain = tmp_path / "plain"
    _write_rule(plain, "blocking")
    assert loosened_rules(plain, "main")["compared"] is False
    repo = _repo(tmp_path)
    (repo / RULES).write_text("{broken")
    _git(repo, "commit", "-qam", "broken")
    _write_rule(repo, "advisory")
    found = loosened_rules(repo, "HEAD")
    assert found["compared"] is False
    assert RULES in found["reason"]
