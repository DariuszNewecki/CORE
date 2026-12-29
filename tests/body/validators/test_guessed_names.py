# tests/body/validators/test_guessed_names.py
"""A repair may not look names up that it could call (#1690)."""

from __future__ import annotations

from body.validators.guessed_names import find_new_lookups


# What the two broken fixes of the real-model run had in common, shortened.
_SESSION_ORIGINAL = """
async def run(context):
    async with get_session() as fresh:
        await update(fresh)
"""
_SESSION_GUESSED = """
async def _fresh(context):
    factory = getattr(context, "session_factory", None)
    if factory is None:
        factory = getattr(context, "db_session_factory", None)
    return factory()


async def run(context):
    fresh = await _fresh(context)
    await update(fresh)
"""
_SESSION_CORRECT = """
from body.services.service_registry import service_registry


async def run(context):
    async with service_registry.session() as fresh:
        await update(fresh)
"""
_WRITE_ORIGINAL = """
class Writer:
    def append(self, path, line):
        with path.open("a") as index:
            index.write(line)
"""
_WRITE_GUESSED = """
class Writer:
    def append(self, path, line):
        for name in ("write_text", "write_file"):
            writer = getattr(self.file_handler, name, None)
            if callable(writer):
                writer(path, line)
                return
        self.file_handler.write_json(path, line)
"""
_WRITE_CORRECT = """
class Writer:
    def append(self, path, line):
        old = path.read_text() if path.is_file() else ""
        self.file_handler.write(str(path), old + line)
"""


def test_the_two_broken_fixes_are_refused_and_named() -> None:
    assert find_new_lookups(_SESSION_ORIGINAL, _SESSION_GUESSED) == [
        "getattr(context, 'db_session_factory', None)",
        "getattr(context, 'session_factory', None)",
    ]
    assert find_new_lookups(_WRITE_ORIGINAL, _WRITE_GUESSED) == [
        "getattr(self.file_handler, name, None)"
    ]


def test_the_correct_fixes_pass() -> None:
    assert find_new_lookups(_SESSION_ORIGINAL, _SESSION_CORRECT) == []
    assert find_new_lookups(_WRITE_ORIGINAL, _WRITE_CORRECT) == []


def test_a_lookup_the_file_had_may_stay() -> None:
    had = "x = getattr(a, 'b', None)\n"
    assert find_new_lookups(had, had + "y = 1\n") == []
    assert find_new_lookups(had, had + "z = hasattr(a, 'c')\n") == ["hasattr(a, 'c')"]
