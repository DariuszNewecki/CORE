# src/will/autonomy/order_tester.py
"""The independent test of an order (CORE-REQ-006).

The AI that writes an order's code used to write its test too, and both could
hold the same mistake (#1680). Here another call writes the test first, from the
order and today's code alone: not from the plan, whose misreading must not reach
both. The test gets the shape it will have in the patch, is checked by ruff and is
run on today's code, all before the builder is paid (#1784). The builder
never sees it, so nothing here goes into the ``LimbWorkspace``.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any

from body.atomic.validation_details import capped
from body.sandbox.repo_tests import DEFAULT_TIMEOUT_SEC
from body.services.draft_patch_service import shape_and_lint
from shared.ai.prompt_model import OutputContractError, PromptModel
from shared.infrastructure.context.service import describe_available_code
from shared.infrastructure.intent.test_coverage_paths import (
    load_test_coverage_config,
    source_to_test_path,
)
from shared.infrastructure.llm.answer_keeper import KeptAnswer, keep_answers
from shared.logger import getLogger
from shared.models.refusal_result import RefusalResult
from will.agents.code_generation.extraction import extract_code_constitutionally
from will.orchestration.decision_tracer import DecisionTracer
from will.test_generation.sandbox import PytestSandboxRunner


if TYPE_CHECKING:
    from shared.context import CoreContext

logger = getLogger(__name__)

PROMPT = "order_test"
_NEW, _STAYS = "test_new_", "test_stays_"
_TRIES = 2
_QUESTION = re.compile(r"^\W*CANNOT TEST\b[\s:*]*", re.MULTILINE)
_SECOND_TRY = (
    "\n\nYour test cannot be used yet. It was run on today's code, before any "
    "change, and this is what happened:\n\n{answer}\n\n{problem}\n\n"
    "Give the complete answer again in the same form."
)


# ID: df4ca9e5-3412-4389-813f-893008025f89
class NoOrderTestError(Exception):
    """There is no usable test, so the order ends before its code is written."""

    def __init__(self, reason: str, detail: str) -> None:
        super().__init__(detail)
        self.reason = reason


@dataclass(frozen=True)
# ID: 957b08ae-3222-4fa5-bc5d-d4b0b2769ad1
class OrderTest:
    """A test that was run on today's code. ``sentences`` says per test name
    what it checks; ``failed_before`` holds the tests that failed then."""

    path: str
    code: str
    sentences: dict[str, str]
    failed_before: frozenset[str]
    written_by: str

    # ID: 631636a5-47d9-471c-83f7-7ab61f481762
    def kept_promises(self) -> list[str]:
        """For the approver, once every test passes."""
        new, stays = "New: failed before, passes now", "Stays as it was"
        return [
            f"{new if name in self.failed_before else stays} - {sentence}"
            for name, sentence in self.sentences.items()
        ]

    # ID: edb6f3a3-63d0-4fad-a316-2e429d26439d
    def not_met(self, failed_tests: Iterable[str]) -> list[str]:
        """The sentences of this file's tests among *failed_tests* (pytest node
        ids, or the file's path when none of it could run)."""
        mine = [node for node in failed_tests if node.partition("::")[0] == self.path]
        names = {node.split("::")[-1].split("[", 1)[0] for node in mine if "::" in node}
        met_not = [text for name, text in self.sentences.items() if name in names]
        if mine and not met_not:
            return [
                f"none of it could be run on the changed code: {text}"
                for text in self.sentences.values()
            ]
        return met_not


# ID: 4cad687c-b1ba-4c55-8168-e9c90c5b84c3
def source_block(path: str, text: str) -> str:
    """One file as the prompt shows it."""
    return f"## {path}\n```python\n{text}\n```"


# ID: 583a59a9-5d8d-49c8-ac59-aad68d4c9012
def order_test_path(sources: list[str], run_id: str) -> str:
    """A new file beside the other tests of the first changed source file; at the
    top of the test tree when no changed file has tests of its own."""
    config = load_test_coverage_config()
    folder = str(config.get("test_root", "tests"))
    for source in sources:
        try:
            if source.endswith(".py"):
                tests = source_to_test_path(source, config)
                folder = str(PurePosixPath(tests).parent)
                break
        except ValueError:  # not under the source tree
            continue
    return f"{folder}/test_order_{run_id[:8]}.py"


