# tests/body/validators/test_code_loss.py
from __future__ import annotations

import pytest

from body.validators.code_loss import (
    LossLimits,
    find_lost_code,
    find_refactoring_losses,
    loss_limits,
)
from shared.infrastructure.intent.operational_config import RepairLossConfig


_LIMITS = LossLimits(share=0.10, statements=3)


def _lines(count: int) -> str:
    return "".join(f"x{n} = {n}\n" for n in range(count))


def test_nothing_lost() -> None:
    before = '"""Doc."""\nimport os\n\ndef a():\n    return 1\n'
    after = "def a():\n    return 2\n\ndef _helper():\n    return 3\n"
    assert find_lost_code(before, after, _LIMITS) == []


def test_lost_method_is_not_hidden_by_the_same_name_elsewhere() -> None:
    before = (
        "class A:\n    def run(self):\n        return 1\n\ndef run():\n    return 2\n"
    )
    after = "class A:\n    x = 1\n\ndef run():\n    return 2\n"
    assert find_lost_code(before, after, _LIMITS) == ["function removed: A.run"]


def test_lost_registration_decorator() -> None:
    before = "@register_action('a')\ndef a():\n    return 1\n"
    assert find_lost_code(before, "def a():\n    return 1\n", _LIMITS) == [
        "registration decorator removed: @register_action on a"
    ]


@pytest.mark.parametrize(
    "body",
    [
        "pass",
        "...",
        '"""Doc."""',
        "raise NotImplementedError",
        "raise NotImplementedError('later')",
        "return",
        "return None",
    ],
)
def test_emptied_function_private_ones_too(body: str) -> None:
    before = "class A:\n    def _go(self):\n        return self.x + 1\n"
    after = f"class A:\n    def _go(self):\n        {body}\n"
    assert find_lost_code(before, after, _LIMITS) == ["function emptied: A._go"]


def test_a_function_that_was_empty_may_stay_empty() -> None:
    code = "class P:\n    def go(self): ...\n"
    assert find_lost_code(code, code + "x = 1\n", _LIMITS) == []


def test_emptied_setter_is_found_beside_its_property() -> None:
    before = (
        "class A:\n    @property\n    def v(self):\n        return self._v\n"
        "    @v.setter\n    def v(self, new):\n        self._v = new\n"
    )
    after = before.replace("self._v = new", "pass")
    assert find_lost_code(before, after, _LIMITS) == ["function emptied: A.v"]


@pytest.mark.parametrize(
    ("before", "after", "refused"),
    [
        (100, 90, False),  # exactly the share
        (100, 89, True),
        (12, 9, False),  # 25%, but only three statements
        (12, 8, True),
    ],
)
def test_statement_limits_need_both(before: int, after: int, refused: bool) -> None:
    losses = find_lost_code(_lines(before), _lines(after), _LIMITS)
    assert bool(losses) is refused


def test_imports_and_filler_do_not_hide_a_loss() -> None:
    after = _lines(10) + "import os\n" * 5 + "pass\n" * 5 + "'text'\n" * 5
    assert find_lost_code(_lines(20), after, _LIMITS) == [
        "10 of 20 statements removed (50%); at most 10% or 3 statements may go"
    ]


@pytest.mark.parametrize(
    "config",
    [
        RepairLossConfig(),
        RepairLossConfig(max_share_removed=0.1),
        RepairLossConfig(max_statements_removed=3),
        RepairLossConfig(max_share_removed=10, max_statements_removed=3),
        RepairLossConfig(max_share_removed=0.1, max_statements_removed=-1),
    ],
)
def test_no_limits_without_two_usable_values(config: RepairLossConfig) -> None:
    assert loss_limits(config) is None


def test_limits_come_from_the_law() -> None:
    from shared.infrastructure.intent.operational_config import load_operational_config

    assert loss_limits(load_operational_config().repair_loss) == _LIMITS


def test_a_deleted_init_and_class_attribute_are_not_hidden_by_new_code() -> None:
    """#1691: attempt 3 on commit_reachability_auditor.py. More statements than
    before, so the count alone says that nothing is gone."""
    before = (
        "class Auditor(Worker):\n"
        '    declaration_name = "commit_reachability_auditor"\n\n'
        "    def __init__(self, core_context):\n"
        "        super().__init__()\n"
        "        self._core_context = core_context\n\n"
        "    async def run(self):\n"
        "        await self.post_heartbeat()\n"
    )
    after = (
        "class Auditor(Worker):\n"
        "    async def _head_commit(self, git_service):\n"
        "        try:\n"
        "            head = git_service.head()\n"
        "        except TypeError:\n"
        '            return ""\n'
        "        if isinstance(head, str):\n"
        "            return head\n"
        '        return ""\n\n'
        "    async def run(self):\n"
        "        await self.post_heartbeat()\n"
        "        await self._head_commit(self.git)\n"
    )
    assert find_lost_code(before, after, _LIMITS) == [
        "function removed: Auditor.__init__",
        "class attribute removed: Auditor.declaration_name",
    ]


@pytest.mark.parametrize(
    ("before", "after", "lost"),
    [
        ("def _a():\n    return 1\n", "x = 1\n", ["function removed: _a"]),
        (
            "class _A:\n    x: int\n",
            "y = 1\n",
            ["class removed: _A", "class attribute removed: _A.x"],
        ),
        (
            "class A:\n    x = y = 1\n",
            "class A:\n    x = 1\n",
            ["class attribute removed: A.y"],
        ),
        # The attribute became a property: still there.
        (
            "class A:\n    x = 1\n",
            "class A:\n    @property\n    def x(self):\n        return 1\n",
            [],
        ),
        # A module-level name is no class attribute.
        ("x = 1\n", "y = 1\n", []),
    ],
)
def test_what_counts_as_removed(before: str, after: str, lost: list[str]) -> None:
    assert find_lost_code(before, after, _LIMITS) == lost


def test_without_limits_only_the_statement_count_is_left_out() -> None:
    before = _lines(20) + "def a():\n    return 1\n"
    assert find_lost_code(before, "def a():\n    return 1\n", _LIMITS)
    assert find_lost_code(before, "def a():\n    return 1\n", None) == []
    assert find_lost_code(before, _lines(20), None) == ["function removed: a"]


def test_refactored_files_are_judged_together() -> None:
    before = "@register_action('a')\ndef a():\n    return 1\n\ndef b():\n    return 2\n"
    a, b = before.split("\n\n")
    assert find_refactoring_losses(before, {"x.py": b, "y.py": a}) == []
    assert find_refactoring_losses(before, {"x.py": a}) == ["function removed: b"]
    (broken,) = find_refactoring_losses(before, {"x.py": before, "y.py": "def ("})
    assert broken.startswith("y.py is not valid Python")
