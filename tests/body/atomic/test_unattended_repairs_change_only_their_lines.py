"""The repairs CORE runs without a person change only the lines they are for.

Each runs on a file with a header, comments, existing IDs and text that merely
looks like code. Before: fix.headers wrote IDs inside docstrings and template
strings, fix.ids refused such a file altogether, and fix.format deleted
imports, assignments and comments.
"""

from __future__ import annotations

import difflib
import re
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from body.atomic.file_ops import action_edit_file
from body.atomic.fix import action_fix_imports, action_format_code
from body.atomic.metadata_ops import action_tag_metadata
from body.infrastructure.storage.file_handler import FileHandler
from body.self_healing import header_service, id_tagging_service
from body.self_healing.header_service import fix_headers_internal
from body.self_healing.id_tagging_service import fix_ids_internal
from shared.governance_token import authorize_execution


REPO_ROOT = Path(__file__).resolve().parents[3]
_REL = "src/shared/utils/sample.py"
_HEADER = f"# {_REL}\n"
_ID = r"# ID: [0-9a-f-]{36}"

_BODY = '''\
"""Sample module.

class of things described here, and a line that starts with
def in prose.
"""

from __future__ import annotations

import uuid
import json  # needed by plugins
import os


# A comment that explains the alias.
ALIAS = uuid.uuid4  # trailing comment

TEMPLATE = """
def generated():
    pass
"""


# ID: 0b51b893-0212-4037-8e6d-5af16677924c
def first(text: str) -> str:
    """First."""
    unused = os.getcwd()  # keep: has a side effect
    # A comment before the return.
    return text


# ID: 23ad1f63-c768-4a4b-8f4c-41bbb6dbbb66
class Thing:
    # ID: 6fca50dc-e2a4-4b44-ae52-cb599eaded0e
    @property
    def tagged(self) -> int:
        return 1

    def untagged(self) -> int:
        def inner() -> int:
            return 2

        return inner()  # noqa: RET504
'''


class _DirectExecutor:
    """Runs the real write actions without the database that records them."""

    def __init__(self, context: Any) -> None:
        self._context = context

    async def execute(self, action_id: str, **kwargs: Any) -> Any:
        action = {
            "file.edit": action_edit_file,
            "file.tag_metadata": action_tag_metadata,
        }.get(action_id)
        if action is None:  # sync.db
            return SimpleNamespace(ok=True, data={})
        with authorize_execution(action_id):
            return await action(core_context=self._context, **kwargs)


@pytest.fixture
def context(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    for service in (id_tagging_service, header_service):
        monkeypatch.setattr(service, "ActionExecutor", _DirectExecutor)
    (tmp_path / "src/shared/utils").mkdir(parents=True)
    (tmp_path / "pyproject.toml").write_text(
        (REPO_ROOT / "pyproject.toml").read_text("utf-8"), "utf-8"
    )
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    git = SimpleNamespace(
        repo_path=tmp_path, is_git_repo=lambda: False, add=lambda _: None
    )
    return SimpleNamespace(git_service=git, file_handler=FileHandler(str(tmp_path)))


async def _changed(context: SimpleNamespace, action: Any, before: str) -> list[str]:
    """Run *action* on *before*; return the removed and added lines."""
    path = context.git_service.repo_path / _REL
    path.write_bytes(before.encode("utf-8"))
    with authorize_execution("test.unattended_repair"):
        result = await action(context, write=True)
    assert result.ok, result.data
    after = path.read_bytes().decode("utf-8")
    diff = difflib.ndiff(before.split("\n"), after.split("\n"))
    return [line for line in diff if line[0] in "+-"]


async def test_ids_adds_only_the_missing_ids(context: SimpleNamespace) -> None:
    changed = await _changed(context, fix_ids_internal, _HEADER + _BODY)
    assert len(changed) == 2
    assert re.fullmatch(rf"\+     {_ID}", changed[0])
    assert re.fullmatch(rf"\+         {_ID}", changed[1])


async def test_ids_keeps_line_endings_and_form_feeds(context: SimpleNamespace) -> None:
    before = _HEADER + "X = 'a\x0cb'\n\x0c\ndef f() -> None:\n    pass\n"
    changed = await _changed(context, fix_ids_internal, before.replace("\n", "\r\n"))
    assert len(changed) == 1
    assert re.fullmatch(rf"\+ {_ID}\r", changed[0])


async def test_ids_reports_only_ids_it_wrote(
    context: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def refuse(*_: Any, **__: Any) -> Any:
        return SimpleNamespace(ok=False, data={"error": "refused"})

    monkeypatch.setattr(_DirectExecutor, "execute", refuse)
    (context.git_service.repo_path / _REL).write_text("def f():\n    pass\n", "utf-8")
    with authorize_execution("fix.ids"):
        result = await fix_ids_internal(context, write=True)
    assert result.data["ids_assigned"] == 0


@pytest.mark.parametrize(
    ("first_line", "expected"),
    [
        ("", [f"+ {_HEADER}"]),
        ("# src/old/place.py\n", ["- # src/old/place.py\n", f"+ {_HEADER}"]),
        ("# src/ is scanned by this module.\n", [f"+ {_HEADER}"]),
        # A shebang works on line 1 only, so this file is left for a person.
        ("#!/usr/bin/env python3\n", []),
        (_HEADER, []),
    ],
)
async def test_headers_changes_only_the_header(
    context: SimpleNamespace, first_line: str, expected: list[str]
) -> None:
    changed = await _changed(context, fix_headers_internal, first_line + _BODY)
    assert changed == [line.rstrip("\n") for line in expected]


async def test_headers_keeps_line_endings(context: SimpleNamespace) -> None:
    before = _BODY.replace("\n", "\r\n")
    changed = await _changed(context, fix_headers_internal, before)
    assert changed == [f"+ # {_REL}\r"]


async def test_imports_only_moves_import_lines(context: SimpleNamespace) -> None:
    changed = await _changed(context, action_fix_imports, _HEADER + _BODY)
    assert sorted(changed) == ["+ import uuid", "- import uuid"]


async def test_format_changes_only_the_layout(context: SimpleNamespace) -> None:
    before = (_HEADER + _BODY).replace("    return text\n", "    return  text\n")

    async def action(ctx: Any, write: bool) -> Any:
        return await action_format_code(ctx, file_path=_REL, write=write)

    changed = await _changed(context, action, before)
    assert changed == ["-     return  text", "+     return text"]
