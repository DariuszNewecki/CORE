# src/shared/infrastructure/intent/test_coverage_paths.py
"""
Source-to-test path mapping helper.

Single source of truth for mapping repo-relative source paths to their
governed repo-relative test paths. Both the mapping rule and the
filename conventions are owned by
.intent/enforcement/config/test_coverage.yaml.

Authority: policy. The governing document is
.intent/enforcement/config/test_coverage.yaml, accessed exclusively via
IntentRepository. No other module may hardcode the source->test
mapping — all call sites route through this helper.

The _FALLBACK_* constants below are last-resort graceful degradation
for the narrow case where the policy document cannot be loaded (e.g.
bootstrap races, corrupt YAML). They MUST NOT be treated as
defaults-in-logic — when the policy loads successfully, it always wins.

LAYER: shared/infrastructure/intent — pure helper. No imports from
will/, body/, or cli/.
"""

from __future__ import annotations

import ast
import os
from pathlib import Path, PurePosixPath
from typing import Any

from shared.logger import getLogger
from shared.utils.public_symbols import (
    has_public_testable_symbols,
    has_untested_public_symbols,
)


logger = getLogger(__name__)


# ID: c3f8a2d6-1e4b-4c79-9a5d-8b6f0e1d2c3a
class InstrumentUnavailable(Exception):
    """Raised when a coverage scan cannot actually run — the input source is
    unreachable (missing/misconfigured source root), so an empty result would
    be "couldn't look", not "genuinely clean" (#765/T1.3). Callers translate
    this into a post_unavailable observation rather than a false all-clear."""


_FALLBACK_SOURCE_ROOT = "src"
_FALLBACK_TEST_ROOT = "tests"
_FALLBACK_TEST_FILE_SUFFIX = "/test_generated.py"
_FALLBACK_EXCLUDED_FILENAMES: list[str] = ["__init__.py"]


# ID: 6d7e2c9a-4b5f-4801-9e13-a2b3c4d5e6f7
def load_test_coverage_config() -> dict[str, Any]:
    """
    Load .intent/enforcement/config/test_coverage.yaml via IntentRepository.

    Returns the parsed policy dict on success. On any failure — missing
    file, parse error, unexpected top-level type — returns fallback
    defaults and logs a warning so callers degrade gracefully rather
    than halting.
    """
    try:
        from shared.infrastructure.intent.intent_repository import (
            get_intent_repository,
        )

        repo = get_intent_repository()
        config_path = repo.resolve_rel("enforcement/config/test_coverage.yaml")
        config = repo.load_document(config_path)
        if isinstance(config, dict):
            return config
        logger.warning(
            "test_coverage_paths: test_coverage.yaml did not parse as a dict "
            "— using fallback defaults."
        )
    except Exception as exc:
        logger.warning(
            "test_coverage_paths: could not load .intent/enforcement/config/"
            "test_coverage.yaml (%s) — using fallback defaults.",
            exc,
        )
    return {
        "source_root": _FALLBACK_SOURCE_ROOT,
        "test_root": _FALLBACK_TEST_ROOT,
        "test_file_suffix": _FALLBACK_TEST_FILE_SUFFIX,
        "excluded_filenames": list(_FALLBACK_EXCLUDED_FILENAMES),
    }


