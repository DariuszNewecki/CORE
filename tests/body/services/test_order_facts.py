# tests/body/services/test_order_facts.py
"""The facts about an order: looked up in the code, never guessed."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from body.services.order_evidence import LIMIT, gather_evidence
from body.services.order_facts import (
    NO_FILE,
    RepoTexts,
    names_in_order,
    order_facts,
)
from shared.utils.import_graph import ImportGraph


_FILES = {
    "src/app/main.py": (
        '"""Starts. Once used app.lonely."""\n'
        "from app.imported import thing  # app.lonely was here\n"
        'PLUGIN = "app.plugin.Plugin"\n'
    ),
    "src/app/imported.py": "thing = 1\n",
    "src/app/plugin.py": "class Plugin:\n    def start_plugin(self): ...\n",
    "src/app/lonely.py": '"""app.lonely: see src/app/lonely.py."""\nclass LonelyThing: ...\n',
    "src/app/my_worker.py": "x = 1\n",
    "src/app/my_phase.py": "class MyPhase: ...\n",
    "src/app/tested.py": "x = 1\n",
    "src/app/from_dead.py": "x = 1\n",
    "src/app/dead.py": "import app.from_dead\n",
    "src/app/outside.py": "x = 1\n",
    "src/app/scripted.py": "x = 1\n",
    "src/app/scanned/one.py": "x = 1\n",
    "src/cli/resources/dev/go.py": (
        '@app.command("refactor")\ndef cmd():\n    """Change code."""\n'
    ),
    "infra/run.py": "import app.scripted\n",
    "tests/test_tested.py": "import app.tested\n",
    ".intent/workers/my_worker.yaml": (
        "# app.lonely is not started here\nimplementation:\n  module: app.my_worker\n"
    ),
    ".intent/phases/my_phase.yaml": "implementation: app.my_phase.MyPhase\n",
    ".intent/enforcement/mappings/code/purity.yaml": (
        "mappings:\n  purity.no_orphan_files:\n    params:\n"
        "      entry_points: [src/app/main.py, src/app/scanned/]\n"
        "      excludes: [src/app/outside.py]\n"
    ),
    ".specs/DECISIONS.md": "# Decisions\n\n## ADR-001 LonelyThing stays\n\nWhy not.\n",
}


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    for name, text in _FILES.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    _track(tmp_path)
    return tmp_path


def _track(repo: Path) -> None:
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)


def _facts(repo: Path, order: str) -> list[str]:
    texts, graph = RepoTexts(repo), ImportGraph(repo)
    return order_facts(names_in_order(order, texts, graph), texts, graph)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        # Only in a comment, in docstrings (its own too) and in a YAML comment.
        ("lonely", "no code uses this file"),
        ("imported", "used by 1 file: src/app/main.py"),
        ("plugin", "used by 1 file: src/app/main.py (loads it by its name)"),
        ("my_worker", "declared as a worker in .intent/workers/my_worker"),
        ("my_phase", "declared as a phase in .intent/phases/my_phase"),
        ("main", "an entry point of CORE"),
        ("tested", "only tests use this file"),
        ("outside", "excluded from the unused-file check"),
        ("scripted", "no code in src/ uses this file; infra/run.py does"),
        (
            "from_dead",
            "used by 1 file: src/app/dead.py, but no running part of CORE reaches it",
        ),
    ],
)
def test_who_uses_a_file(repo: Path, name: str, expected: str) -> None:
    path = f"src/app/{name}.py"
    assert _facts(repo, f"Change {path}.") == [f"{path}: {expected}"]


def test_a_file_in_a_declared_folder_is_not_called_used(repo: Path) -> None:
    (line,) = _facts(repo, "Change src/app/scanned/one.py")
    assert "no code uses this file by name" in line
    assert "whole folder src/app/scanned/ as an entry point" in line


def test_a_bare_import_of_a_file_beside_it_is_not_called_used(repo: Path) -> None:
    """Python finds it only when the importing file is started as a script. The
    unused-file rule counts it as reached, as it always did."""
    (repo / "src/app/main.py").write_text("import lonely\n")
    (line,) = _facts(repo, "src/app/lonely.py")
    assert "could not check: src/app/main.py may import it" in line
    main, lonely = repo / "src/app/main.py", repo / "src/app/lonely.py"
    assert ImportGraph(repo).reachable([main]) == {main, lonely}


def test_three_names_are_shown_at_most(repo: Path) -> None:
    for number in range(5):
        (repo / f"src/app/user{number}.py").write_text("import app.lonely\n")
    (line,) = _facts(repo, "`lonely.py`")
    assert "used by 5 files: " in line
    assert line.count("src/app/user") == 3


@pytest.mark.parametrize(
    "order",
    [
        "Remove `src/app/lonely.py`",
        "Remove lonely.py, please",
        "Remove `LonelyThing`",
        "Remove LonelyThing",
        "Remove app.lonely",
        "Remove app.lonely.LonelyThing",
    ],
)
def test_a_file_is_found_by_path_name_or_what_it_holds(repo: Path, order: str) -> None:
    assert _facts(repo, order) == ["src/app/lonely.py: no code uses this file"]


def test_a_method_and_a_plain_word_named_as_a_class_are_found(repo: Path) -> None:
    for order in ("Fix start_plugin", "Fix the class Plugin", "Fix the `Plugin`"):
        assert _facts(repo, order)[0].startswith("src/app/plugin.py: used by")


@pytest.mark.parametrize(
    "broken",
    [
        {"src/app/bad.py": "def broken(:\n"},
        {".intent/workers/bad.yaml": "implementation: [\n"},
        {".intent/enforcement/mappings/code/purity.yaml": "mappings: {}\n"},
        {"tests/test_bad.py": "import app.lonely (\n"},
    ],
)
def test_a_failed_look_up_is_never_used_or_unused(
    repo: Path, broken: dict[str, str]
) -> None:
    for name, text in broken.items():
        (repo / name).write_text(text)
    _track(repo)
    (line,) = _facts(repo, "Remove src/app/lonely.py")
    assert line.startswith("src/app/lonely.py: could not check: ")


def test_a_crash_of_the_look_up_is_said(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        ImportGraph, "reachable", lambda *_: (_ for _ in ()).throw(OSError("disk"))
    )
    assert _facts(repo, "src/app/lonely.py") == [
        "src/app/lonely.py: could not check: OSError: disk"
    ]


def test_an_order_without_an_existing_file_says_so(repo: Path) -> None:
    assert _facts(repo, "Make src/app/brand_new.py and be nice") == [NO_FILE]


def test_the_commands_of_a_named_group_are_listed(repo: Path) -> None:
    expected = "existing commands in core-admin dev: refactor"
    for order in ("Add core-admin dev lint", "Like `dev refactor`"):
        assert expected in _facts(repo, order)


def _evidence(repo: Path, order: str):
    texts, graph = RepoTexts(repo), ImportGraph(repo)
    return gather_evidence(order, names_in_order(order, texts, graph), texts, graph)


def test_the_evidence_holds_the_file_its_users_and_the_decision(repo: Path) -> None:
    found = _evidence(repo, "Change `src/app/imported.py` and LonelyThing")
    assert "File named in the request: src/app/imported.py\nthing = 1" in found.text
    assert "Uses it: src/app/main.py" in found.text
    assert "Decision: ADR-001 LonelyThing stays" in found.text


def test_a_source_that_is_missing_is_named(repo: Path) -> None:
    found = _evidence(repo, "Change src/app/imported.py")
    assert any(
        "CORE-REQUIREMENTS.md: no requirements found" in what for what in found.unread
    )
    assert "CORE-REQUIREMENTS.md: no requirements found" in found.text


def test_the_evidence_stays_within_its_limit_and_lists_what_is_left_out(
    repo: Path,
) -> None:
    names = [f"src/app/big_{n}.py" for n in range(8)]
    for name in names:
        (repo / name).write_text("# app.imported\nimport app.imported\n" * 5000)
    _track(repo)
    found = _evidence(repo, "Change " + " and ".join(names) + " and imported.py")
    assert len(found.text) <= LIMIT
    assert f"File named in the request: {names[-1]}" in found.left_out
    assert "Left out or cut for length" in found.text


def test_law_beside_the_code_is_read_where_it_is(
    repo: Path, tmp_path_factory: pytest.TempPathFactory, monkeypatch
) -> None:
    """In live the law is not in the clone (#1734)."""
    from shared.config import settings

    law = tmp_path_factory.mktemp("law")
    requirements = repo / ".intent/requirements/CORE-REQUIREMENTS.md"
    requirements.parent.mkdir()
    requirements.write_text("### CORE-REQ-901: From the law folder\n")
    for name in (".intent", ".specs"):
        (repo / name).rename(law / name)
    monkeypatch.setattr(settings, "REPO_PATH", repo)
    monkeypatch.setattr(settings, "MIND", law / ".intent")
    monkeypatch.setattr(settings, "SPECS", law / ".specs")
    assert _facts(repo, "src/app/my_worker.py") == [
        "src/app/my_worker.py: declared as a worker in .intent/workers/my_worker"
    ]
    found = _evidence(repo, "LonelyThing")
    assert "ADR-001 LonelyThing stays" in found.text
    assert "CORE-REQ-901: From the law folder" in found.text