# ID: 1c416766-bc5d-4d59-a864-12266dbe4689
async def write_order_test(
    context: CoreContext,
    *,
    order: str,
    run_id: str,
    sources: list[str],
    base_sha: str,
    tried: dict[str, Any],
) -> OrderTest:
    """Ask for the test of *order*, which changes *sources*, and prove it on
    today's code, *base_sha*. What was asked and answered is kept in *tried*.

    Raises NoOrderTestError: no usable test after the second try, a question for
    the governor, or a check or run that could not happen."""
    repo = Path(context.git_service.repo_path)
    path = order_test_path(sources, run_id)
    asked = _what_the_tester_gets(repo, order, sources)
    tries: list[dict[str, str]] = []
    record = tried["test"] = {"path": path, "tries": tries}

    problem = ""
    for _ in range(_TRIES):
        answer, written_by, stopped = await _ask(context, asked, [*sources, path])
        attempt = {"answer": answer, "why_the_ai_stopped": stopped}
        tries.append(attempt)
        record["written_by"] = written_by
        code, problem = await _take(context, order, answer)
        sentences: dict[str, str] = {}
        if not problem:
            sentences, problem = _read_tests(code)
        if not problem:
            code, style = await _shape(context, code, path, base_sha)
            failed, problem = await _prove(context, code, path, sentences)
            problem = "\n\n".join(filter(None, (style, problem)))
            if not problem:
                record["code"] = code
                return OrderTest(path, code, sentences, failed, written_by)
        attempt["problem"] = problem
        logger.warning("order test: not usable: %s", problem)
        asked = asked | {
            "second_try": _SECOND_TRY.format(problem=problem, answer=answer)
        }
    raise NoOrderTestError(
        "no_usable_test",
        f"no usable test of this order was written in {_TRIES} tries: {problem}",
    )


def _what_the_tester_gets(repo: Path, order: str, sources: list[str]) -> dict[str, str]:
    shown: list[str] = []
    types: list[str] = []
    for source in sources:
        if not (repo / source).is_file():
            shown.append(f"## {source}\n(does not exist yet)")
            continue
        text = (repo / source).read_text(encoding="utf-8")
        shown.append(source_block(source, text))
        if source.endswith(".py"):
            types.append(_types(repo, text, order))
    return {
        "order": order,
        "sources": "\n\n".join(shown),
        "types": "\n\n".join(filter(None, types)) or "(none)",
        "second_try": "",
    }


def _types(repo: Path, source: str, order: str) -> str:
    try:
        return describe_available_code(repo / "src", source, order)
    except Exception as exc:
        logger.warning("order test: the types could not be read", exc_info=True)
        return f"(could not be read: {exc})"


async def _ask(
    context: CoreContext, asked: dict[str, str], target_files: list[str]
) -> tuple[str, str, str]:
    """The answer, the model that gave it, and why it stopped."""
    answers: list[KeptAnswer] = []
    try:
        if context.cognitive_service is None:
            raise RuntimeError("no AI is configured")
        prompt = PromptModel.load(PROMPT)
        client = await context.cognitive_service.aget_client_for_role(
            prompt.manifest.role, high_reasoning=True
        )
        with keep_answers() as answers:
            answer = await prompt.invoke(
                asked, client=client, user_id=PROMPT, target_files=target_files
            )
    except OutputContractError as exc:  # an empty answer: no test, not no AI
        answer = exc.response
    except Exception as exc:
        logger.warning("order test: the AI call failed", exc_info=True)
        raise NoOrderTestError(
            "test_author_failed",
            f"the AI that writes the test gave no answer: {type(exc).__name__}: {exc}",
        ) from exc
    if not answers:
        return answer, "unknown model", "not reported"
    return answer, answers[-1].model or "unknown model", answers[-1].why_stopped()