# ID: 7e8f3d0b-5c6a-4912-af24-b3c4d5e6f708
def source_to_test_path(
    source_file: str,
    config: dict[str, Any] | None = None,
) -> str:
    """
    Map a repo-relative source path to its governed repo-relative test path.

    Mapping:
        {source_root}/foo/bar.py
          -> {test_root}/foo/bar{test_file_suffix}

    Args:
        source_file: repo-relative path to a Python source file, e.g.
            "src/foo/bar.py". Callers must pass repo-relative paths.
        config: optional pre-loaded policy dict. If None,
            load_test_coverage_config() is invoked.

    Returns:
        Repo-relative path to the governed test file, e.g.
            "tests/foo/bar/test_generated.py".

    Raises:
        ValueError: if source_file does not start with "{source_root}/", or
            contains a ".." path segment (#817 — the prefix check alone is
            textual, so "src/../../../etc/passwd" passes it while resolving
            well outside source_root; callers that need actual filesystem
            containment against a repo_root should use
            resolve_contained_source_path instead/in addition).
    """
    if config is None:
        config = load_test_coverage_config()

    source_root: str = config.get("source_root", _FALLBACK_SOURCE_ROOT)
    test_root: str = config.get("test_root", _FALLBACK_TEST_ROOT)
    test_file_suffix: str = config.get("test_file_suffix", _FALLBACK_TEST_FILE_SUFFIX)

    prefix = f"{source_root}/"
    if not source_file.startswith(prefix):
        raise ValueError(
            f"source_file {source_file!r} does not start with configured "
            f"source_root prefix {prefix!r}"
        )
    if ".." in PurePosixPath(source_file).parts:
        raise ValueError(
            f"source_file {source_file!r} contains '..' path segments — "
            "traversal outside source_root is not permitted"
        )

    return (
        source_file.replace(prefix, f"{test_root}/", 1).removesuffix(".py")
        + test_file_suffix
    )


# ID: a80ec516-f221-4e54-a933-39652441d98a
def sibling_test_paths(
    repo_root: Path,
    source_file: str,
    config: dict[str, Any] | None = None,
) -> list[str]:
    """Existing test files that exercise the same source module as its
    governed test path, excluding that governed file itself.

    Derived from `source_to_test_path` ("tests/foo/bar/test_generated.py"):
      - tests/foo/test_bar.py and tests/foo/test_bar__<Symbol>.py — the
        hand-written convention one directory up;
      - any other test_* file inside tests/foo/bar/;
      - any test_* file under tests/ that imports the module (#1447: the
        name conventions missed a test two levels up, named after the
        package, so a candidate that leaked state into the module passed
        the sibling check and broke that test).

    Used to run a generated candidate ahead of the tests most likely to share
    its module-level and class-level state. Returns repo-relative paths,
    sorted; an empty list when nothing exists or the mapping is refused.
    """
    try:
        target = PurePosixPath(source_to_test_path(source_file, config))
    except ValueError:
        return []

    extension = target.suffix
    module_dir = target.parent
    hand_written_prefix = f"test_{module_dir.name}"
    found: list[str] = []

    package_path = repo_root / module_dir.parent
    if package_path.is_dir():
        for entry in package_path.iterdir():
            name = entry.name
            if not entry.is_file() or not name.endswith(extension):
                continue
            if name == f"{hand_written_prefix}{extension}" or name.startswith(
                f"{hand_written_prefix}__"
            ):
                found.append(str(module_dir.parent / name))

    module_path = repo_root / module_dir
    if module_path.is_dir():
        for entry in module_path.iterdir():
            name = entry.name
            if (
                entry.is_file()
                and name.startswith("test_")
                and name.endswith(extension)
                and name != target.name
            ):
                found.append(str(module_dir / name))

    if config is None:
        config = load_test_coverage_config()
    found.extend(_importing_tests(repo_root, source_file, config, str(target)))
    return sorted(set(found))


def _module_name(source_file: str, source_root: str) -> str:
    """``src/a/b.py`` -> ``a.b``; ``src/a/__init__.py`` -> ``a``."""
    parts = list(
        PurePosixPath(source_file).relative_to(source_root).with_suffix("").parts
    )
    if parts and parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _imports_module(tree: ast.AST, module: str) -> bool:
    parent, _, leaf = module.rpartition(".")
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any(a.name == module for a in node.names):
                return True
        elif isinstance(node, ast.ImportFrom) and not node.level:
            if node.module == module:
                return True
            if (
                parent
                and node.module == parent
                and any(a.name == leaf for a in node.names)
            ):
                return True
    return False


