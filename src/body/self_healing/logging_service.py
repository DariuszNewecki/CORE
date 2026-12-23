# src/body/self_healing/logging_service.py
"""
Automated remediation for logging standards violations.

Finds the calls with the AST and replaces only their own text, so comments,
``# ID:`` anchors and formatting elsewhere in the file stay as they are.

Moved from src/cli/commands/fix_logging.py under ADR-050 (CLI is outside
CORE; Will may not import from CLI). The CLI module retains a deprecated
re-export shim for in-CLI callers; the canonical implementation lives here.

Converts:
- print() → logger.info()
- console.print() / console.status() → logger.info()
- logger.info(f"text {var}") → logger.info("text %s", var)

A call it cannot convert without changing what the code does is left for a
person: a print() to a file, starred arguments, a call whose value is used
(``with console.status(...)``), or one with a comment inside it.

Constitutional Rules Enforced:
- LOG-001: Logic layers must use logger, not Rich Console.
- LOG-003: No f-strings in logger calls (use lazy % formatting).
- LOG-004: Replace console.status() with logger.info().
"""

from __future__ import annotations

import ast
import io
import tokenize
from pathlib import Path
from typing import TYPE_CHECKING

from shared.logger import getLogger


if TYPE_CHECKING:
    from body.infrastructure.storage.file_handler import FileHandler

logger = getLogger(__name__)

_LOGGER_METHODS = frozenset(
    {"debug", "info", "warning", "error", "critical", "exception"}
)
_LOGGER_MODULE = "shared.logger"
_FIRST_PARTY = frozenset({"api", "body", "cli", "mind", "shared", "will"})
_LINE_LENGTH = 88


# ID: c0f61b44-b95f-44a6-944e-8797893c481e
class LoggingFixer:
    """
    Logging violation fixer; edits only the calls that violate.

    Handles:
    - print() → logger.info()
    - console.print() / console.status() → logger.info()
    - logger.info(f"...") → logger.info("...", args)
    """

    def __init__(
        self, repo_root: Path, file_handler: FileHandler, dry_run: bool = True
    ):
        self.repo_root = repo_root
        self.file_handler = file_handler
        self.dry_run = dry_run
        self.fixes_applied = 0
        self.files_modified = 0

    # ID: 73425a9f-a219-42bc-a6c2-a9540a559bf3
    def fix_all(self) -> dict:
        """Fix all Python files in src/."""
        src_dir = self.repo_root / "src"

        for py_file in src_dir.rglob("*.py"):
            if self._is_exempted_file(py_file):
                continue

            self.fix_file(py_file)

        return {
            "files_modified": self.files_modified,
            "fixes_applied": self.fixes_applied,
            "dry_run": self.dry_run,
        }

    # ID: dbe423ff-bf28-4b4e-b7c5-c1e2f18e4063
    def fix_file(self, file_path: Path) -> bool:
        """Fix logging violations in one file, leaving all other text as it is."""
        try:
            content = file_path.read_bytes().decode("utf-8")
            try:
                fixed_content, fix_count = fix_source(
                    content, is_cli_layer="/src/cli/" in file_path.as_posix()
                )
            except SyntaxError as e:
                logger.debug("Syntax error in %s, skipping: %s", file_path, e)
                return False
            if not fix_count:
                return False

            rel_path = str(file_path.relative_to(self.repo_root))
            if not self.dry_run:
                self.file_handler.write_runtime_text(rel_path, fixed_content)
                logger.info("Fixed %s via governed surface", rel_path)
            else:
                logger.info("[DRY-RUN] Would fix %s", rel_path)

            self.files_modified += 1
            self.fixes_applied += fix_count
            return True

        except Exception as e:
            logger.error("Failed to fix %s: %s", file_path, e)
            return False

    def _is_exempted_file(self, file_path: Path) -> bool:
        """Check if file is exempted from fixing."""
        path_parts = file_path.parts
        if "test" in path_parts or "tests" in path_parts:
            return True
        if len(path_parts) > 0 and path_parts[0] in ("scripts", "dev-scripts"):
            return True
        if file_path.name == "fix_logging.py":
            return True
        if file_path.name == "logging_service.py":
            return True
        if file_path.name == "cli_utils.py":
            return True
        # The logger cannot import itself.
        if file_path == self.repo_root / "src" / "shared" / "logger.py":
            return True
        return False


