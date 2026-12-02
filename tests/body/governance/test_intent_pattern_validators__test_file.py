"""Tests for PatternValidators.validate_test_file_pattern (issue #574).

Closes the hallucinated-imports gap in IntentGuard.validate_generated_code
for ``pattern_id="test_file"``. The validator enforces two rules declared
in ``.intent/rules/code/imports.json``:

- ``code.imports.generated_must_resolve`` — every absolute import statement
  must resolve to an existing module on the Python path.
- ``code.imports.generated_no_relative`` — relative imports
  (``from .foo import x``) are forbidden in generated code.

The validator looks up rule statements from IntentRepository, so the source
of truth for the violation message is ``.intent/`` — not the validator code.
"""

from __future__ import annotations

import pytest

from body.governance.intent_pattern_validators import PatternValidators


# ID: edb557bc-fb64-408b-aea6-0b03c95f945b
def test_hallucinated_module_produces_must_resolve_violation() -> None:
    """The concrete #574 repro: ``from shared.domain.engine import EngineResult``.

    ``shared.domain`` does not exist in the tree. The validator must flag it
    with ``code.imports.generated_must_resolve`` and name the unresolvable
    module in the violation message.
    """
    code = "from shared.domain.engine import EngineResult\n"
    out = PatternValidators.validate_test_file_pattern(code, "tests/test_generated.py")
    assert len(out) == 1
    assert out[0].rule_name == "code.imports.generated_must_resolve"
    assert "shared.domain.engine" in out[0].message


# ID: 28a16563-b284-4e92-bf2b-95a86fa08bdc
def test_valid_imports_produce_no_violations() -> None:
    """Real repo modules + stdlib + ``__future__`` all resolve cleanly."""
    code = (
        "from __future__ import annotations\n"
        "import pytest\n"
        "from shared.path_resolver import PathResolver\n"
    )
    out = PatternValidators.validate_test_file_pattern(code, "tests/test_generated.py")
    assert out == []


# ID: 7827ea29-1505-4727-8fc0-70ef16ae568e
def test_future_imports_always_skipped() -> None:
    """``from __future__ import …`` is always valid and never flagged, even
    though ``__future__`` is technically a stdlib module — the validator
    short-circuits on it explicitly.
    """
    code = "from __future__ import annotations\n"
    out = PatternValidators.validate_test_file_pattern(code, "tests/test_generated.py")
    assert out == []


# ID: c351c94d-eeef-48ba-85cd-5d289ac3570c
def test_relative_import_is_no_relative_violation() -> None:
    """Relative imports (``level > 0``) are flagged with
    ``code.imports.generated_no_relative``.
    """
    code = "from .helpers import setup\n"
    out = PatternValidators.validate_test_file_pattern(code, "tests/test_generated.py")
    assert len(out) == 1
    assert out[0].rule_name == "code.imports.generated_no_relative"


# ID: f2b1311d-ceba-42e8-bb92-5163d463ca33
def test_double_dot_relative_import_is_no_relative_violation() -> None:
    """``from ..pkg import x`` (level=2) is reported the same way as level=1."""
    code = "from ..pkg import Thing\n"
    out = PatternValidators.validate_test_file_pattern(code, "tests/test_generated.py")
    assert len(out) == 1
    assert out[0].rule_name == "code.imports.generated_no_relative"


# ID: 01d080b1-f39f-42eb-a0a7-fc5c0e6e9840
def test_relative_import_skips_resolve_check() -> None:
    """A relative import gets the no_relative violation only — not also a
    must_resolve violation. ``from .foo import x`` has no absolute module
    name ``find_spec`` could meaningfully resolve.
    """
    code = "from .helpers import setup\n"
    out = PatternValidators.validate_test_file_pattern(code, "tests/test_generated.py")
    rule_names = {v.rule_name for v in out}
    assert rule_names == {"code.imports.generated_no_relative"}


# ID: de7fc632-4b32-4410-9a76-17e4d35e8125
def test_mixed_valid_and_hallucinated_reports_only_hallucinated() -> None:
    """When some imports are good and one is hallucinated, the validator
    reports only the hallucinated one — no false positives on the valid imports.
    """
    code = (
        "import pytest\n"
        "from shared.path_resolver import PathResolver\n"
        "from shared.domain.engine import EngineResult\n"
    )
    out = PatternValidators.validate_test_file_pattern(code, "tests/test_generated.py")
    assert len(out) == 1
    assert out[0].rule_name == "code.imports.generated_must_resolve"
    assert "shared.domain.engine" in out[0].message