async def _take(context: CoreContext, order: str, answer: str) -> tuple[str, str]:
    """The code in *answer*, or what is wrong with it."""
    question = None if "```python" in answer else _QUESTION.search(answer)
    if question:
        raise NoOrderTestError(
            "order_cannot_be_tested",
            "the order does not say enough to tell a right result from a wrong one. "
            f"Question: {answer[question.end() :].strip() or '(none was given)'}",
        )
    tracer = DecisionTracer(
        path_resolver=context.path_resolver, agent_name="OrderTester"
    )
    code = extract_code_constitutionally(answer, order, tracer)
    await tracer.save_trace()
    if isinstance(code, RefusalResult):
        return "", code.reason
    return f"{code}\n", ""


def _read_tests(code: str) -> tuple[dict[str, str], str]:
    """What each test in *code* checks, by name; or why it cannot be read."""
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError) as exc:
        return {}, f"it is not valid Python: {exc}"
    scopes: list[ast.Module | ast.ClassDef] = [tree]
    scopes += [node for node in tree.body if isinstance(node, ast.ClassDef)]
    tests = [
        node
        for scope in scopes
        for node in scope.body
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        and node.name.startswith("test")
    ]
    names = [test.name for test in tests]
    wrong = []
    if misnamed := [n for n in names if not n.startswith((_NEW, _STAYS))]:
        wrong.append(f"not named {_NEW}... or {_STAYS}...: {', '.join(misnamed)}")
    if twice := sorted({n for n in names if names.count(n) > 1}):
        wrong.append(f"more than one test has this name: {', '.join(twice)}")
    if silent := [t.name for t in tests if not (ast.get_docstring(t) or "").strip()]:
        wrong.append(f"no docstring that says what it checks: {', '.join(silent)}")
    if not any(n.startswith(_NEW) for n in names):
        wrong.append(f"there is no {_NEW}... test")
    sentences = {t.name: " ".join((ast.get_docstring(t) or "").split()) for t in tests}
    return sentences, "; ".join(wrong)


async def _shape(
    context: CoreContext, code: str, path: str, base_sha: str
) -> tuple[str, str]:
    """The test as the patch will hold it, and what ruff would refuse there."""
    try:
        code, report = await shape_and_lint(context.git_service, path, code, base_sha)
    except Exception as exc:
        logger.warning("order test: could not be checked", exc_info=True)
        raise NoOrderTestError(
            "test_not_checked",
            "the style of this order's test could not be checked, which is not the "
            f"test's fault: {exc}",
        ) from exc
    if not report:
        return code, ""
    return code, (
        "ruff refuses it, and has no safe fix for what is left (the line numbers are "
        f"those of the file after CORE formatted it):\n{capped(report)}"
    )


async def _prove(
    context: CoreContext, code: str, path: str, sentences: dict[str, str]
) -> tuple[frozenset[str], str]:
    """Run the test on today's code: the tests that failed, and why the whole is
    not usable, if so."""
    runner = PytestSandboxRunner(
        file_handler=context.file_service,
        repo_root=str(context.git_service.repo_path),
    )
    # As much time as the check of the finished patch gives the same file.
    result = await runner.run(
        code, PROMPT, timeout_seconds=DEFAULT_TIMEOUT_SEC, test_path=path
    )
    if result.could_not_run:
        raise NoOrderTestError(
            "test_not_run",
            f"the test of this order could not be run on today's code: {result.error}",
        )
    failed = frozenset(result.failed_tests or ())
    passed = frozenset(result.passed_tests or ()) - failed
    wrong = []
    if not failed and not passed:
        wrong.append("pytest ran no test in it")
    else:
        if not any(name.startswith(_NEW) for name in failed):
            wrong.append(f"no {_NEW}... test fails on today's code")
        if broken := sorted(n for n in failed if n.startswith(_STAYS)):
            wrong.append(f"fails on today's code: {', '.join(broken)}")
        if left_out := sorted(set(sentences) - failed - passed):
            wrong.append(f"was not run: {', '.join(left_out)}")
    if wrong and result.error:
        wrong.append(f"pytest said:\n{capped(result.error, keep_end=True)}")
    return failed, "\n".join(wrong)
