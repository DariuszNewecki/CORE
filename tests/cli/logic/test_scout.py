"""Tests for Scout CLI logic — detect phase, fallback loading, output builders.

Source: src/cli/logic/scout.py

Tests target the deterministic, I/O-light helpers that do not require an LLM
or a live CoreContext: full-repo signal extraction, fallback candidate loading,
rules/mappings document construction, and enforcement normalization invariants.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from cli.logic.scout import (
    _extract_repo_signals,
    _format_signal_report,
    _load_enforcement_catalog,
    _load_fallback_candidates,
)


# ── _extract_repo_signals ──────────────────────────────────────────────────────


def test_extract_counts_python_files(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("def foo(): pass\n")
    (tmp_path / "b.py").write_text("class Bar: pass\n")

    signals = _extract_repo_signals(tmp_path)

    assert signals["total_py_files"] == 2
    assert signals["files_parsed"] == 2
    assert signals["files_failed"] == 0


def test_extract_skips_venv_directories(tmp_path: Path) -> None:
    (tmp_path / "src.py").write_text("x = 1\n")
    venv = tmp_path / ".venv"
    venv.mkdir()
    (venv / "lib.py").write_text("x = 2\n")

    signals = _extract_repo_signals(tmp_path)

    assert signals["total_py_files"] == 1


def test_extract_counts_test_files(tmp_path: Path) -> None:
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_foo.py").write_text("def test_ok(): pass\n")
    (tmp_path / "src.py").write_text("def foo(): pass\n")

    signals = _extract_repo_signals(tmp_path)

    assert signals["test_files"] == 1


def test_extract_print_count(tmp_path: Path) -> None:
    (tmp_path / "mod.py").write_text("print('a')\nprint('b')\nx = 1\n")

    signals = _extract_repo_signals(tmp_path)

    assert signals["print_call_count"] == 2


def test_extract_bare_except_count(tmp_path: Path) -> None:
    src = (
        "try:\n    pass\nexcept:\n    pass\n"
        "try:\n    pass\nexcept Exception:\n    pass\n"
    )
    (tmp_path / "mod.py").write_text(src)

    signals = _extract_repo_signals(tmp_path)

    assert signals["bare_except_count"] == 1
    assert signals["typed_except_pass_count"] == 1


def test_extract_bare_except_does_not_count_typed(tmp_path: Path) -> None:
    src = (
        "try:\n    pass\nexcept Exception:\n    pass\n"
        "try:\n    pass\nexcept BaseException:\n    x = 1\n"
    )
    (tmp_path / "mod.py").write_text(src)

    signals = _extract_repo_signals(tmp_path)

    assert signals["bare_except_count"] == 0
    assert signals["typed_except_pass_count"] == 1


def test_extract_future_annotations(tmp_path: Path) -> None:
    (tmp_path / "with_fa.py").write_text(
        "from __future__ import annotations\ndef foo(): pass\n"
    )
    (tmp_path / "without_fa.py").write_text("def foo(): pass\n")

    signals = _extract_repo_signals(tmp_path)

    assert signals["future_annotations_files"] == 1


def test_extract_type_checking_guard(tmp_path: Path) -> None:
    src = (
        "from __future__ import annotations\n"
        "from typing import TYPE_CHECKING\n"
        "if TYPE_CHECKING:\n"
        "    import os\n"
    )
    (tmp_path / "mod.py").write_text(src)

    signals = _extract_repo_signals(tmp_path)

    assert signals["type_checking_files"] == 1


def test_extract_public_defs_and_annotations(tmp_path: Path) -> None:
    src = (
        "def public_annotated() -> None: pass\n"
        "def public_unannotated(): pass\n"
        "def _private(): pass\n"
    )
    (tmp_path / "mod.py").write_text(src)

    signals = _extract_repo_signals(tmp_path)

    assert signals["public_defs"] == 2
    assert signals["public_defs_annotated"] == 1


def test_extract_public_defs_docstring(tmp_path: Path) -> None:
    src = (
        'def with_doc() -> None:\n    """Has a docstring."""\n    pass\n'
        "def without_doc() -> None: pass\n"
    )
    (tmp_path / "mod.py").write_text(src)

    signals = _extract_repo_signals(tmp_path)

    assert signals["public_defs_docstring"] == 1


def test_extract_import_aliases_tracked(tmp_path: Path) -> None:
    (tmp_path / "mod.py").write_text("import typing as t\nimport os\n")

    signals = _extract_repo_signals(tmp_path)

    aliases = dict(signals["top_aliases"])
    assert "import typing as t" in aliases


def test_extract_empty_repo(tmp_path: Path) -> None:
    signals = _extract_repo_signals(tmp_path)

    assert signals["total_py_files"] == 0
    assert signals["files_parsed"] == 0
    assert signals["public_defs"] == 0


# ── _format_signal_report ──────────────────────────────────────────────────────


def test_format_signal_report_includes_key_fields(tmp_path: Path) -> None:
    signals = {
        "total_py_files": 10,
        "files_parsed": 10,
        "files_failed": 0,
        "test_files": 2,
        "has_src_layout": True,
        "public_defs": 20,
        "public_defs_annotated": 15,
        "public_defs_docstring": 10,
        "public_classes": 5,
        "public_classes_docstring": 4,
        "future_annotations_files": 8,
        "type_checking_files": 3,
        "bare_except_count": 1,
        "typed_except_pass_count": 0,
        "print_call_count": 2,
        "abstract_methods": 0,
        "py_typed": False,
        "top_aliases": [("import typing as t", 8)],
        "top_decorators": [("staticmethod", 5)],
        "ci_signals": {},
    }
    text = _format_signal_report(signals)

    assert "10" in text  # total files
    assert "print" in text.lower()
    assert "75%" in text  # 15/20 annotated
    assert "import typing as t" in text


def test_format_signal_report_zero_public_symbols_no_crash() -> None:
    signals = {
        "total_py_files": 1,
        "files_parsed": 1,
        "files_failed": 0,
        "test_files": 0,
        "has_src_layout": False,
        "public_defs": 0,
        "public_defs_annotated": 0,
        "public_defs_docstring": 0,
        "public_classes": 0,
        "public_classes_docstring": 0,
        "future_annotations_files": 0,
        "type_checking_files": 0,
        "bare_except_count": 0,
        "typed_except_pass_count": 0,
        "print_call_count": 0,
        "abstract_methods": 0,
        "py_typed": False,
        "top_aliases": [],
        "top_decorators": [],
        "ci_signals": {},
    }
    text = _format_signal_report(signals)
    assert "n/a" in text  # pct of 0-of-0 is n/a


def test_format_signal_report_ci_signals_included() -> None:
    signals = {
        "total_py_files": 5,
        "files_parsed": 5,
        "files_failed": 0,
        "test_files": 0,
        "has_src_layout": False,
        "public_defs": 0,
        "public_defs_annotated": 0,
        "public_defs_docstring": 0,
        "public_classes": 0,
        "public_classes_docstring": 0,
        "future_annotations_files": 0,
        "type_checking_files": 0,
        "bare_except_count": 0,
        "typed_except_pass_count": 0,
        "print_call_count": 0,
        "abstract_methods": 0,
        "py_typed": False,
        "top_aliases": [],
        "top_decorators": [],
        "ci_signals": {"mypy_configured": True, "mypy_strict": True},
    }
    text = _format_signal_report(signals)
    assert "mypy" in text
    assert "strict" in text


# ── _load_fallback_candidates ──────────────────────────────────────────────────


def test_fallback_candidates_come_from_the_shipped_starter_pack(tmp_path: Path) -> None:
    """Fallback reads the starter pack the wheel ships; no embedded copy (#1387 C5)."""
    pack = yaml.safe_load(
        (
            Path(__file__).resolve().parents[3]
            / "src/shared/_packs/starter_python.yaml"
        ).read_text(encoding="utf-8")
    )

    candidates = _load_fallback_candidates(tmp_path)

    assert [c["rule_id"] for c in candidates] == [
        "scout." + r["id"].split(".", 1)[-1] for r in pack["rules"]
    ]
    assert [c["statement"] for c in candidates] == [
        r["statement"] for r in pack["rules"]
    ]
    # engine is NOT present here — it's added by _match_enforcement in induce_rules()
    assert all("engine" not in c for c in candidates)


# ── _load_enforcement_catalog ─────────────────────────────────────────────────


def test_enforcement_catalog_comes_from_the_shipped_prompt(tmp_path: Path) -> None:
    """A repo without its own prompt root gets the bundled catalog in full (#1387 C5)."""
    shipped = yaml.safe_load(
        (
            Path(__file__).resolve().parents[3]
            / "src/shared/_prompts/scout_rule_inducer/enforcement_catalog.yaml"
        ).read_text(encoding="utf-8")
    )["entries"]

    assert _load_enforcement_catalog(tmp_path) == shipped


# ── _build_rules_document ─────────────────────────────────────────────────────


def _make_candidate(**overrides: object) -> dict:
    base: dict = {
        "rule_id": "scout.docstrings",
        "statement": "Public functions MUST have a docstring.",
        "enforcement": "reporting",
        "rationale": "~50% missing",
        "engine": "ast_gate",
        "params": {"check_type": "docstrings_present"},
        "scope": {"applies_to": ["src/**/*.py"], "excludes": []},
        "evidence_sample": "",
        "ramp_note": "",
        "enforcement_matched": True,
    }
    return {**base, **overrides}


# ── _build_mappings_document ──────────────────────────────────────────────────


# ── Candidate cache helpers ────────────────────────────────────────────────────


_SAMPLE_CANDIDATES = [
    {
        "rule_id": "scout.no_print",
        "statement": "MUST NOT use print().",
        "enforcement": "reporting",
        "rationale": "6 print() calls found.",
        "evidence_sample": "",
        "ramp_note": "",
    }
]
