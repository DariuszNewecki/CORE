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


from body.crate_processing.canary_executor import CanaryExecutor
from shared.models import AuditFinding, AuditSeverity


# ID: a5ff0672-6475-4a01-ad7a-559fd07b636a
def test_CanaryExecutor():
    # 1. derive_metrics_from_audit: counts BLOCK, HIGH, and total findings
    findings = [
        AuditFinding(check_id="c1", severity=AuditSeverity.BLOCK, message="m1"),
        AuditFinding(check_id="c2", severity=AuditSeverity.HIGH, message="m2"),
        AuditFinding(check_id="c3", severity=AuditSeverity.HIGH, message="m3"),
        AuditFinding(check_id="c4", severity=AuditSeverity.LOW, message="m4"),
    ]
    executor = CanaryExecutor({"enabled": True})
    metrics = executor.derive_metrics_from_audit(findings)
    assert metrics == {
        "audit.errors": 1.0,
        "audit.warnings": 2.0,
        "audit.findings": 4.0,
    }

    # 2. Disabled canary returns early with empty violations and no checks
    disabled = CanaryExecutor(
        {
            "enabled": False,
            "metrics": [{"name": "audit.errors", "threshold": 0, "direction": "less"}],
            "abort_conditions": ["audit:level=error"],
        }
    )
    result = disabled.enforce({"audit.errors": 5})
    assert result.passed is True
    assert result.violations == []
    assert result.metrics == {"audit.errors": 5}

    # 3. Normal passing case: metric under threshold, no abort triggered
    passing = CanaryExecutor(
        {
            "enabled": True,
            "metrics": [
                {"name": "audit.errors", "threshold": 1, "direction": "less"},
                {"name": "tests.passed", "threshold": 10, "direction": "greater"},
            ],
            "abort_conditions": ["audit:level=error", "tests:failed>0"],
        }
    )
    ok = passing.enforce(
        {"audit.errors": 0, "tests.passed": 10, "tests.failed": 0, "unrelated": 99}
    )
    assert ok.passed is True
    assert ok.violations == []
    assert ok.metrics == {
        "audit.errors": 0,
        "tests.passed": 10,
        "tests.failed": 0,
        "unrelated": 99,
    }

    # 4. "less" direction violation: value strictly above threshold.
    # audit.errors=3 also trips the audit:level=error abort condition.
    less_violation = passing.enforce({"audit.errors": 3, "tests.passed": 10})
    assert less_violation.passed is False
    assert less_violation.violations == [
        "Metric 'audit.errors' failed: 3 > 1.0",
        "Abort condition triggered: audit:level=error",
    ]

    # 4b. "less" violation with abort condition set to a non-matching condition,
    # so only the metric violation is reported.
    no_abort = CanaryExecutor(
        {
            "enabled": True,
            "metrics": [{"name": "audit.errors", "threshold": 1, "direction": "less"}],
            "abort_conditions": ["tests:failed>0"],
        }
    )
    less_only = no_abort.enforce({"audit.errors": 3})
    assert less_only.passed is False
    assert less_only.violations == ["Metric 'audit.errors' failed: 3 > 1.0"]

    # 5. "greater" direction violation: value strictly below threshold
    greater_violation = passing.enforce({"audit.errors": 0, "tests.passed": 5})
    assert greater_violation.passed is False
    assert greater_violation.violations == ["Metric 'tests.passed' failed: 5 < 10.0"]

    # 6. Missing metric is skipped, not treated as violation
    missing_metric = passing.enforce({"audit.errors": 0})
    assert missing_metric.passed is True
    assert missing_metric.violations == []

    # 7. Abort conditions trigger violations when present values exceed zero
    aborted = passing.enforce(
        {"audit.errors": 1, "tests.passed": 10, "tests.failed": 2}
    )
    assert aborted.passed is False
    assert aborted.violations == [
        "Abort condition triggered: audit:level=error",
        "Abort condition triggered: tests:failed>0",
    ]

    # 8. Empty config defaults to enabled=True and no rules -> always passes
    empty = CanaryExecutor({})
    assert empty.enabled is True
    empty_result = empty.enforce({"anything": 123})
    assert empty_result.passed is True
    assert empty_result.violations == []


