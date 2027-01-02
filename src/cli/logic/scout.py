# src/cli/logic/scout.py

"""
BYOR Scout — Phase B rule induction (ADR-119 D2/D3/D5/D7).

`core project scout <target> [--write]` samples the target repo's source
code, calls ScoutInducer (Mind) to produce governance observations, matches each
observation to an enforcement mechanism via the catalog, walks the operator
through per-rule ratification (D5 — no --accept-all), and writes the confirmed
set to:
  <target>/.intent/rules/scout_inducted.json
  <target>/.intent/enforcement/mappings/scout.yaml

Observation and enforcement are separate concerns:
- The LLM observes what the repo's patterns suggest should be governed.
- CORE maps each observation to an engine + params via the enforcement catalog.
- The human ratifies both the governance intent and the proposed enforcement.

LLM-unavailable fallback (D7): when no cognitive_service is reachable, presents
the four rules of the shipped starter pack (shared._packs) as the candidate menu.
Per-rule ratification still applies. Fallback candidates also go through catalog
matching for consistency.

CONSTITUTIONAL NOTES:
- Mind is imported lazily (inside the function body) to keep the layer boundary
  explicit — analogous to gap_analysis_service.py importing GRCApplicabilityGate.
- File writes use direct stdlib (Path.write_text / Path.mkdir), same as byor.py.
  scout.py is excluded in mutation_surface.yaml; IntentGuard would block any
  route through FileHandler or ActionExecutor for .intent/ paths.
- No writes to /tmp. Parent dirs are created via Path.mkdir(parents=True).
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml
from rich.console import Console

from shared.infrastructure.bundled_packs import bundled_packs_root
from shared.infrastructure.bundled_prompts import bundled_prompt, uses_release_prompts
from shared.logger import getLogger
from shared.path_resolver import PathResolver


if TYPE_CHECKING:
    from importlib.resources.abc import Traversable


logger = getLogger(__name__)
console = Console()

# Fallback menu — ADR-119 D7: the starter pack the wheel ships (shared._packs).
_STARTER_PACK_FILE = "starter_python.yaml"

# Scout prompt artifact; carries the enforcement catalog.
_SCOUT_PROMPT = "scout_rule_inducer"
_CATALOG_FILE = "enforcement_catalog.yaml"

# ── Detect helpers ─────────────────────────────────────────────────────────────

_SKIP_DIR_PARTS: frozenset[str] = frozenset(
    {".venv", "venv", "build", "dist", "__pycache__", "node_modules", ".git"}
)


def _should_include_file(p: Path, root: Path) -> bool:
    """Return True unless the file lives inside a directory we always skip."""
    try:
        rel = p.relative_to(root)
    except ValueError:
        return True
    return not any(part in _SKIP_DIR_PARTS for part in rel.parts)


def _get_decorator_name(node: ast.expr) -> str:
    """Extract the leaf identifier from a decorator node."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Call):
        return _get_decorator_name(node.func)
    return ""


def _has_docstring(
    node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef,
) -> bool:
    """Return True if the first statement in the body is a string constant."""
    return (
        bool(node.body)
        and isinstance(node.body[0], ast.Expr)
        and isinstance(node.body[0].value, ast.Constant)
        and isinstance(node.body[0].value.value, str)
    )


def _extract_ci_signals(target_root: Path) -> dict[str, Any]:
    """Read mypy/ruff configuration from pyproject.toml, if present."""
    pyproject = target_root / "pyproject.toml"
    if not pyproject.exists():
        return {}
    try:
        import tomllib

        with pyproject.open("rb") as f:
            doc = tomllib.load(f)
        tool = doc.get("tool", {})
        result: dict[str, Any] = {}
        mypy = tool.get("mypy", {})
        if mypy:
            result["mypy_configured"] = True
            if mypy.get("strict"):
                result["mypy_strict"] = True
        ruff = tool.get("ruff", {})
        ruff_select = ruff.get("lint", {}).get("select") or ruff.get("select")
        if ruff_select:
            result["ruff_select"] = list(ruff_select)[:12]
        return result
    except Exception:
        return {}


