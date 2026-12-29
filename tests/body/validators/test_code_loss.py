# tests/body/validators/test_code_loss.py
from __future__ import annotations

import pytest

from body.validators.code_loss import LossLimits, find_lost_code, loss_limits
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
    assert find_lost_code(before, after, _LIMITS) == ["public symbol removed: A.run"]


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
