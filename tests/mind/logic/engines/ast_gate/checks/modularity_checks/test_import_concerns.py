"""#1502: pathlib and json are infrastructure primitives, not a concern area.

The comment on IMPORT_CONCERNS says they are excluded because nearly every
file imports them; the file_io entry still listed them, so 383 of 1019
files in src/ counted file_io, one step towards the blocking limit of
modularity.needs_refactor.
"""

from __future__ import annotations

import ast

import pytest

from mind.logic.engines.ast_gate.checks.modularity_checks import ModularityChecker


def _concerns(source: str) -> list[str]:
    checker = ModularityChecker.__new__(ModularityChecker)
    return checker._identify_concerns(checker._extract_imports(ast.parse(source)))


@pytest.mark.parametrize(
    "source",
    [
        "import json\nfrom pathlib import Path\n",
        "import json\nimport pathlib\nimport logging\nimport asyncio\n",
    ],
)
def test_primitives_score_no_concern(source: str) -> None:
    assert _concerns(source) == []


def test_file_formats_still_score_file_io() -> None:
    assert _concerns("import yaml\n") == ["file_io"]