# ID: a9603a32-f815-41ba-a459-167bff27edc6
def test_CanaryExecutor_derive_metrics_from_audit():
    executor = CanaryExecutor({"enabled": True})

    # Empty list -> all zeros
    empty = executor.derive_metrics_from_audit([])
    assert empty == {
        "audit.errors": 0.0,
        "audit.warnings": 0.0,
        "audit.findings": 0.0,
    }
    for value in empty.values():
        assert isinstance(value, float)

    # Mixed severities: only BLOCK counts as errors, only HIGH counts as warnings
    findings = [
        AuditFinding(check_id="c1", severity=AuditSeverity.BLOCK, message="m1"),
        AuditFinding(check_id="c2", severity=AuditSeverity.BLOCK, message="m2"),
        AuditFinding(check_id="c3", severity=AuditSeverity.HIGH, message="m3"),
        AuditFinding(check_id="c4", severity=AuditSeverity.LOW, message="m4"),
        AuditFinding(check_id="c5", severity=AuditSeverity.HIGH, message="m5"),
        AuditFinding(check_id="c6", severity=AuditSeverity.MEDIUM, message="m6"),
    ]
    result = executor.derive_metrics_from_audit(findings)
    assert result == {
        "audit.errors": 2.0,
        "audit.warnings": 2.0,
        "audit.findings": 6.0,
    }
    for value in result.values():
        assert isinstance(value, float)


# ID: f959771a-b380-4577-b8ff-ff45ba848dc0
def test_CanaryExecutor_enforce():
    # Disabled -> early return, no violations, metrics echoed back
    disabled = CanaryExecutor(
        {
            "enabled": False,
            "metrics": [{"name": "audit.errors", "threshold": 0, "direction": "less"}],
        }
    )
    result = disabled.enforce({"audit.errors": 5})
    assert result.passed is True
    assert result.violations == []
    assert result.metrics == {"audit.errors": 5}

    # Normal pass: all metrics within thresholds, missing metric skipped
    passing = CanaryExecutor(
        {
            "enabled": True,
            "metrics": [
                {"name": "audit.errors", "threshold": 0, "direction": "less"},
                {"name": "tests.failed", "threshold": 0.5, "direction": "less"},
                {"name": "coverage", "threshold": 80, "direction": "greater"},
                {"name": "missing.metric", "threshold": 1, "direction": "less"},
            ],
            "abort_conditions": ["audit:level=error", "tests:failed>0"],
        }
    )
    ok_metrics = {"audit.errors": 0, "tests.failed": 0.0, "coverage": 90.0}
    result = passing.enforce(ok_metrics)
    assert result.passed is True
    assert result.violations == []
    assert result.metrics == ok_metrics

    # `less` violation: actual > threshold
    less_fail = CanaryExecutor(
        {
            "enabled": True,
            "metrics": [{"name": "audit.errors", "threshold": 0, "direction": "less"}],
        }
    )
    result = less_fail.enforce({"audit.errors": 3.0})
    assert result.passed is False
    assert result.violations == ["Metric 'audit.errors' failed: 3.0 > 0.0"]

    # `greater` violation: actual < threshold
    greater_fail = CanaryExecutor(
        {
            "enabled": True,
            "metrics": [{"name": "coverage", "threshold": 80, "direction": "greater"}],
        }
    )
    result = greater_fail.enforce({"coverage": 50.0})
    assert result.passed is False
    assert result.violations == ["Metric 'coverage' failed: 50.0 < 80.0"]

    # Default direction is "less" when omitted
    default_dir = CanaryExecutor(
        {
            "enabled": True,
            "metrics": [{"name": "audit.errors", "threshold": 1}],
        }
    )
    result = default_dir.enforce({"audit.errors": 2.0})
    assert result.passed is False
    assert result.violations == ["Metric 'audit.errors' failed: 2.0 > 1.0"]
    result = default_dir.enforce({"audit.errors": 1.0})
    assert result.passed is True
    assert result.violations == []

    # Abort conditions trigger independently of metric rules
    abort = CanaryExecutor(
        {
            "enabled": True,
            "metrics": [],
            "abort_conditions": ["audit:level=error", "tests:failed>0"],
        }
    )
    result = abort.enforce({"audit.errors": 1, "tests.failed": 2})
    assert result.passed is False
    assert "Abort condition triggered: audit:level=error" in result.violations
    assert "Abort condition triggered: tests:failed>0" in result.violations

    result = abort.enforce({})
    assert result.passed is True
    assert result.violations == []

    result = abort.enforce({"audit.errors": 1, "tests.failed": 0})
    assert result.passed is False
    assert result.violations == ["Abort condition triggered: audit:level=error"]
