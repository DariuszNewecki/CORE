from __future__ import annotations

from unittest.mock import patch

from shared.infrastructure.intent.test_namespaces import (
    handed_on_like_patterns,
    test_remediation_like_patterns,
)


# ID: 702e83fe-c575-45bc-8a9a-4203df0f5d09
def test_test_remediation_like_patterns() -> None:
    with (
        patch(
            "shared.infrastructure.intent.test_namespaces._declared_namespaces",
            return_value={"test.coverage", "test.runner"},
        ),
        patch(
            "shared.infrastructure.intent.test_namespaces._CANONICAL_ARTIFACT_TYPE",
            "python",
        ),
        patch(
            "shared.infrastructure.intent.test_namespaces._CANONICAL_PREFIX",
            "python::",
        ),
    ):
        result = test_remediation_like_patterns()

    assert result == [
        "python::test.coverage.%",
        "python::test.runner.%",
        "python::test.coverage::%",
        "python::test.runner::%",
    ]


def test_work_handed_on_comes_from_the_coverage_sensors_declaration() -> None:
    handed_on = handed_on_like_patterns()
    assert handed_on == ["python::test.coverage.%", "python::test.coverage::%"]
    assert not set(handed_on) & set(test_remediation_like_patterns())
