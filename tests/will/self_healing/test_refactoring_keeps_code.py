"""`code clarity` and `code complexity` refuse an answer that loses code (#1696).

A fake AI client answers; the prompt files, the evaluators and the loops are the
real ones.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from body.atomic.registry import action_registry
from shared.component_primitive import ComponentResult
from will.self_healing.clarity_service import remediate_clarity_v2
from will.self_healing.complexity_service import ComplexityRemediationService


NAMES = ("red", "green", "blue", "black", "white")
CHAIN = "".join(
    f'    if name == "{n}":\n        code = {i}\n        return code\n'
    for i, n in enumerate(NAMES)
)
COLOUR = f"def colour(name):\n{CHAIN}    return -1\n"
TOTAL = '''def total(rows):
    """Add up what counts."""
    result = 0
    for row in rows:
        if row.active:
            if row.amount > 0:
                result += row.amount
            elif row.refund:
                result -= row.refund
    return result
'''
KEPT = 'def label(row):\n    """The text that is shown."""\n    return f"{row.name}: {row.amount}"\n'
ORIGINAL = f"{COLOUR}\n\n{TOTAL}\n\n{KEPT}"

HELPER = '''def _counted(row):
    if row.amount > 0:
        return row.amount
    return -row.refund if row.refund else 0


def total(rows):
    """Add up what counts."""
    return sum(_counted(row) for row in rows if row.active)
'''
TABLE = f"_COLOURS = {{{', '.join(f'{n!r}: {i}' for i, n in enumerate(NAMES))}}}\n\n\ndef colour(name):\n    return _COLOURS.get(name, -1)\n"

# Only the most complex function gets simpler; the sum of all goes up.
WORST = """def total(rows):
    result = 0
    for row in rows:
        if row.active and row.amount > 0:
            if row.kind == "a" or row.kind == "b":
                result += row.amount
    return result
"""
WORST_SPLIT = """def _counts(row):
    return row.kind == "a" or row.kind == "b"


def total(rows):
    result = 0
    for row in rows:
        if row.active and row.amount > 0:
            if _counts(row):
                result += row.amount
    return result
