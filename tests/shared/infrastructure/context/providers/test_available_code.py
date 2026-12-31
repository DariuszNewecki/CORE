# tests/shared/infrastructure/context/providers/test_available_code.py
"""What a file can use from CORE, read from the source (#1690)."""

from __future__ import annotations

from pathlib import Path

import pytest

from shared.infrastructure.context.providers import available_code
from shared.infrastructure.context.providers.available_code import (
    describe_available_code,
)


_FILES = {
    "body/base.py": """
class Base:
    def inherited(self) -> int:
        return 1
""",
    "body/store.py": '''
from body.base import Base
from shared.log import Log


class Store(Base):
    """Keeps things.

    More."""

    log: Log
    _secret: int

    def __init__(self, root: str) -> None: ...

    def put(self, key: str, *, twice: bool = False) -> bool:
        """Put it."""
        return twice

    @property
    def size(self) -> int: ...

    def _hidden(self) -> None: ...


store = Store("x")
''',
    "body/__init__.py": "from .store import Store\n",
    "shared/log.py": "class Log:\n    def say(self, text: str) -> None: ...\n",
    "shared/context.py": """
from __future__ import annotations
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from body.store import Store


class CoreContext:
    store: Store
""",
}


@pytest.fixture
def src(tmp_path: Path) -> Path:
    for name, text in _FILES.items():
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return tmp_path


def test_shows_methods_fields_and_first_doc_line(src: Path) -> None:
    shown = describe_available_code(src, "from body.store import Store\n")

    assert "# body.store.Store" in shown
    assert "# Keeps things." in shown
    assert "log: Log" in shown
    assert "def put(self, key: str, *, twice: bool=False) -> bool: ..." in shown
    assert "# Put it." in shown
    assert "@property\n    def size(self) -> int" in shown
    assert "def inherited(self) -> int" in shown
    assert "_hidden" not in shown and "_secret" not in shown
    assert "More." not in shown


def test_follows_reexports_and_names_the_ready_made_object(src: Path) -> None:
    assert "# body.store.Store" in describe_available_code(
        src, "from body import Store\n"
    )
    assert "`store` is one object of this class" in describe_available_code(
        src, "from body.store import store\n"
    )


def test_the_type_of_a_field_is_shown_only_when_the_file_uses_it(src: Path) -> None:
    importing = "from body.store import Store\n"
    assert "def say" not in describe_available_code(src, importing)
    assert "def say" in describe_available_code(
        src, importing + "def f(s: Store):\n    s.log.say('x')\n"
    )


@pytest.mark.parametrize("hint", ["", ": Any"])
def test_an_untyped_core_context_is_shown_as_what_it_is(src: Path, hint: str) -> None:
    shown = describe_available_code(
        src, f"def f(core_context{hint}):\n    core_context.store.put('x')\n"
    )
    assert "# shared.context.CoreContext" in shown
    assert "def put(" in shown


def test_what_does_not_fit_is_named(src: Path, monkeypatch) -> None:
    monkeypatch.setattr(available_code, "MAX_CHARS", 100)
    shown = describe_available_code(
        src, "from body.store import Store\nfrom shared.log import Log\n"
    )
    assert "def say" in shown
    assert "Left out for length, so not shown here: body.store.Store" in shown


def test_nothing_of_cores_own(src: Path) -> None:
    assert describe_available_code(src, "import json\nfrom os import path\n") == ""


def test_a_class_named_in_the_task_is_shown_with_the_types_of_its_fields(
    src: Path,
) -> None:
    # The file does not import Store yet, so the import alone shows nothing.
    assert describe_available_code(src, "import os\n") == ""
    (src / "body" / "shelf.py").write_text(
        "from body.store import Store\n\n\nclass BookShelf:\n    stores: list[Store]\n"
    )
    shown = describe_available_code(src, "import os\n", "Count what a BookShelf has.")
    assert shown.index("# body.shelf.BookShelf") < shown.index("# body.store.Store")
    assert "def put(self, key: str, *, twice: bool = False) -> bool:" in shown


def test_a_named_class_is_shown_with_its_code_and_an_imported_one_in_outline(
    src: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the code says what an open type such as a dict holds."""
    (src / "shared" / "order.py").write_text(
        "from dataclasses import dataclass\n\n\n@dataclass\nclass BookOrder:\n"
        "    details: dict\n\n    def title(self) -> str:\n"
        "        return self.details['title']\n"
    )
    use = "from shared.order import BookOrder\n"
    asked = describe_available_code(src, use, "Print each BookOrder.")
    assert "# shared.order.BookOrder, as written\n@dataclass\nclass" in asked
    assert "return self.details['title']" in asked
    assert asked.count("class BookOrder:") == 1

    imported = describe_available_code(src, use, "Print each one.")
    assert "class BookOrder:" in imported and "['title']" not in imported

    # Too long to show whole: the outline is better than nothing.
    monkeypatch.setattr(available_code, "MAX_CLASS_SOURCE_CHARS", 50)
    assert describe_available_code(src, use, "Print each BookOrder.") == imported


def test_what_the_task_names_is_kept_when_there_is_no_room_for_all(
    src: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (src / "shared" / "tiny.py").write_text("class TinyThing:\n    size: int\n")
    monkeypatch.setattr(available_code, "MAX_CHARS", 100)
    shown = describe_available_code(
        src, "from body.store import Store\n", "Use TinyThing."
    )
    assert "    size: int" in shown
    assert "not shown here: body.store.Store" in shown
    # A plain word is not a class name.
    assert "TinyThing" not in describe_available_code(src, "", "a Tiny thing")