def _importing_tests(
    repo_root: Path, source_file: str, config: dict[str, Any], governed: str
) -> list[str]:
    """Test files under the test root that import *source_file*'s module,
    except the governed test file itself (*governed*, repo-relative)."""
    source_root = config.get("source_root", _FALLBACK_SOURCE_ROOT)
    test_root = repo_root / config.get("test_root", _FALLBACK_TEST_ROOT)
    try:
        module = _module_name(source_file, source_root)
    except ValueError:
        return []
    if not module or not test_root.is_dir():
        return []
    leaf = module.rpartition(".")[2]
    found: list[str] = []
    for path in test_root.rglob("test_*.py"):
        if path.relative_to(repo_root).as_posix() == governed:
            continue
        try:
            text = path.read_text(encoding="utf-8")
            if leaf not in text or not _imports_module(ast.parse(text), module):
                continue
        except (OSError, SyntaxError, UnicodeDecodeError, ValueError):
            continue
        found.append(path.relative_to(repo_root).as_posix())
    return found


# ID: 6160b527-a734-4501-9804-18c299228a5b
def resolve_contained_source_path(repo_root: Path, source_file: str) -> Path:
    """Resolve `source_file` against `repo_root`, rejecting any traversal
    outside it (#817).

    A bare `(repo_root / source_file).resolve()` does not, by itself, reject
    a result outside `repo_root` — `resolve()` only normalizes `..`
    segments, it does not bound the result. `source_to_test_path`'s textual
    prefix check catches this for callers that map source_file to a test
    path, but several existence-check call sites (does this source file
    exist on disk?) resolve and check `source_file` directly, before any
    call to `source_to_test_path` — those call sites need this helper
    instead, or in addition.

    Written as `os.path.realpath` plus a `startswith` guard on the root
    with its trailing separator: the form CodeQL's py/path-injection query
    recognises as a sanitizer. The pathlib form (`resolve()` plus
    `is_relative_to`) checks the same thing but is not recognised, so every
    caller stayed flagged (alerts #99, #100, #126 to #130). The repository
    root itself is not a source file and is refused too.

    Raises:
        ValueError: the resolved path is not contained within `repo_root`.
    """
    root = os.path.realpath(repo_root)
    resolved = os.path.realpath(os.path.join(root, source_file))
    if not resolved.startswith(root + os.sep):
        raise ValueError(
            f"source_file {source_file!r} resolves outside repo_root "
            f"({resolved} is not within {root})"
        )
    return Path(resolved)


# ID: fef2a66e-f052-45e1-ac25-db1d90d26695
def test_file_ancestor_init_paths(test_file: str) -> list[str]:
    """Repo-relative `__init__.py` paths from `test_file`'s directory up
    through `tests/`, inclusive.

    Mirrors `body.atomic.build_test_for_symbol_action`'s ancestor-walk
    exactly — including its hardcoded `"tests"` stop condition (that action
    does not consult the configured `test_root`; this mirrors it as-is
    rather than introducing a second, possibly-divergent source of truth).
    build.test_for_symbol creates any of these that are missing so
    pytest/importlib can resolve the generated test's module path, and
    declares them in `files_produced` alongside the test file itself — a
    caller that needs to know the *full* candidate footprint of a
    build.test_for_symbol write (not just the test file) for checkpoint/
    restore purposes needs this list too. Pure path arithmetic, no I/O —
    does not check which of these actually exist or would actually be
    created; callers combine this with their own existence checks (or a
    Body-layer checkpoint) as needed.
    """
    ancestor = PurePosixPath(test_file).parent
    paths: list[str] = []
    while True:
        paths.append(str(ancestor / "__init__.py"))
        if str(ancestor) == "tests":
            break
        parent = ancestor.parent
        if parent == ancestor:
            break
        ancestor = parent
    return paths


