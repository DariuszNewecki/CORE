# src/mind/logic/engines/ast_gate/checks/purity_checks.py

"""
Purity Checks - Deterministic AST-based enforcement.

CONSTITUTIONAL FIX (V2.3.0):
- Modularized to reduce Modularity Debt (49.9 -> ~36.0).
- Delegated Path/Domain resolution to 'ASTHelpers'.
- Compressed 'Intelligence Layer' heuristics into data-driven patterns.
- Preserves all 7 distinct constitutional check types.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import ClassVar

from shared.ast_utility import find_orphan_id_lines
from shared.infrastructure.intent.filesystem_operations import FsOperationTaxonomy

from ..base import ASTHelpers


CORE_ROLE = "catalog"  # ADR-095 D3


# ID: 318924b3-cfe8-4ae2-a856-88deacf02a9b
class PurityChecks:
    """
    Stateless collection of purity and standard enforcement checks.

    Refactored to be a 'Thin Neuron' that delegates structural facts to ASTHelpers.
    """

    _ID_ANCHOR_PREFIXES: ClassVar[tuple[str, ...]] = ("# ID:",)

    # architecture.patterns.action_pattern (#820). Decorator names are
    # matched on their final segment, so "@app.command()" and
    # "@coverage_app.command()" both read as "command".
    _ACTION_DECORATORS: ClassVar[frozenset[str]] = frozenset(
        {"atomic_action", "register_action"}
    )
    _COMMAND_DECORATORS: ClassVar[frozenset[str]] = frozenset(
        {"command", "core_command"}
    )

    @staticmethod
    # ID: d0d9b1d6-5849-486a-9f77-8333f4fd75a4
    def check_stable_id_anchor(source: str) -> list[str]:
        """Ensures all PUBLIC symbols have an '# ID:' anchor above them."""
        violations = []
        try:
            tree = ast.parse(source)
            lines = source.splitlines()
            for node in ast.walk(tree):
                if isinstance(
                    node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
                ):
                    if node.name.startswith("_"):
                        continue

                    # Identifies line immediately above definition
                    idx = node.lineno - 2
                    if idx < 0 or not lines[idx].strip().startswith(
                        PurityChecks._ID_ANCHOR_PREFIXES
                    ):
                        violations.append(
                            f"Public symbol '{node.name}' missing stable ID anchor (line {node.lineno})."
                        )
        except Exception:
            pass
        return violations

    @staticmethod
    # ID: 03a868c0-3bf5-4d16-bc17-4b731a5a743a
    def check_orphan_id_anchors(source: str) -> list[str]:
        """linkage.no_orphan_ids: every '# ID:' anchor must annotate a def/class.

        The inverse of check_stable_id_anchor. That check asks "does each
        public symbol have an anchor?"; this one asks "does each anchor have
        a symbol?" -- and so also covers anchors on private symbols (454 in
        src/ as of 2026-09-16), which the public-only check never inspects.
        An anchor separated from its def by a blank line or a decorator is
        valid Python, invisible to ruff and mypy, and would otherwise be
        silently deleted by fix.ids' cleanup phase, losing the identity
        (9e9067eb). Detection is shared with that cleanup phase via
        shared.ast_utility.find_orphan_id_lines. Text-level by design: the
        anchor is a comment, so no AST node exists to hang it on.
        """
        return [
            f"Orphaned ID anchor {text.strip()!r} at line {lineno} annotates no "
            "def/class; re-attach it to its symbol, do not regenerate it."
            for lineno, text in find_orphan_id_lines(source)
        ]

    @staticmethod
    # ID: 4bd29d4a-63e7-4132-8ab2-16865c9d500c
    def check_docstrings_present(tree: ast.AST) -> list[str]:
        """Flags public functions and classes whose body lacks a docstring."""
        # Nodes whose immediate parent is a function; recorded by id instead
        # of tagging the AuditorContext's cached AST nodes with a parent.
        nested_in_function = {
            id(child)
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            for child in ast.iter_child_nodes(node)
        }

        violations: list[str] = []
        for node in ast.walk(tree):
            if not isinstance(
                node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
            ):
                continue
            if node.name.startswith("_"):
                continue
            if (
                isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and id(node) in nested_in_function
            ):
                continue
            if ast.get_docstring(node) is None:
                kind = "Class" if isinstance(node, ast.ClassDef) else "Function"
                violations.append(
                    f"{kind} '{node.name}' has no docstring (line {node.lineno})."
                )
        return violations

    @staticmethod
    # ID: 1cc2a7f3-5e21-4c10-9f93-5d2b7bdb3a65
    def check_forbidden_decorators(tree: ast.AST, forbidden: list[str]) -> list[str]:
        """Prevents use of obsolete metadata decorators in source code."""
        violations, forbidden_set = [], {d.strip() for d in forbidden if d.strip()}
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for dec in node.decorator_list:
                    name = ASTHelpers.full_attr_name(dec)
                    if name in forbidden_set:
                        violations.append(
                            f"Forbidden decorator '{name}' on '{node.name}' (line {ASTHelpers.lineno(dec)})."
                        )
        return violations

    @staticmethod
    # ID: 57ff0153-e657-4ea9-a731-b6047405fc53
    def check_forbidden_primitives(
        tree: ast.AST,
        forbidden: list[str],
        file_path: Path | None = None,
        allowed_domains: list[str] | None = None,
    ) -> list[str]:
        """Check for dangerous primitives (eval/exec) with trust-zone awareness.

        Matches both bare-name primitives (eval, exec) and dotted forms
        (os.system, subprocess.Popen). Bare-import forms (e.g.
        `from os import system; system(...)`) are also caught: callees are
        resolved through the import alias map and the qualified form is
        matched against the forbidden set. Closes the sibling of #488
        explicitly called out in governance_basics.yaml.
        """
        violations, forbidden_set = [], {p.strip() for p in forbidden if p.strip()}

        if file_path and allowed_domains:
            domain = ASTHelpers.extract_domain_from_path(file_path)
            if ASTHelpers.domain_matches(domain, allowed_domains):
                return []

        alias_map = ASTHelpers.build_import_alias_map(tree)
        for node in ast.walk(tree):
            name = None
            if isinstance(node, ast.Name):
                if node.id in forbidden_set:
                    name = node.id
                else:
                    # Bare-import resolution: `from os import system` makes
                    # Name("system") resolve to "os.system" via alias map.
                    resolved = alias_map.get(node.id)
                    if resolved and resolved in forbidden_set:
                        name = resolved
            elif isinstance(node, ast.Attribute):
                full = ASTHelpers.full_attr_name(node)
                if full in forbidden_set:
                    name = full
                else:
                    # Module-alias resolution: `import os as o; o.system()`
                    # resolves "o.system" -> "os.system".
                    resolved = ASTHelpers.resolve_qualified_name(node, alias_map)
                    if resolved and resolved != full and resolved in forbidden_set:
                        name = resolved

            if name:
                violations.append(
                    f"Forbidden primitive '{name}' used (line {ASTHelpers.lineno(node)})."
                )
        return violations

    @staticmethod
    # ID: 7e1c4d2a-9b6f-4a3e-8c5d-1f2e3a4b5c6d
    def check_forbidden_assignments(tree: ast.AST, targets: list[str]) -> list[str]:
        """Flag module-level assignments to forbidden names.

        Used by ``data.ssot.database_primacy`` (governance.yaml) to catch
        hardcoded operational vocabularies (LLM_MODELS, AGENT_ROLES,
        SYSTEM_DOMAINS, ...) that should live in the database SSOT
        instead of as module-level Python constants.

        Matches:
          - ``NAME = ...`` (ast.Assign with a single Name target)
          - ``NAME: T = ...`` (ast.AnnAssign with a Name target)
          - Multiple-assignment targets where any target is a forbidden Name
            (e.g. ``LLM_MODELS = AGENT_ROLES = {...}``)
        """
        forbidden_set = {t.strip() for t in targets if t.strip()}
        if not forbidden_set:
            return []

        violations: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id in forbidden_set:
                        violations.append(
                            f"Line {ASTHelpers.lineno(node)}: Forbidden "
                            f"assignment to '{target.id}' — operational "
                            f"vocabulary must live in the database SSOT."
                        )
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                if node.target.id in forbidden_set:
                    violations.append(
                        f"Line {ASTHelpers.lineno(node)}: Forbidden "
                        f"assignment to '{node.target.id}' — operational "
                        f"vocabulary must live in the database SSOT."
                    )
        return violations

    @staticmethod
    # ID: 5425f58f-517d-4f2e-b0db-1c4638565b73
    def check_no_print_statements(tree: ast.AST) -> list[str]:
        """Enforces standard logging over print()."""
        return [
            f"Line {ASTHelpers.lineno(n)}: Replace print() with logger."
            for n in ast.walk(tree)
            if isinstance(n, ast.Call) and ASTHelpers.full_attr_name(n.func) == "print"
        ]

    @staticmethod
    # ID: 2660494b-950c-4548-b4e4-5caae2ba9f98
    def check_no_swallowed_exceptions(tree: ast.AST) -> list[str]:
        """A bare ``except:`` that does not end in ``raise``, or
        ``except Exception``/``BaseException`` whose body only passes (#1026:
        the starter rule's regex missed a bare ``except:`` with a body, and
        matched text in strings and comments; #1517: a handler that ends in
        ``raise`` swallows nothing)."""
        violations: list[str] = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.ExceptHandler):
                continue
            line = ASTHelpers.lineno(node)
            if node.type is None:
                if isinstance(node.body[-1], ast.Raise):
                    continue
                violations.append(
                    f"Line {line}: bare 'except:' catches everything; name the "
                    "exception you expect."
                )
                continue
            caught = node.type.id if isinstance(node.type, ast.Name) else ""
            broad = caught in {"Exception", "BaseException"}
            silent = all(
                isinstance(stmt, ast.Pass)
                or (
                    isinstance(stmt, ast.Expr)
                    and isinstance(stmt.value, ast.Constant)
                    and stmt.value.value is Ellipsis
                )
                for stmt in node.body
            )
            if broad and silent:
                violations.append(
                    f"Line {line}: 'except {caught}' that only passes "
                    "swallows the error; name the exception and handle it."
                )
        return violations

    @staticmethod
    # ID: ca48084e-0a5b-4120-803f-dfc425f3a269
    def check_required_decorator(
        tree: ast.AST, decorator: str, file_path: Path | None = None, **kwargs
    ) -> list[str]:
        """Ensures state-modifying functions use governance decorators (e.g., @atomic_action)."""
        # SANCTUARY ZONE: Core infrastructure and low-level processors are exempt
        if file_path:
            p_str = str(file_path).replace("\\", "/")
            if any(
                x in p_str
                for x in [
                    "shared/infrastructure",
                    "shared/processors",
                    "repositories/db",
                ]
            ):
                return []

        violations = []
        # Heuristic: Functions with these tools/methods are considered 'Armed and Acting'
        mutating_tools = {"session", "db", "file_handler", "fs", "repo_path"}
        mutating_methods = {
            "write",
            "delete",
            "create",
            "save",
            "persist",
            "apply",
            "commit",
            "add",
            "update",
        }

        for fn in ast.walk(tree):
            if not isinstance(
                fn, (ast.FunctionDef, ast.AsyncFunctionDef)
            ) or fn.name.startswith(("_", "test_")):
                continue

            # 1. Tool Check (Arguments)
            args = {a.arg.lower() for a in [*fn.args.args, *fn.args.kwonlyargs]}
            if not any(t in args for t in mutating_tools):
                continue

            # 2. Action Check (Calls)
            is_acting = any(
                isinstance(c, ast.Call)
                and isinstance(c.func, ast.Attribute)
                and c.func.attr in mutating_methods
                for c in ast.walk(fn)
            )

            # 3. Decision: Flag if acting without the required decorator
            if is_acting and not any(
                ASTHelpers.full_attr_name(d) == decorator for d in fn.decorator_list
            ):
                violations.append(
                    f"Function '{fn.name}' appears state-modifying but lacks @{decorator} (line {fn.lineno})."
                )

        return violations

    @staticmethod
    # ID: 2dd7a4b8-fc4e-468e-9a1a-315acb2b3d6f
    def check_decorator_args(
        tree: ast.AST, decorator: str, required_args: list[str]
    ) -> list[str]:
        """Validates that specific decorators are called with mandatory keyword arguments."""
        violations, required_set = [], {a.strip() for a in required_args if a.strip()}
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for dec in node.decorator_list:
                    if isinstance(dec, ast.Call):
                        if (
                            name := ASTHelpers.full_attr_name(dec.func)
                        ) == decorator or (name and name.split(".")[-1] == decorator):
                            present = {kw.arg for kw in dec.keywords if kw.arg}
                            missing = sorted(list(required_set - present))
                            if missing:
                                violations.append(
                                    f"@{decorator} on '{node.name}' missing required args {missing} (line {node.lineno})."
                                )
        return violations

    @staticmethod
    # ID: 2b6c1f47-9e0a-4d5c-8f31-7a4e0c9b6d82
    def check_action_pattern(tree: ast.AST, file_path: Path | None = None) -> list[str]:
        """Enforce architecture.patterns.action_pattern (#820).

        The rule: "Action commands MUST use @atomic_action and have a
        'write' parameter defaulting to False", scoped to
        ``src/body/atomic/**`` and ``src/cli/commands/**``.

        The two obligations bind to different layers, because the two
        layers register actions differently:

        - **Decorator** — in ``src/body/atomic/``, a public function
          carrying ``@register_action`` MUST also carry
          ``@atomic_action``. CLI commands are exempt: the sanctioned CLI
          pattern is ``@core_command`` routing mutations through
          ``ActionExecutor`` (CLAUDE.md), so requiring ``@atomic_action``
          on a Typer command would contradict the documented pattern.
        - **Write default** — in both layers, a selected function that
          declares a ``write`` parameter MUST default it to ``False``.
          Dry-run is the default posture; opting into mutation is
          explicit.

        Selection is by decorator, not by position in the file. An
        undecorated helper that happens to take ``write: bool`` is not an
        action command and is not flagged — forcing an explicit argument
        at a call site is a different, legitimate contract.

        Prior to #820 this check_type had no dispatcher at all: ast_gate's
        unknown-check_type guard returned ``ok=False, violations=[]``,
        which ``rule_executor`` then swallowed, so a blocking
        constitutional rule enforced nothing on every audit.
        """
        violations: list[str] = []
        in_atomic_layer = bool(
            file_path and "src/body/atomic" in str(file_path).replace("\\", "/")
        )

        for fn in ast.walk(tree):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if fn.name.startswith("_"):
                continue

            names = PurityChecks._decorator_names(fn)
            is_action = bool(names & PurityChecks._ACTION_DECORATORS)
            is_command = bool(names & PurityChecks._COMMAND_DECORATORS)
            if not (is_action or is_command):
                continue

            if (
                in_atomic_layer
                and "register_action" in names
                and "atomic_action" not in names
            ):
                violations.append(
                    f"Line {fn.lineno}: action '{fn.name}' is registered with "
                    "@register_action but lacks @atomic_action — it would execute "
                    "outside governance metadata."
                )

            declares_write, default = PurityChecks._write_param_default(fn)
            if not declares_write:
                continue
            if not (isinstance(default, ast.Constant) and default.value is False):
                rendered = "no default" if default is None else ast.unparse(default)
                violations.append(
                    f"Line {fn.lineno}: '{fn.name}' declares a 'write' parameter "
                    f"that does not default to False (found: {rendered}). "
                    "Mutation must be opt-in."
                )

        return violations

    @staticmethod
    def _decorator_names(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
        """Bare names of a function's decorators, unwrapping calls and attributes.

        ``@app.command()`` and ``@atomic_action(action_id=...)`` both reduce
        to their final attribute segment, so a check can match on the name
        without caring how the decorator was spelled at the call site.
        """
        names: set[str] = set()
        for dec in fn.decorator_list:
            node = dec.func if isinstance(dec, ast.Call) else dec
            full = ASTHelpers.full_attr_name(node)
            if full:
                names.add(full.split(".")[-1])
        return names

    @staticmethod
    def _write_param_default(
        fn: ast.FunctionDef | ast.AsyncFunctionDef,
    ) -> tuple[bool, ast.expr | None]:
        """Resolve the default of a ``write`` parameter.

        Returns ``(declares_write, default)``. The boolean separates "no
        such parameter" (no obligation) from "declared with no default"
        (a violation) — collapsing both onto ``None`` would silently
        exempt the second. A Typer-wrapped default
        (``typer.Option(False, '--write')``) is unwrapped to the value the
        caller actually receives, since the wrapper is a CLI binding
        detail, not the default itself.
        """
        args = fn.args
        offset = len(args.args) - len(args.defaults)
        for idx, default in enumerate(args.defaults):
            if args.args[offset + idx].arg == "write":
                return True, PurityChecks._unwrap_cli_default(default)
        for kwarg, kw_default in zip(args.kwonlyargs, args.kw_defaults):
            if kwarg.arg == "write":
                if kw_default is None:
                    return True, None
                return True, PurityChecks._unwrap_cli_default(kw_default)
        declared = {a.arg for a in [*args.args, *args.kwonlyargs, *args.posonlyargs]}
        if "write" in declared:
            return True, None
        return False, None

    @staticmethod
    def _unwrap_cli_default(default: ast.expr) -> ast.expr:
        """Unwrap ``typer.Option(False, ...)`` / ``typer.Argument(False, ...)``."""
        if not isinstance(default, ast.Call):
            return default
        name = ASTHelpers.full_attr_name(default.func) or ""
        if name.split(".")[-1] not in ("Option", "Argument"):
            return default
        if default.args:
            return default.args[0]
        for kw in default.keywords:
            if kw.arg == "default":
                return kw.value
        return default

    @staticmethod
    # ID: b7d320ba-ce8b-4274-8576-a254eeb58bd0
    def check_no_direct_writes(
        tree: ast.AST,
        taxonomy: FsOperationTaxonomy,
    ) -> list[str]:
        """Enforces the 'Governed Mutation Surface' by blocking raw filesystem writes.

        Derives the forbidden set from ``taxonomy.all_entries`` filtered by
        ``op_class == "write"``. Match mode is read per-entry from the
        taxonomy: ``leaf`` matches ``n.func.attr`` (catches the
        variable-receiver form, e.g. ``p.write_text()`` where ``p`` is a
        Path); ``qualified`` matches the dotted form recovered via
        ``ASTHelpers.resolve_qualified_name`` (collision-safe for ambiguous
        attribute names like ``replace`` and ``rename`` which would
        otherwise fire on ``str.replace`` and similar). The ``write_mode``
        predicate, when declared, filters ``open()`` to write/append modes
        via ``_is_write_mode``.

        Star imports and dynamic imports remain out of reach (#488). The
        variable-receiver bypass for the qualified-only leaves
        (``p.replace(...)``, ``p.rename(...)``) is a pre-existing,
        deliberately-accepted gap — leaf-match would collide with
        ``str.replace`` (143 src/ sites); see #489 migration trap.

        ADR-077 §6 step 3 convergence (#489) — replaces the previous
        hardcoded baseline + per-mapping ``forbidden_additional`` shape.
        """
        write_entries = [e for e in taxonomy.all_entries if e.op_class == "write"]
        leaf_entries = {e.name: e for e in write_entries if e.match == "leaf"}
        # Qualified-match detection is sourced from the watched block only.
        # pathlib_path qualified entries (`replace`, `rename`) exist for §3
        # completeness compliance; their bare leaf names would otherwise
        # match unrelated calls like `text.replace(...)` via
        # full_attr_name's fallback to `node.attr` for unresolvable value
        # chains. See #489 migration trap.
        qualified_entries = {
            e.name: e
            for e in write_entries
            if e.match == "qualified" and e.namespace == "watched"
        }

        # Path methods whose bare names collide with str/dict methods
        # (``replace``, ``rename``): matched only when the receiver is
        # visibly a Path (#1395 W11).
        path_only = {
            e.name
            for e in write_entries
            if e.match == "qualified" and e.namespace == "pathlib_path"
        }

        alias_map = ASTHelpers.build_import_alias_map(tree)
        path_names = _path_names_by_call(tree, alias_map)
        violations: list[str] = []

        for n in ast.walk(tree):
            if not isinstance(n, ast.Call):
                continue

            attr_leaf = n.func.attr if isinstance(n.func, ast.Attribute) else None
            qualified = ASTHelpers.resolve_qualified_name(n.func, alias_map)
            # A method call on an object (``Path("a").open("w")``) is not
            # the builtin ``open``, whose mode is its second argument; the
            # fallback name of an unresolvable receiver is the bare leaf.
            call_shape = qualified if _calls_a_module(n.func, alias_map) else None

            candidates: list[tuple[str, str]] = []
            if attr_leaf and attr_leaf in leaf_entries:
                candidates.append((leaf_entries[attr_leaf].predicate or "", attr_leaf))
            if qualified and qualified in qualified_entries:
                candidates.append(
                    (qualified_entries[qualified].predicate or "", qualified)
                )
            if (
                attr_leaf in path_only
                and isinstance(n.func, ast.Attribute)
                and _is_path_expr(n.func.value, alias_map, path_names.get(n, set()))
            ):
                candidates.append(("", f"Path.{attr_leaf}"))

            for predicate, display in candidates:
                if predicate == "write_mode" and not _is_write_mode(n, call_shape):
                    continue
                violations.append(
                    f"Direct write detected: '{display}' "
                    f"(line {ASTHelpers.lineno(n)}). Use FileHandler."
                )
                break

        return violations

    @staticmethod
    # ID: f3a1c2d4-7e8b-4f9a-b6c5-2d3e4f5a6b7c
    def check_forbidden_imports_and_calls(
        tree: ast.AST,
        forbidden_imports: list[str],
        forbidden_calls: list[str],
    ) -> list[str]:
        """
        Enforces architecture.channels rules by blocking terminal-rendering primitives
        in non-UI modules.

        Detects:
        - Forbidden module imports (e.g. 'rich.console', 'rich.table')
        - Forbidden call expressions (e.g. 'Console()', 'console.print()', 'Table()')
        """
        violations: list[str] = []
        forbidden_import_set = {m.strip() for m in forbidden_imports if m.strip()}
        forbidden_call_set = {c.strip() for c in forbidden_calls if c.strip()}

        for node in ast.walk(tree):
            # Check imports: `import rich.console` or `from rich.console import ...`
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name in forbidden_import_set:
                        violations.append(
                            f"Line {node.lineno}: Forbidden import '{alias.name}'."
                        )
            elif isinstance(node, ast.ImportFrom) and node.module:
                if node.module in forbidden_import_set:
                    violations.append(
                        f"Line {node.lineno}: Forbidden import-from '{node.module}'."
                    )

            # Check calls: Console(), console.print(), Table(), etc.
            elif isinstance(node, ast.Call):
                name = ASTHelpers.full_attr_name(node.func)
                if name in forbidden_call_set:
                    violations.append(
                        f"Line {ASTHelpers.lineno(node)}: Forbidden call '{name}()'."
                    )

        return violations

    _TEMPFILE_REQUIRES_DIR: ClassVar[frozenset[str]] = frozenset(
        {
            "tempfile.TemporaryDirectory",
            "tempfile.NamedTemporaryFile",
            "tempfile.mkdtemp",
            "tempfile.mkstemp",
        }
    )
    _TEMPFILE_FORBIDDEN: ClassVar[frozenset[str]] = frozenset({"tempfile.gettempdir"})

    @staticmethod
    # ID: 3b685f57-0f85-4e12-b21d-d86a9d76bd41
    def check_tempfile_default_dir(tree: ast.AST) -> list[str]:
        """Detect tempfile.* calls that resolve to /tmp/.

        Without an explicit `dir=` kwarg, tempfile.TemporaryDirectory,
        NamedTemporaryFile, mkdtemp, and mkstemp fall through to
        tempfile.gettempdir(), which is /tmp/ on Linux — prohibited by
        CLAUDE.md. tempfile.gettempdir() is forbidden outright.

        The check only verifies that `dir=` is *present*; the kwarg's value
        is not statically validated. This is sound for the four real-world
        siblings closed by #508.

        (An earlier version of this docstring cited `write_defaults_false`
        as precedent for trusting present-but-unverified kwargs. That
        check_type dispatches but has no validator branch, so it verifies
        nothing at all — corrected under #820.)
        """
        violations: list[str] = []
        alias_map = ASTHelpers.build_import_alias_map(tree)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            callee = ASTHelpers.full_attr_name(node.func)
            resolved = ASTHelpers.resolve_qualified_name(node.func, alias_map) or callee
            if resolved in PurityChecks._TEMPFILE_FORBIDDEN:
                violations.append(
                    f"Line {ASTHelpers.lineno(node)}: '{resolved}()' is forbidden — "
                    "the system temp dir is prohibited by CLAUDE.md; use an explicit "
                    "repo-internal path under var/tmp/ instead."
                )
            elif resolved in PurityChecks._TEMPFILE_REQUIRES_DIR:
                has_dir_kwarg = any(kw.arg == "dir" for kw in node.keywords)
                if not has_dir_kwarg:
                    violations.append(
                        f"Line {ASTHelpers.lineno(node)}: '{resolved}' must pass an "
                        "explicit `dir=` keyword pointing under repo_root/var/tmp/ "
                        "(CLAUDE.md /tmp/ prohibition)."
                    )
        return violations

    @staticmethod
    # ID: 3edb55a9-492f-4c64-ba5b-48d8ec65a8af
    def check_future_annotations(tree: ast.AST) -> list[str]:
        """Detect Python files missing `from __future__ import annotations` (PEP 563)."""
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.ImportFrom)
                and node.module == "__future__"
                and any(alias.name == "annotations" for alias in node.names)
            ):
                return []
        return ["Module is missing `from __future__ import annotations` (PEP 563)"]


# Calls whose mode is the SECOND positional argument: builtin ``open(file, mode)``
# and ``tarfile.open(name, mode)``. Every other ``.open`` attribute call is read as
# ``Path.open(mode)``, mode FIRST. The ``mode=`` keyword wins in all cases (ADR-166 D5a).
_MODE_SECOND_POSITIONAL = frozenset({"open", "tarfile.open"})
_MODE_CHARS = frozenset("rwxabt+")
_WRITE_MODE_CHARS = frozenset("wxa+")
_PATH_TYPES = frozenset({"pathlib.Path", "pathlib.PurePath", "pathlib.PosixPath"})


def _calls_a_module(func: ast.expr, alias_map: dict[str, str]) -> bool:
    """True for ``open(...)`` and ``module.func(...)``; False for a method
    called on an object, whose receiver is a call, a variable or an
    expression."""
    if isinstance(func, ast.Name):
        return True
    base = func
    while isinstance(base, ast.Attribute):
        base = base.value
    return isinstance(base, ast.Name) and base.id in alias_map


def _is_path_type(node: ast.expr | None, alias_map: dict[str, str]) -> bool:
    if node is None:
        return False
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value.split("[", 1)[0].strip() in {"Path", "pathlib.Path"}
    return ASTHelpers.resolve_qualified_name(node, alias_map) in _PATH_TYPES


def _is_path_expr(node: ast.expr, alias_map: dict[str, str], names: set[str]) -> bool:
    """True when *node* is visibly a pathlib path: ``Path(...)``, a name
    bound to one in the same function, ``p / "x"``, or ``p.with_suffix(..)``
    and the like on one of those."""
    if isinstance(node, ast.Name):
        return node.id in names
    if isinstance(node, ast.Call):
        if _is_path_type(node.func, alias_map):
            return True
        func = node.func
        return (
            isinstance(func, ast.Attribute)
            and func.attr in _PATH_RETURNING
            and _is_path_expr(func.value, alias_map, names)
        )
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        return _is_path_expr(node.left, alias_map, names)
    if isinstance(node, ast.Attribute) and node.attr == "parent":
        return _is_path_expr(node.value, alias_map, names)
    return False


_PATH_RETURNING = frozenset(
    {"with_suffix", "with_name", "with_stem", "resolve", "absolute", "joinpath"}
)


def _path_names_by_call(
    tree: ast.AST, alias_map: dict[str, str]
) -> dict[ast.Call, set[str]]:
    """For each call, the names its enclosing function binds to a path: a
    parameter annotated ``Path``, or a name assigned a path expression.
    Scoped per function, so a ``p`` that is a Path in one function is not
    taken for one in another."""
    scopes: list[ast.AST] = [tree] + [
        n
        for n in ast.walk(tree)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda))
    ]
    by_call: dict[ast.Call, set[str]] = {}
    for scope in scopes:
        names: set[str] = set()
        args = getattr(scope, "args", None)
        if isinstance(args, ast.arguments):
            for arg in [*args.posonlyargs, *args.args, *args.kwonlyargs]:
                if _is_path_type(arg.annotation, alias_map):
                    names.add(arg.arg)
        body = list(_own_nodes(scope))
        for _ in range(2):  # a name bound from another path name
            for node in body:
                target, value = None, None
                if isinstance(node, ast.Assign) and len(node.targets) == 1:
                    target, value = node.targets[0], node.value
                elif isinstance(node, ast.AnnAssign):
                    target, value = node.target, node.value
                    if isinstance(target, ast.Name) and _is_path_type(
                        node.annotation, alias_map
                    ):
                        names.add(target.id)
                if isinstance(target, ast.Name) and value is not None:
                    if _is_path_expr(value, alias_map, names):
                        names.add(target.id)
        for node in body:
            if isinstance(node, ast.Call):
                by_call[node] = names
    return by_call


def _own_nodes(scope: ast.AST):
    """Nodes of *scope*, not descending into nested functions or classes."""
    stack = list(ast.iter_child_nodes(scope))
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(
            node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)
        ):
            stack.extend(ast.iter_child_nodes(node))


def _mode_argument(node: ast.Call, qualified: str | None) -> ast.expr | None:
    for kw in node.keywords:
        if kw.arg == "mode":
            return kw.value
    index = 1 if qualified in _MODE_SECOND_POSITIONAL else 0
    return node.args[index] if len(node.args) > index else None


def _is_write_mode(node: ast.Call, qualified: str | None = None) -> bool:
    """True iff the call's mode argument opens for writing (ADR-166 D5a).

    Reads only the mode argument for the call's shape (see
    ``_MODE_SECOND_POSITIONAL``) — never the file-name argument — and accepts
    it only if it is a well-formed mode: one of ``r w x a`` plus optional
    ``b t +``, with an optional tarfile compression suffix (``w:gz``, ``r|bz2``).
    Writing modes are those containing ``w``, ``x``, ``a`` or ``+``. A missing
    or non-literal mode is a read (Python's default is ``"r"``).
    """
    if qualified == "tarfile.open" and any(k.arg == "fileobj" for k in node.keywords):
        # Archive written into a caller-supplied file object (e.g. an
        # in-memory buffer later persisted through FileHandler): not a
        # filesystem write by this call.
        return False
    arg = _mode_argument(node, qualified)
    if not (isinstance(arg, ast.Constant) and isinstance(arg.value, str)):
        return False
    core = arg.value.split(":", 1)[0].split("|", 1)[0]
    if not core or len(core) > 4 or not set(core) <= _MODE_CHARS:
        return False
    if sum(core.count(c) for c in "rwxa") != 1:
        return False
    return bool(set(core) & _WRITE_MODE_CHARS)