# ID: b3d01fd7-4aac-4f6c-94cb-16c62a43f17f
def fix_source(content: str, *, is_cli_layer: bool = False) -> tuple[str, int]:
    """The source with its logging violations fixed, and how many there were.

    Raises SyntaxError when the source, or the result, does not parse.
    """
    tree = ast.parse(content)
    source = _Source(content)
    statements = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Expr)}

    edits: list[tuple[int, int, str]] = []
    end_of_last = -1
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)]
    for call in sorted(calls, key=lambda n: source.span(n)[0]):
        start, end = source.span(call)
        if start < end_of_last or source.has_comment(call):
            continue  # inside a call already replaced, or a comment would be lost
        new = _replacement(call, source, id(call) in statements, is_cli_layer)
        if new is not None:
            edits.append((start, end, new))
            end_of_last = end
    if not edits:
        return content, 0

    count = len(edits)
    edits += _logger_edits(tree, source)
    data = source.data
    for start, end, new in sorted(edits, key=lambda e: e[0], reverse=True):
        data = data[:start] + new.encode("utf-8") + data[end:]
    fixed = data.decode("utf-8")
    ast.parse(fixed)
    return fixed, count


class _Source:
    """Source text addressed by AST positions (1-based line, UTF-8 column)."""

    def __init__(self, content: str) -> None:
        self.data = content.encode("utf-8")
        self._line_starts = [0]
        for line in self.data.split(b"\n"):
            self._line_starts.append(self._line_starts[-1] + len(line) + 1)
        self._comments = [
            self._line_starts[token.start[0] - 1]
            + len(token.line[: token.start[1]].encode("utf-8"))
            for token in tokenize.generate_tokens(io.StringIO(content).readline)
            if token.type == tokenize.COMMENT
        ]

    # ID: 4b23a906-6448-4c6e-85e6-d8d60d75a750
    def span(self, node: ast.expr | ast.stmt | ast.keyword) -> tuple[int, int]:
        assert node.end_lineno is not None and node.end_col_offset is not None
        return (
            self._line_starts[node.lineno - 1] + node.col_offset,
            self._line_starts[node.end_lineno - 1] + node.end_col_offset,
        )

    # ID: a5740ae6-96b9-46d7-bf53-bac82ab5cb4e
    def text(self, node: ast.expr | ast.keyword) -> str:
        start, end = self.span(node)
        return self.data[start:end].decode("utf-8")

    # ID: 8ddbb060-d3f6-4f8d-8a3f-37122626ed3c
    def has_comment(self, node: ast.expr) -> bool:
        start, end = self.span(node)
        return any(start <= position < end for position in self._comments)

    # ID: 699ea759-33f4-4648-bf7f-0496d2a9f929
    def line_start(self, lineno: int) -> int:
        return min(self._line_starts[lineno - 1], len(self.data))


def _replacement(
    call: ast.Call, source: _Source, is_statement: bool, is_cli_layer: bool
) -> str | None:
    """The text to put in place of ``call``, or None to leave it alone."""
    func = call.func
    keywords: list[ast.keyword] = []
    separator = " "
    if isinstance(func, ast.Name) and func.id == "print":
        for keyword in call.keywords:
            if keyword.arg == "sep":
                if not isinstance(keyword.value, ast.Constant):
                    return None
                value = keyword.value.value
                separator = " " if value is None else str(value)
            elif keyword.arg not in ("end", "flush"):
                return None  # file=... is not a log message
    elif isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
        if func.value.id == "logger" and func.attr in _LOGGER_METHODS:
            if len(call.args) != 1 or not isinstance(call.args[0], ast.JoinedStr):
                return None
            keywords = call.keywords
        elif func.value.id == "console" and func.attr in ("print", "status"):
            if is_cli_layer:
                return None
        else:
            return None
    else:
        return None

    is_logger_call = source.text(func).startswith("logger.")
    if not call.args or (not is_logger_call and not is_statement):
        return None
    message = _message(call.args, separator, source)
    if message is None:
        return None
    name = source.text(func) if is_logger_call else "logger.info"
    parts = message + [source.text(keyword) for keyword in keywords]
    one_line = f"{name}({', '.join(parts)})"
    if call.col_offset + len(one_line) <= _LINE_LENGTH:
        return one_line
    start = source.line_start(call.lineno)
    line = source.data[start : start + call.col_offset].decode("utf-8")
    indent = line[: len(line) - len(line.lstrip())]
    body = "".join(f"{indent}    {part},\n" for part in parts)
    return f"{name}(\n{body}{indent})"