"""

EXTRACTED = f"{COLOUR}\n\n{HELPER}\n\n{KEPT}"
LOOKUP = f"{TABLE}\n\n{TOTAL}\n\n{KEPT}"
DELETED = f"{TABLE}\n\n{TOTAL}"  # simpler, but label() is gone
MOVED = (
    f"[[write:pkg/mod.py]]\nfrom pkg.colours import colour\n\n\n{TOTAL}\n\n{KEPT}\n"
    f"[[/write]]\n[[write:pkg/colours.py]]\n{COLOUR}\n[[/write]]"
)


class FakeAI:
    def __init__(self, answers: list[str]) -> None:
        self.answers = answers
        self.prompts: list[str] = []

    async def make_request_with_system_async(self, *, prompt: str, **_: object) -> str:
        self.prompts.append(prompt)
        return self.answers[len(self.prompts) - 1]


class Command:
    """Runs one of the two commands with --write; keeps what it writes."""

    def __init__(self, name: str, repo: Path) -> None:
        self.name, self.repo = name, repo
        self.written: list[tuple[str, str]] = []
        self.actions: list[str] = []

    async def _execute(self, action_id: str, **params: object) -> SimpleNamespace:
        self.actions.append(action_id)
        self.written.append((str(params["file_path"]), str(params["code"])))
        return SimpleNamespace(ok=True, data={})

    async def run(self, *answers: str, original: str = ORIGINAL) -> FakeAI:
        target = self.repo / "pkg/mod.py"
        target.parent.mkdir(exist_ok=True)
        target.write_text(original, encoding="utf-8")
        ai = FakeAI(list(answers))
        context = MagicMock()
        context.git_service.repo_path = self.repo
        context.cognitive_service.aget_client_for_role = AsyncMock(return_value=ai)
        context.action_executor.execute = self._execute
        if self.name == "complexity":
            await ComplexityRemediationService(context).remediate(target, write=True)
        else:
            with patch("body.atomic.executor.ActionExecutor") as executor:
                executor.return_value.execute = self._execute
                await remediate_clarity_v2(context, Path("pkg/mod.py"), write=True)
        return ai


@pytest.fixture(autouse=True)
def _no_traces():
    with (
        patch("will.self_healing.complexity_service.DecisionTracer"),
        patch("will.agents.execution_agent.DecisionTracer"),
        patch("will.deciders.governance_decider.DecisionTracer"),
    ):
        yield


@pytest.fixture(params=["clarity", "complexity"])
def command(request: pytest.FixtureRequest, tmp_path: Path) -> Command:
    return Command(request.param, tmp_path)


@pytest.fixture
def complexity(tmp_path: Path) -> Command:
    return Command("complexity", tmp_path)


async def test_a_deleted_function_is_refused_and_named(command: Command) -> None:
    ai = await command.run(DELETED, LOOKUP)
    assert len(ai.prompts) == 2
    assert ORIGINAL in ai.prompts[0]
    assert "refused" not in ai.prompts[0]
    assert ORIGINAL in ai.prompts[1]  # again from the original, not the last answer
    assert "function removed: label" in ai.prompts[1]
    assert command.written == [("pkg/mod.py", LOOKUP.strip())]


@pytest.mark.parametrize(
    ("original", "answer"),
    [(ORIGINAL, EXTRACTED), (WORST, WORST_SPLIT), (ORIGINAL, LOOKUP)],
    ids=["helper", "helper that raises the total", "lookup table"],
)
async def test_good_work_passes_at_once(
    command: Command, original: str, answer: str
) -> None:
    ai = await command.run(answer, original=original)
    assert len(ai.prompts) == 1
    assert command.written == [("pkg/mod.py", answer.strip())]


async def test_every_refusal_is_shown_and_nothing_is_written(command: Command) -> None:
    ai = await command.run(DELETED, "def broken(:\n    return 1", ORIGINAL)
    assert "function removed: label" in ai.prompts[2]
    assert "mod.py is not valid Python" in ai.prompts[2]
    assert command.written == []


async def test_less_than_half_of_the_text_is_refused(command: Command) -> None:
    long_doc = f'"""{"What this module is for. " * 80}"""\n\n{ORIGINAL}'
    ai = await command.run(LOOKUP, LOOKUP, LOOKUP, original=long_doc)
    assert "of original size" in ai.prompts[1]
    assert command.written == []


async def test_a_function_moved_to_a_second_file_passes(complexity: Command) -> None:
    ai = await complexity.run(MOVED)
    assert len(ai.prompts) == 1
    # The original comes last, so a failed step never loses the moved code.
    assert [path for path, _ in complexity.written] == ["pkg/colours.py", "pkg/mod.py"]
    assert all(action_registry.get(action) for action in complexity.actions)


async def test_one_broken_file_among_several_is_refused(complexity: Command) -> None:
    ai = await complexity.run(MOVED.replace("def colour(name):", "def colour(:"), MOVED)
    assert "pkg/colours.py is not valid Python" in ai.prompts[1]


async def test_code_never_moves_over_an_existing_file(
    complexity: Command, tmp_path: Path
) -> None:
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg/colours.py").write_text("x = 1\n", encoding="utf-8")
    ai = await complexity.run(MOVED, LOOKUP)
    assert "pkg/colours.py already exists" in ai.prompts[1]
    assert [path for path, _ in complexity.written] == ["pkg/mod.py"]


async def test_an_answer_without_the_original_file_is_refused(
    complexity: Command,
) -> None:
    elsewhere = f"[[write:pkg/new.py]]\n{LOOKUP}\n[[/write]]"
    ai = await complexity.run(elsewhere, LOOKUP)
    assert "the answer does not contain pkg/mod.py" in ai.prompts[1]


async def test_an_empty_answer_is_refused_not_a_crash(complexity: Command) -> None:
    ai = await complexity.run("  ", LOOKUP)
    assert "empty response" in ai.prompts[1]
    assert complexity.written == [("pkg/mod.py", LOOKUP.strip())]


async def test_the_decider_sees_the_size_check_of_clarity(tmp_path: Path) -> None:
    decide = AsyncMock(return_value=SimpleNamespace(data={"can_proceed": True}))
    with patch("will.self_healing.clarity_service.GovernanceDecider") as decider:
        decider.return_value.execute = decide
        await Command("clarity", tmp_path).run(LOOKUP)
    seen: list[ComponentResult] = decide.await_args.kwargs["evaluation_results"]
    assert "logic_conservation_validator" in [result.component_id for result in seen]
