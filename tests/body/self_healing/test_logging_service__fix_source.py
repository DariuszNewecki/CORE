"""fix.logging changes the offending call and nothing else.

The repair used to rewrite the whole file from its AST: comments and ``# ID:``
anchors were lost, and a print with several arguments became a logger call that
fails to format.
"""

from __future__ import annotations

import logging
import subprocess
import sys
from pathlib import Path

import pytest

from body.infrastructure.storage.file_handler import FileHandler
from body.self_healing.logging_service import LoggingFixer, fix_source


REPO_ROOT = Path(__file__).resolve().parents[3]

_MODULE = '''\
# src/shared/utils/sample.py
"""Sample module."""

from __future__ import annotations

import uuid


# A comment that explains the alias.
ALIAS = uuid.uuid4  # trailing comment


# ID: 0b51b893-0212-4037-8e6d-5af16677924c
def safe_truncate(text: str, max_chars: int) -> str:
    """Truncate."""
    print("DEBUG safe_truncate", len(text))
    # Keep the ellipsis inside the limit.
    return text[:max_chars]


# ID: 23ad1f63-c768-4a4b-8f4c-41bbb6dbbb66
def other() -> None:
    x = {  'odd' : 'formatting' }  # stays as it is
'''

_EXPECTED = _MODULE.replace(
    "import uuid\n",
    "import uuid\n\nfrom shared.logger import getLogger\n\n\n"
    "logger = getLogger(__name__)\n",
).replace(
    'print("DEBUG safe_truncate", len(text))',
    'logger.info("DEBUG safe_truncate %s", len(text))',
)


def _logged(source: str, caplog: pytest.LogCaptureFixture, **names: object) -> str:
    """The message the fixed statement logs when it runs."""
    fixed, count = fix_source(source)
    assert count == 1
    caplog.clear()
    with caplog.at_level(logging.INFO):
        exec(fixed, {"__name__": "sample", **names})
    return caplog.records[-1].getMessage()


def test_only_the_print_and_the_import_change() -> None:
    assert fix_source(_MODULE) == (_EXPECTED, 1)


def test_file_written_by_the_action_keeps_comments_and_ids(tmp_path: Path) -> None:
    target = tmp_path / "src" / "shared" / "utils" / "sample.py"
    target.parent.mkdir(parents=True)
    target.write_text(_MODULE, encoding="utf-8")

    fixer = LoggingFixer(tmp_path, FileHandler(str(tmp_path)), dry_run=False)

    assert fixer.fix_file(target)
    assert target.read_text(encoding="utf-8") == _EXPECTED
    assert fixer.fixes_applied == 1


@pytest.mark.parametrize(
    "statement",
    [
        'print("total", n)',
        "print(n)",
        'print("100% of", n, "done")',
        'print("100% done")',
        'print("a", "b", n, sep="-")',
        "print(f\"{n!r} and {ratio:.2f} at 5% of {d['k']}\")",
        'print(f"{n=}")',
        "print(d)",
        "print((1, 2))",
        "print([x for x in (1, 2)])",
        'print("it\'s", \'"quoted"\', "line\\nbreak", n)',
        'print("a long message that does not fit on one line any more", n, ratio, d, n)',
    ],
)
def test_log_message_equals_the_printed_text(
    statement: str,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    names = {"n": 3, "ratio": 0.12345, "d": {"k": "v"}}
    exec(statement, dict(names))
    printed = capsys.readouterr().out.removesuffix("\n")

    assert _logged(statement + "\n", caplog, **names) == printed


def test_fstring_in_a_logger_call_becomes_lazy() -> None:
    source = (
        "import logging\n\n\nlogger = logging.getLogger(__name__)\n"
        'logger.error(f"failed {x}", exc_info=True)  # why\n'
    )
    fixed, count = fix_source(source)
    assert count == 1
    assert fixed == source.replace('f"failed {x}"', '"failed %s", x')


@pytest.mark.parametrize(
    "statement",
    [
        "print()",
        'print("x", file=handle)',
        "print(*items)",
        'result = print("x")',
        'with console.status("busy"):\n    pass',
        'print(\n    "x",  # a comment worth keeping\n)',
        'print(f"{n:{width}}")',
        'logger.info(f"{a} %s", b)',
    ],
)
def test_calls_it_cannot_convert_safely_are_left_alone(statement: str) -> None:
    assert fix_source(statement + "\n") == (statement + "\n", 0)


@pytest.mark.parametrize(
    "head",
    [
        "",
        '"""Doc."""\n\n',
        "# src/x.py\n\n",
        "from __future__ import annotations\n\n\n",
        "import os\n\n\n",
        "from pathlib import Path\n\nimport yaml\n\n\n",
        "import os\n\nfrom body.a import b\n\n\n",
        "import os\n\nfrom shared.config import a\nfrom shared.time import b\n\n\n",
        "import os\n\nfrom will.a import b\n\n\n",
        "import os\n\nfrom . import app\n\n\n",
        "import os\n\nfrom shared.logger import getLogger\n\n\n",
        "@staticmethod\ndef g():\n    pass\n\n\n",
    ],
)
def test_added_import_is_sorted_and_formatted(head: str) -> None:
    fixed, count = fix_source(head + 'def f(x):\n    print("x", x)\n')
    assert count == 1
    compile(fixed, "sample.py", "exec")
    for args in (["check", "--select", "I"], ["format", "--check"]):
        result = subprocess.run(
            [sys.executable, "-m", "ruff", *args, "--stdin-filename", "src/x.py", "-"],
            input=fixed,
            text=True,
            capture_output=True,
            cwd=REPO_ROOT,
        )
        assert result.returncode == 0, f"{fixed}\n{result.stdout}{result.stderr}"