def _message(args: list[ast.expr], separator: str, source: _Source) -> list[str] | None:
    """Format string and arguments that log what printing ``args`` shows."""
    template: list[tuple[str, bool]] = []  # (text, is a % placeholder)
    values: list[str] = []
    for index, arg in enumerate(args):
        if index:
            template.append((separator, False))
        if isinstance(arg, ast.Starred):
            return None
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            template.append((arg.value, False))
        elif isinstance(arg, ast.JoinedStr):
            for piece in arg.values:
                if isinstance(piece, ast.Constant):
                    template.append((str(piece.value), False))
                    continue
                assert isinstance(piece, ast.FormattedValue)
                value = _argument(piece.value, source)
                placeholder = "%s"
                if piece.format_spec is not None:
                    spec = _constant_spec(piece.format_spec)
                    if spec is None or piece.conversion != -1:
                        return None
                    value = f"format({value}, {_quoted(spec)})"
                elif piece.conversion != -1:
                    placeholder = f"%{chr(piece.conversion)}"
                template.append((placeholder, True))
                values.append(value)
        else:
            template.append(("%s", True))
            values.append(_argument(arg, source))
    # logging formats only when there are arguments, so % is doubled only then.
    text = "".join(
        part if is_placeholder or not values else part.replace("%", "%%")
        for part, is_placeholder in template
    )
    return [_quoted(text), *values]


def _argument(node: ast.expr, source: _Source) -> str:
    text = source.text(node)
    if isinstance(node, (ast.Tuple, ast.Yield, ast.YieldFrom)):
        return f"({text})"
    return text


def _constant_spec(spec: ast.expr) -> str | None:
    """The f-string format spec as text, or None when it is computed."""
    if not isinstance(spec, ast.JoinedStr):
        return None
    if not all(isinstance(piece, ast.Constant) for piece in spec.values):
        return None
    return "".join(
        str(piece.value) for piece in spec.values if isinstance(piece, ast.Constant)
    )


def _quoted(text: str) -> str:
    literal = repr(text)
    if literal.startswith("'") and '"' not in text:
        return f'"{literal[1:-1]}"'
    return literal


def _logger_edits(tree: ast.Module, source: _Source) -> list[tuple[int, int, str]]:
    """The insertions that give the module a ``logger``, where it has none."""
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names |= {alias.asname or alias.name for alias in node.names}
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names |= {t.id for t in targets if isinstance(t, ast.Name)}
    if "logger" in names:
        return []

    header = 1 if ast.get_docstring(tree, clean=False) is not None else 0
    imports: list[ast.Import | ast.ImportFrom] = []
    for node in tree.body[header:]:
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            break
        imports.append(node)

    def _after(node: ast.stmt) -> int:
        return source.line_start((node.end_lineno or node.lineno) + 1)

    assignment = "logger = getLogger(__name__)\n"
    if "getLogger" in names and imports:
        at = _after(imports[-1])
        return [(at, at, f"\n\n{assignment}")]

    line = f"from {_LOGGER_MODULE} import getLogger\n"
    if not imports:
        first = tree.body[header]
        decorators = getattr(first, "decorator_list", [])
        lineno = min([first.lineno, *(d.lineno for d in decorators)])
        at = _above_comments(source, lineno)
        return [(at, at, f"{line}\n\n{assignment}\n\n")]

    end = _after(imports[-1])
    following = next((n for n in imports if _sorts_after_logger(n)), None)
    if following is None:
        gap = "" if _is_first_party(imports[-1]) else "\n"
        return [(end, end, f"{gap}{line}\n\n{assignment}")]
    at = source.line_start(following.lineno)
    gap = "" if _is_first_party(following) else "\n"
    return [(at, at, line + gap), (end, end, f"\n\n{assignment}")]


def _above_comments(source: _Source, lineno: int) -> int:
    """Start of the comment block directly above ``lineno``, or of that line."""
    lines = source.data.split(b"\n")
    while lineno > 2 and lines[lineno - 2].startswith(b"#"):
        lineno -= 1
    return source.line_start(lineno)


def _is_first_party(node: ast.Import | ast.ImportFrom) -> bool:
    if isinstance(node, ast.ImportFrom):
        return not node.level and (node.module or "").split(".")[0] in _FIRST_PARTY
    return node.names[0].name.split(".")[0] in _FIRST_PARTY


def _sorts_after_logger(node: ast.Import | ast.ImportFrom) -> bool:
    """Whether isort places ``node`` below ``from shared.logger import ...``."""
    if not isinstance(node, ast.ImportFrom):
        return False
    return bool(node.level) or (
        _is_first_party(node) and (node.module or "") > _LOGGER_MODULE
    )


# ID: d1a3f234-bfff-4385-a973-9f387d6b1cc3
def run_fix(repo_root: Path, file_handler: FileHandler, dry_run: bool = True) -> dict:
    """Run the logging fixer."""
    fixer = LoggingFixer(repo_root, file_handler, dry_run=dry_run)
    return fixer.fix_all()