def _extract_repo_signals(target_root: Path) -> dict[str, Any]:
    """Walk the full repository and extract aggregate AST-based governance signals.

    ADR-119 D3 B1: replaces file-sampling with a full-repo AST pass. Every .py
    file is parsed; aggregate counts and ratios replace raw file excerpts. The
    LLM receives measurements, not source text — more token-efficient and
    deterministic across runs on the same commit.
    """
    all_py = sorted(
        p for p in target_root.rglob("*.py") if _should_include_file(p, target_root)
    )

    files_parsed = 0
    files_failed = 0
    test_file_count = 0
    public_defs = 0
    public_defs_docstring = 0
    public_defs_annotated = 0
    public_classes = 0
    public_classes_docstring = 0
    future_annotations_files = 0
    type_checking_files = 0
    bare_except_count = 0
    typed_except_pass_count = 0
    print_call_count = 0
    abstract_methods = 0
    import_alias_counts: dict[str, int] = {}
    decorator_counts: dict[str, int] = {}

    for py_file in all_py:
        try:
            source = py_file.read_text(encoding="utf-8", errors="replace")
            tree = ast.parse(source, filename=str(py_file))
        except Exception:
            files_failed += 1
            continue
        files_parsed += 1

        name = py_file.name
        if name.startswith("test_") or name.endswith("_test.py"):
            test_file_count += 1

        file_has_future = False
        file_has_type_checking = False

        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                if node.module == "__future__" and any(
                    a.name == "annotations" for a in node.names
                ):
                    file_has_future = True

            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.asname:
                        key = f"import {alias.name} as {alias.asname}"
                        import_alias_counts[key] = import_alias_counts.get(key, 0) + 1

            elif isinstance(node, ast.If):
                test = node.test
                if (isinstance(test, ast.Name) and test.id == "TYPE_CHECKING") or (
                    isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"
                ):
                    file_has_type_checking = True

            elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                if not node.name.startswith("_"):
                    public_defs += 1
                    if node.returns is not None:
                        public_defs_annotated += 1
                    if _has_docstring(node):
                        public_defs_docstring += 1
                    for dec in node.decorator_list:
                        dec_name = _get_decorator_name(dec)
                        if dec_name:
                            decorator_counts[dec_name] = (
                                decorator_counts.get(dec_name, 0) + 1
                            )
                        if dec_name == "abstractmethod":
                            abstract_methods += 1

            elif isinstance(node, ast.ClassDef):
                if not node.name.startswith("_"):
                    public_classes += 1
                    if _has_docstring(node):
                        public_classes_docstring += 1

            elif isinstance(node, ast.ExceptHandler):
                if node.type is None:
                    bare_except_count += 1
                elif len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                    typed_except_pass_count += 1

            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id == "print":
                    print_call_count += 1

        if file_has_future:
            future_annotations_files += 1
        if file_has_type_checking:
            type_checking_files += 1

    return {
        "total_py_files": len(all_py),
        "files_parsed": files_parsed,
        "files_failed": files_failed,
        "test_files": test_file_count,
        "has_src_layout": (target_root / "src").is_dir(),
        "public_defs": public_defs,
        "public_defs_docstring": public_defs_docstring,
        "public_defs_annotated": public_defs_annotated,
        "public_classes": public_classes,
        "public_classes_docstring": public_classes_docstring,
        "future_annotations_files": future_annotations_files,
        "type_checking_files": type_checking_files,
        "bare_except_count": bare_except_count,
        "typed_except_pass_count": typed_except_pass_count,
        "print_call_count": print_call_count,
        "abstract_methods": abstract_methods,
        "py_typed": (target_root / "py.typed").exists()
        or bool(list(target_root.glob("src/*/py.typed"))),
        "top_aliases": sorted(import_alias_counts.items(), key=lambda x: -x[1])[:8],
        "top_decorators": sorted(decorator_counts.items(), key=lambda x: -x[1])[:8],
        "ci_signals": _extract_ci_signals(target_root),
    }


def _format_signal_report(signals: dict[str, Any]) -> str:
    """Format aggregate repo signals as a structured text report for the LLM."""
    total = signals["total_py_files"]
    parsed = signals["files_parsed"]
    failed = signals["files_failed"]
    test_files = signals["test_files"]
    pub_defs = signals["public_defs"]
    annotated = signals["public_defs_annotated"]
    defs_doc = signals["public_defs_docstring"]
    pub_cls = signals["public_classes"]
    cls_doc = signals["public_classes_docstring"]
    future_ann = signals["future_annotations_files"]
    tc_files = signals["type_checking_files"]
    bare_exc = signals["bare_except_count"]
    typed_pass = signals["typed_except_pass_count"]
    prints = signals["print_call_count"]
    abstract = signals["abstract_methods"]
    py_typed = signals["py_typed"]

    # ID: 685a18bf-124b-4200-b005-5be86075cdf7
    def pct(n: int, of: int) -> str:
        return f"{int(n / of * 100)}%" if of else "n/a"

    parts: list[str] = [
        f"Python files: {total} total  {parsed} parsed  {failed} failed  {test_files} test files",
        f"Project layout: {'src/' if signals.get('has_src_layout') else 'flat'}  py.typed: {'yes' if py_typed else 'no'}",
        "",
        "Public symbols (full-repo, non-underscore functions and classes):",
        f"  functions/methods : {pub_defs}",
        f"    with return annotation : {annotated}  ({pct(annotated, pub_defs)})",
        f"    with docstring         : {defs_doc}  ({pct(defs_doc, pub_defs)})",
        f"  classes           : {pub_cls}",
        f"    with docstring         : {cls_doc}  ({pct(cls_doc, pub_cls)})",
        "",
        "Pattern counts (full-repo):",
        f"  from __future__ import annotations : {future_ann} files  ({pct(future_ann, parsed)})",
        f"  if TYPE_CHECKING guard             : {tc_files} files",
        f"  bare except (untyped)              : {bare_exc}",
        f"  typed except + pass (silenced)     : {typed_pass}",
        f"  print() calls                      : {prints}",
        f"  @abstractmethod usage              : {abstract}",
    ]

    top_aliases = signals.get("top_aliases", [])
    if top_aliases:
        parts += ["", "Import aliasing patterns (top by file count):"]
        for alias, count in top_aliases:
            parts.append(f"  {alias}  →  {count} files")

    top_dec = signals.get("top_decorators", [])
    if top_dec:
        parts += ["", "Decorator inventory (top by usage count):"]
        for dec, count in top_dec:
            parts.append(f"  @{dec}  →  {count} uses")

    ci = signals.get("ci_signals", {})
    if ci:
        parts += ["", "CI / tooling:"]
        if "mypy_configured" in ci:
            strict = ci.get("mypy_strict", False)
            parts.append(
                f"  mypy: configured  {'strict=true' if strict else 'non-strict'}"
            )
        ruff_select = ci.get("ruff_select")
        if ruff_select:
            parts.append(f"  ruff select: {ruff_select}")

    return "\n".join(parts)