# ID: 70282bac-0955-43b5-bb27-0d35519c8939
def test_multiple_hallucinated_modules_each_reported_separately() -> None:
    """Each hallucinated module produces its own violation — the validator
    walks every ImportFrom/Import node, not just the first failing one.
    """
    code = (
        "from shared.domain.engine import EngineResult\n"
        "from shared.fake.thing import Thing\n"
    )
    out = PatternValidators.validate_test_file_pattern(code, "tests/test_generated.py")
    assert len(out) == 2
    assert all(v.rule_name == "code.imports.generated_must_resolve" for v in out)


# ID: e9bf2c6e-1994-46c3-a241-e4a7c579d333
def test_plain_import_alias_form_resolves() -> None:
    """``import x.y.z`` is walked via ast.Import / Import.names, distinct from
    the ImportFrom path. A hallucinated dotted import must be flagged.
    """
    code = "import shared.domain.engine\n"
    out = PatternValidators.validate_test_file_pattern(code, "tests/test_generated.py")
    assert len(out) == 1
    assert out[0].rule_name == "code.imports.generated_must_resolve"
    assert "shared.domain.engine" in out[0].message


# ID: 1c5036eb-8e2d-4ea4-a834-da6551bdea57
def test_syntax_error_returns_empty_list() -> None:
    """A SyntaxError in the input returns an empty list — the syntax check
    is handled upstream in IntentGuard.validate_generated_code step 2;
    re-emitting from this validator would duplicate the violation.
    """
    code = "from shared import (\n"  # unterminated paren
    out = PatternValidators.validate_test_file_pattern(code, "tests/test_generated.py")
    assert out == []


# ID: 986d0ce6-e2c7-4be2-9e4c-1fafd08f66e3
def test_dispatch_via_validate_routes_to_test_file_validator() -> None:
    """``PatternValidators.validate(code, pattern_id="test_file", …)`` must
    dispatch into ``validate_test_file_pattern``, not fall through to the
    "no validator" empty-list branch.
    """
    code = "from shared.domain.engine import Thing\n"
    out = PatternValidators.validate(
        code,
        pattern_id="test_file",
        component_type="test",
        target_path="tests/test_generated.py",
    )
    assert len(out) == 1
    assert out[0].rule_name == "code.imports.generated_must_resolve"


if __name__ == "__main__":  # pragma: no cover
    pytest.main([__file__, "-v"])


def _repo_with_module(tmp_path, dotted: str):
    """A source tree under tmp_path/src holding the module *dotted*."""
    src = tmp_path / "src"
    parts = dotted.split(".")
    pkg = src
    for part in parts[:-1]:
        pkg = pkg / part
        pkg.mkdir(parents=True, exist_ok=True)
        (pkg / "__init__.py").write_text("")
    (pkg / f"{parts[-1]}.py").write_text("def f():\n    return 1\n")
    return src


# ID: 031204b3-6518-46b3-977c-665b2b53260d
def test_module_on_main_but_not_in_running_release_resolves(tmp_path) -> None:
    """A new submodule of an already-imported package, present only in the repo.

    CORE's daemon runs the live release; a module merged to main after the
    last promotion is not on its path. The generator gave up on every symbol
    of mind/logic/engines/contract.py and record_contract.py this way
    (2026-11-12 to 2026-11-14). With the repository's source tree as a root
    the import resolves.
    """
    import mind.logic  # noqa: F401  (the parent package is already imported)

    dotted = "mind.logic.zz_only_on_main_probe"
    src = _repo_with_module(tmp_path, dotted)
    code = f"from {dotted} import f\n"

    without = PatternValidators.validate_test_file_pattern(code, "tests/t.py")
    assert [v.rule_name for v in without] == ["code.imports.generated_must_resolve"]

    with_roots = PatternValidators.validate_test_file_pattern(
        code, "tests/t.py", source_roots=[src]
    )
    assert with_roots == []


# ID: ed4b68fc-b497-4287-b7ea-6fcc7890083c
def test_source_roots_do_not_hide_a_hallucinated_module(tmp_path) -> None:
    """A module in neither the running code nor the repo stays unresolvable."""
    src = _repo_with_module(tmp_path, "mind.logic.zz_real_probe")
    code = "from mind.logic.zz_not_there_probe import f\nimport zz_toplevel_absent\n"
    out = PatternValidators.validate_test_file_pattern(
        code, "tests/t.py", source_roots=[src]
    )
    assert [v.rule_name for v in out] == ["code.imports.generated_must_resolve"] * 2


# ID: 7afdf8c3-2519-482b-bda5-967fee71a16d
def test_dispatch_forwards_source_roots(tmp_path) -> None:
    """validate() passes source_roots to the test_file validator."""
    dotted = "zz_new_pkg_probe.mod"
    src = _repo_with_module(tmp_path, dotted)
    out = PatternValidators.validate(
        f"import {dotted}\n", "test_file", "test", "tests/t.py", [src]
    )
    assert out == []