# ID: 5b0e2f7a-3c91-4d8e-a6f4-9e1d7c2b8a03
def in_test_scope(source_file: str, config: dict[str, Any]) -> bool:
    """
    True when the repo-relative ``source_file`` is in the law's test scope.

    ``include_paths`` (ADR-172 item 4, #1325) is the rule: path prefixes, a
    directory ending in ``/`` or one file, minus ``exclude_paths``. A config
    without it falls back to the retired ``include_files`` list, so an
    installed .intent/ that still lists files keeps working. Neither key
    means every file under source_root.
    """
    prefixes = config.get("include_paths")
    if prefixes:
        excluded = config.get("exclude_paths") or []
        return any(source_file.startswith(p) for p in prefixes) and not any(
            source_file.startswith(p) for p in excluded
        )
    include_files = config.get("include_files") or []
    return not include_files or source_file in include_files


# ID: 8f9a4e1c-6d7b-4a23-be35-c4d5e6f7a819
def uncovered_source_files(
    repo_root: Path,
    config: dict[str, Any] | None = None,
) -> list[str]:
    """
    Walk source_root and return repo-relative paths for in-scope Python
    source files that have no corresponding test file, or whose test file
    leaves a public symbol untested (2026-10-20: a module with a partial
    test file was never reported again, so the loop stopped while symbols
    were still untested).

    Shared between TestCoverageSensor (which posts
    `python::test.coverage::*` for these sources) and TestRunnerSensor (which
    uses the same set as current_subjects for the
    `python::test.runner.missing` quarantine drain — ADR-072 D5).

    The mapping and scoping rules are entirely owned by
    .intent/enforcement/config/test_coverage.yaml:
      - source_root, test_root, test_file_suffix
      - excluded_filenames (skip-list)
      - include_paths / exclude_paths (the scope rule, see in_test_scope)
      - exempt_modules_without_public_symbols (governor ruling 2026-10-03):
        when true, a module with no public testable symbols — by the ADR-133
        D2 predicate the gap evaluator uses — is not reported, since the
        symbol-governed pipeline has nothing to test in it. Absent = false.
    """
    if config is None:
        config = load_test_coverage_config()

    source_root_rel: str = config.get("source_root", _FALLBACK_SOURCE_ROOT)
    excluded: frozenset[str] = frozenset(
        config.get("excluded_filenames", _FALLBACK_EXCLUDED_FILENAMES)
    )
    exempt_symbol_less = bool(config.get("exempt_modules_without_public_symbols"))

    src_root = repo_root / source_root_rel
    if not src_root.exists():
        # #765/T1.3: an empty scan here is "couldn't look", not "all covered".
        # Previously this returned [] and both callers read it as a genuine
        # all-clear — TestCoverageSensor posting "all files covered" and
        # TestRunnerSensor resolving quarantined 'missing' findings as if the
        # sources were now covered. Raise so callers post_unavailable instead.
        raise InstrumentUnavailable(
            f"coverage source root not found at {src_root} "
            f"(source_root={source_root_rel!r})"
        )

    uncovered: list[str] = []

    for py_file in src_root.rglob("*.py"):
        if py_file.name in excluded:
            continue

        rel = py_file.relative_to(repo_root)
        source_file = str(rel)

        if not in_test_scope(source_file, config):
            continue

        try:
            test_rel = source_to_test_path(source_file, config)
        except ValueError:
            continue

        test_path = repo_root / test_rel

        if test_path.exists():
            if has_untested_public_symbols(py_file, test_path):
                uncovered.append(source_file)
            continue
        if exempt_symbol_less and not has_public_testable_symbols(py_file):
            continue
        uncovered.append(source_file)

    return uncovered


# ID: ad3abe3d-1193-4ea2-8e84-8df74d518bd4
def is_test_file(path: str, config: dict[str, Any] | None = None) -> bool:
    """True when the repo-relative *path* is a file pytest collects tests from."""
    if config is None:
        config = load_test_coverage_config()
    pure = PurePosixPath(path)
    return (
        path.startswith(f"{config.get('test_root', _FALLBACK_TEST_ROOT)}/")
        and pure.name.startswith("test_")
        and pure.suffix == ".py"
    )