# ── Enforcement catalog (ADR-119 separation of observation from enforcement) ────


def _scout_prompt_dir(core_root: Path) -> Path | Traversable:
    """The Scout prompt artifact: the repository's prompt root first, the bundle
    second; an installed release uses its own copy of CORE's prompts."""
    prompts_dir = PathResolver(core_root).prompts_dir
    repo_dir = prompts_dir / _SCOUT_PROMPT
    if repo_dir.is_dir() and not uses_release_prompts(prompts_dir):
        return repo_dir
    bundled = bundled_prompt(_SCOUT_PROMPT)
    if bundled is None:
        raise RuntimeError(
            f"Scout prompt '{_SCOUT_PROMPT}' is not in the installed package. "
            "This is a packaging error — please report it."
        )
    return bundled


def _load_enforcement_catalog(core_root: Path) -> list[dict[str, Any]]:
    """Load the Scout enforcement catalog.

    Maps governance intent labels to engine + params. Read from the Scout
    prompt artifact (repository prompt root first, shipped bundle second);
    there is no embedded copy (#1387 C5).
    """
    catalog = _scout_prompt_dir(core_root).joinpath(_CATALOG_FILE)
    doc = yaml.safe_load(catalog.read_text(encoding="utf-8"))
    entries = doc.get("entries") if isinstance(doc, dict) else None
    if not entries:
        raise RuntimeError(f"Scout enforcement catalog has no entries: {catalog}")
    return entries


def _match_enforcement(
    candidate: dict[str, Any],
    catalog: list[dict[str, Any]],
) -> dict[str, Any]:
    """Match a candidate's rule_id to a catalog entry.

    Strips the 'scout.' prefix, then tries:
    1. Exact match against the catalog entry's 'id' field.
    2. Substring match against the entry's 'match_keys'.

    Augments the candidate with engine/params/scope on match and sets
    'enforcement_matched'. Unmatched candidates are declared-only (rules.json
    only, no enforcement mapping).
    """
    rule_id = candidate.get("rule_id", "")
    bare = rule_id.split(".", 1)[-1] if "." in rule_id else rule_id

    for entry in catalog:
        if bare == entry.get("id", ""):
            return _augment(candidate, entry)
        for key in entry.get("match_keys", []):
            if key in bare or bare in key:
                return _augment(candidate, entry)

    return {**candidate, "enforcement_matched": False}


def _augment(candidate: dict[str, Any], entry: dict[str, Any]) -> dict[str, Any]:
    """Merge catalog enforcement details into a candidate observation."""
    return {
        **candidate,
        "engine": entry["engine"],
        "params": entry.get("params", {}),
        "scope": entry.get(
            "scope_default", {"applies_to": ["**/*.py"], "excludes": []}
        ),
        "enforcement_matched": True,
    }


# ── Fallback helpers (ADR-119 D7) ─────────────────────────────────────────────


def _load_fallback_candidates(core_root: Path) -> list[dict[str, Any]]:
    """Load the starter rules as fallback candidates (ADR-119 D7).

    Reads the starter pack the wheel ships, so source checkouts and
    `pip install core-runtime` see the same four rules (#1387 C5). Produces observation-only candidates — they go through
    catalog matching like LLM-produced candidates.
    """
    pack = yaml.safe_load(
        bundled_packs_root().joinpath(_STARTER_PACK_FILE).read_text(encoding="utf-8")
    )
    raw_rules: list[dict[str, Any]] = pack["rules"]

    candidates: list[dict[str, Any]] = []
    for rule in raw_rules:
        old_id: str = rule.get("id", "")
        new_id = (
            "scout." + old_id.split(".", 1)[-1] if "." in old_id else f"scout.{old_id}"
        )
        candidates.append(
            {
                "rule_id": new_id,
                "statement": rule.get("statement", ""),
                "enforcement": rule.get("enforcement", "reporting"),
                "rationale": rule.get("rationale")
                or "(universal rule — LLM fallback menu)",
                "evidence_sample": "",
                "ramp_note": "",
            }
        )
    return candidates
