from __future__ import annotations

from body.crate_processing.canary_executor import CanaryResult


# ID: 1c4f93ba-3694-4ac1-952b-feea87cfb709
def test_CanaryResult():
    passed = CanaryResult(passed=True)
    assert passed.passed is True
    assert passed.violations == []
    assert passed.metrics == {}

    failed = CanaryResult(passed=False)
    assert failed.passed is False
    assert failed.violations == []
    assert failed.metrics == {}

    # default factory lists/dicts must not be shared between instances
    first = CanaryResult(passed=True)
    second = CanaryResult(passed=True)
    first.violations.append("v")
    first.metrics["m"] = 1.5
    assert second.violations == []
    assert second.metrics == {}

    populated = CanaryResult(
        passed=False,
        violations=["bad"],
        metrics={"accuracy": 0.5},
    )
    assert populated.passed is False
    assert populated.violations == ["bad"]
    assert populated.metrics == {"accuracy": 0.5}
