# tests/body/evaluators/test_test_gap_evaluator.py
"""Tests for TestGapEvaluator (ADR-133 D1/D2)."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from body.evaluators.test_gap_evaluator import (
    TestGapEvaluator,
    _extract_public_symbols,
    _extract_tested_names,
)


# ── _extract_public_symbols ──────────────────────────────────────────────────


def test_extract_public_symbols_returns_top_level_functions(tmp_path):
    src = tmp_path / "foo.py"
    src.write_text("def public_fn(a, b): pass\ndef _private(x): pass\n")
    result = _extract_public_symbols(src)
    assert len(result) == 1
    assert result[0].name == "public_fn"
    assert result[0].kind == "function"


def test_extract_public_symbols_returns_top_level_classes(tmp_path):
    src = tmp_path / "bar.py"
    src.write_text("class MyClass:\n    pass\nclass _Hidden:\n    pass\n")
    result = _extract_public_symbols(src)
    assert len(result) == 1
    assert result[0].name == "MyClass"
    assert result[0].kind == "class"


def test_extract_public_symbols_excludes_nested_functions(tmp_path):
    src = tmp_path / "nested.py"
    src.write_text("def outer():\n    def inner(): pass\n    return inner\n")
    result = _extract_public_symbols(src)
    assert len(result) == 1
    assert result[0].name == "outer"


def test_extract_public_symbols_async_function(tmp_path):
    src = tmp_path / "async_fn.py"
    src.write_text("async def fetch(url: str) -> str: ...\n")
    result = _extract_public_symbols(src)
    assert result[0].kind == "function"
    assert "async def" in result[0].signature


def test_extract_public_symbols_raises_on_syntax_error(tmp_path):
    src = tmp_path / "bad.py"
    src.write_text("def broken(\n")
    with pytest.raises(SyntaxError):
        _extract_public_symbols(src)


# ── _extract_public_symbols — class method extraction (ADR-133 D2) ──────────


def test_extract_public_symbols_extracts_class_methods(tmp_path):
    src = tmp_path / "svc.py"
    src.write_text(
        "class MyService:\n"
        "    def execute(self): pass\n"
        "    def validate(self): pass\n"
        "    def _internal(self): pass\n"
    )
    result = _extract_public_symbols(src)
    names = [s.name for s in result]
    assert "MyService" in names
    assert "MyService.execute" in names
    assert "MyService.validate" in names
    assert "MyService._internal" not in names


def test_extract_public_symbols_excludes_dunder_methods(tmp_path):
    src = tmp_path / "svc.py"
    src.write_text(
        "class MyService:\n"
        "    def __init__(self): pass\n"
        "    def __repr__(self): pass\n"
        "    def execute(self): pass\n"
    )
    result = _extract_public_symbols(src)
    names = [s.name for s in result]
    assert "MyService.__init__" not in names
    assert "MyService.__repr__" not in names
    assert "MyService.execute" in names


def test_extract_public_symbols_method_kind(tmp_path):
    src = tmp_path / "svc.py"
    src.write_text("class Foo:\n    def bar(self): pass\n")
    result = _extract_public_symbols(src)
    method = next(s for s in result if s.name == "Foo.bar")
    assert method.kind == "method"


def test_extract_public_symbols_async_method(tmp_path):
    src = tmp_path / "svc.py"
    src.write_text("class Foo:\n    async def run(self): pass\n")
    result = _extract_public_symbols(src)
    method = next(s for s in result if s.name == "Foo.run")
    assert "async def" in method.signature


# ── _extract_tested_names ────────────────────────────────────────────────────


def test_extract_tested_names_basic(tmp_path):
    test_file = tmp_path / "test_foo.py"
    test_file.write_text(
        "def test_public_fn(): assert True\n"
        "def test_another(): assert True\n"
        "def helper(): pass\n"
    )
    names = _extract_tested_names(test_file)
    assert names == {"public_fn", "another"}


def test_extract_tested_names_empty_file(tmp_path):
    test_file = tmp_path / "test_empty.py"
    test_file.write_text("")
    assert _extract_tested_names(test_file) == set()


def test_extract_tested_names_class_based_methods(tmp_path):
    test_file = tmp_path / "test_svc.py"
    test_file.write_text(
        "class TestMyService:\n"
        "    def test_execute(self): assert True\n"
        "    def test_validate(self): assert True\n"
        "    def helper(self): pass\n"
    )
    names = _extract_tested_names(test_file)
    assert "MyService.execute" in names
    assert "MyService.validate" in names
    assert "MyService.helper" not in names


def test_extract_tested_names_mixed_flat_and_class(tmp_path):
    test_file = tmp_path / "test_mixed.py"
    test_file.write_text(
        "def test_top_level(): pass\nclass TestWorker:\n    def test_run(self): pass\n"
    )
    names = _extract_tested_names(test_file)
    assert "top_level" in names
    assert "Worker.run" in names


# ── TestGapEvaluator.execute ─────────────────────────────────────────────────


@pytest.fixture
def repo_root(tmp_path):
    (tmp_path / "src" / "mypkg").mkdir(parents=True)
    (tmp_path / "tests" / "mypkg").mkdir(parents=True)
    return tmp_path


@pytest.fixture
def evaluator(repo_root):
    return TestGapEvaluator(repo_root=repo_root)


@pytest.mark.asyncio
async def test_evaluate_all_symbols_untested(repo_root, evaluator):
    src = repo_root / "src" / "mypkg" / "service.py"
    src.write_text("def alpha(): pass\ndef beta(): pass\n")

    with patch(
        "body.evaluators.test_gap_evaluator.source_to_test_path",
        return_value="tests/mypkg/service/test_generated.py",
    ):
        result = await evaluator.execute(source_file="src/mypkg/service.py")

    assert result.ok
    assert result.data["gap_count"] == 2
    assert result.data["covered_count"] == 0
    assert {g["name"] for g in result.data["gaps"]} == {"alpha", "beta"}


@pytest.mark.asyncio
async def test_evaluate_partial_coverage(repo_root, evaluator):
    src = repo_root / "src" / "mypkg" / "service.py"
    src.write_text("def alpha(): pass\ndef beta(): pass\n")
    test_dir = repo_root / "tests" / "mypkg" / "service"
    test_dir.mkdir(parents=True, exist_ok=True)
    (test_dir / "test_generated.py").write_text("def test_alpha(): assert True\n")

    with patch(
        "body.evaluators.test_gap_evaluator.source_to_test_path",
        return_value="tests/mypkg/service/test_generated.py",
    ):
        result = await evaluator.execute(source_file="src/mypkg/service.py")

    assert result.ok
    assert result.data["gap_count"] == 1
    assert result.data["covered_count"] == 1
    assert result.data["gaps"][0]["name"] == "beta"


@pytest.mark.asyncio
async def test_evaluate_no_gaps_when_all_covered(repo_root, evaluator):
    src = repo_root / "src" / "mypkg" / "service.py"
    src.write_text("def alpha(): pass\n")
    test_dir = repo_root / "tests" / "mypkg" / "service"
    test_dir.mkdir(parents=True, exist_ok=True)
    (test_dir / "test_generated.py").write_text("def test_alpha(): assert True\n")

    with patch(
        "body.evaluators.test_gap_evaluator.source_to_test_path",
        return_value="tests/mypkg/service/test_generated.py",
    ):
        result = await evaluator.execute(source_file="src/mypkg/service.py")

    assert result.ok
    assert result.data["gap_count"] == 0


@pytest.mark.asyncio
async def test_evaluate_returns_not_ok_for_missing_source(repo_root, evaluator):
    with patch(
        "body.evaluators.test_gap_evaluator.source_to_test_path",
        return_value="tests/mypkg/missing/test_generated.py",
    ):
        result = await evaluator.execute(source_file="src/mypkg/missing.py")

    assert not result.ok
    assert "not found" in result.data["error"]


@pytest.mark.asyncio
async def test_evaluate_returns_not_ok_for_invalid_path(repo_root, evaluator):
    with patch(
        "body.evaluators.test_gap_evaluator.source_to_test_path",
        side_effect=ValueError("bad path"),
    ):
        result = await evaluator.execute(source_file="not/a/src/path.py")

    assert not result.ok
    assert "bad path" in result.data["error"]


@pytest.mark.asyncio
async def test_evaluate_includes_class_methods_in_gaps(repo_root, evaluator):
    src = repo_root / "src" / "mypkg" / "service.py"
    src.write_text(
        "class MyService:\n"
        "    def execute(self): pass\n"
        "    def validate(self): pass\n"
        "    def _internal(self): pass\n"
    )

    with patch(
        "body.evaluators.test_gap_evaluator.source_to_test_path",
        return_value="tests/mypkg/service/test_generated.py",
    ):
        result = await evaluator.execute(source_file="src/mypkg/service.py")

    assert result.ok
    gap_names = {g["name"] for g in result.data["gaps"]}
    assert "MyService" in gap_names
    assert "MyService.execute" in gap_names
    assert "MyService.validate" in gap_names
    assert "MyService._internal" not in gap_names


@pytest.mark.asyncio
async def test_evaluate_class_method_covered_by_test_class(repo_root, evaluator):
    src = repo_root / "src" / "mypkg" / "service.py"
    src.write_text("class MyService:\n    def execute(self): pass\n")
    test_dir = repo_root / "tests" / "mypkg" / "service"
    test_dir.mkdir(parents=True, exist_ok=True)
    (test_dir / "test_generated.py").write_text(
        "class TestMyService:\n    def test_execute(self): assert True\n"
    )

    with patch(
        "body.evaluators.test_gap_evaluator.source_to_test_path",
        return_value="tests/mypkg/service/test_generated.py",
    ):
        result = await evaluator.execute(source_file="src/mypkg/service.py")

    assert result.ok
    gap_names = {g["name"] for g in result.data["gaps"]}
    covered_names = {g["name"] for g in result.data["already_covered"]}
    assert "MyService.execute" in covered_names
    assert "MyService.execute" not in gap_names


@pytest.mark.asyncio
async def test_evaluate_flat_class_underscore_method_name_counts_as_covered(
    repo_root, evaluator
):
    """The generator lands methods as test_<Class>_<method> (the prompt's
    test_{symbol_name} with '.' not being an identifier). That must count,
    or the remediator re-mints the symbol after every landing."""
    src = repo_root / "src" / "mypkg" / "service.py"
    src.write_text("class Svc:\n    def run(self): pass\n    def stop(self): pass\n")
    test_dir = repo_root / "tests" / "mypkg" / "service"
    test_dir.mkdir(parents=True, exist_ok=True)
    (test_dir / "test_generated.py").write_text(
        "def test_Svc(): assert True\ndef test_Svc_run(): assert True\n"
    )

    with patch(
        "body.evaluators.test_gap_evaluator.source_to_test_path",
        return_value="tests/mypkg/service/test_generated.py",
    ):
        result = await evaluator.execute(source_file="src/mypkg/service.py")

    assert result.ok
    assert {g["name"] for g in result.data["gaps"]} == {"Svc.stop"}
    assert result.data["covered_count"] == 2


@pytest.mark.asyncio
async def test_evaluate_snake_case_method_name_counts_as_covered(repo_root, evaluator):
    """The LLM also writes test_svc_class_run for SvcClass.run; that counts too."""
    src = repo_root / "src" / "mypkg" / "service.py"
    src.write_text("class SvcClass:\n    def run(self): pass\n")
    test_dir = repo_root / "tests" / "mypkg" / "service"
    test_dir.mkdir(parents=True, exist_ok=True)
    (test_dir / "test_generated.py").write_text(
        "def test_svc_class(): assert True\ndef test_svc_class_run(): assert True\n"
    )

    with patch(
        "body.evaluators.test_gap_evaluator.source_to_test_path",
        return_value="tests/mypkg/service/test_generated.py",
    ):
        result = await evaluator.execute(source_file="src/mypkg/service.py")

    assert result.ok
    assert result.data["gap_count"] == 0


async def _evaluate(repo_root, evaluator, source: str, tests: str):
    (repo_root / "src" / "mypkg" / "service.py").write_text(source)
    test_dir = repo_root / "tests" / "mypkg" / "service"
    test_dir.mkdir(parents=True, exist_ok=True)
    (test_dir / "test_generated.py").write_text(tests)
    with patch(
        "body.evaluators.test_gap_evaluator.source_to_test_path",
        return_value="tests/mypkg/service/test_generated.py",
    ):
        return await evaluator.execute(source_file="src/mypkg/service.py")


@pytest.mark.asyncio
async def test_bare_method_test_covers_unique_method(repo_root, evaluator):
    """Regression (2026-10-03): test_check_logger_not_presentation never counted
    for LoggingChecks.check_logger_not_presentation, so it was re-minted 8 times."""
    result = await _evaluate(
        repo_root,
        evaluator,
        "class LoggingChecks:\n    def check_logger(self): pass\n",
        "def test_check_logger(): assert True\n",
    )
    covered = {c["name"] for c in result.data["already_covered"]}
    assert "LoggingChecks.check_logger" in covered


@pytest.mark.asyncio
async def test_bare_method_test_does_not_cover_ambiguous_method(repo_root, evaluator):
    """`verify` on two classes: a bare test_verify proves neither."""
    result = await _evaluate(
        repo_root,
        evaluator,
        "class A:\n    def verify(self): pass\nclass B:\n    def verify(self): pass\n",
        "def test_verify(): assert True\n",
    )
    gaps = {g["name"] for g in result.data["gaps"]}
    assert {"A.verify", "B.verify"} <= gaps


# ID: 2e8f4a16-9c3b-4d75-a1e6-5b0d7c9f3a82
@pytest.mark.asyncio
async def test_tests_waiting_for_delivery_count_as_covered(repo_root):
    """A test on CORE's delivery branch is not on HEAD until its pull request
    merges; it must not be generated again meanwhile."""
    src = repo_root / "src" / "mypkg" / "service.py"
    src.write_text("def alpha(): pass\ndef beta(): pass\n")
    asked: list[str] = []

    def pending(test_file: str) -> str:
        asked.append(test_file)
        return "def test_alpha(): assert True\n"

    evaluator = TestGapEvaluator(repo_root=repo_root, pending_source=pending)
    with patch(
        "body.evaluators.test_gap_evaluator.source_to_test_path",
        return_value="tests/mypkg/service/test_generated.py",
    ):
        result = await evaluator.execute(source_file="src/mypkg/service.py")

    assert asked == ["tests/mypkg/service/test_generated.py"]
    assert [g["name"] for g in result.data["gaps"]] == ["beta"]
    assert result.data["covered_count"] == 1


@pytest.mark.asyncio
async def test_execute_refuses_a_source_symlinked_outside_the_repo(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.py").write_text("def leaked(): pass\n")
    repo = tmp_path / "repo"
    (repo / "src").mkdir(parents=True)
    (repo / "src" / "pkg").symlink_to(outside)
    result = await TestGapEvaluator(repo_root=repo).execute(
        source_file="src/pkg/secret.py"
    )
    assert not result.ok
    assert "outside repo_root" in result.data["error"]
