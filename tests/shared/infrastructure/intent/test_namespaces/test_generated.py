from __future__ import annotations

from unittest.mock import patch

from shared.infrastructure.intent.test_namespaces import test_remediation_like_patterns


# ID: 702e83fe-c575-45bc-8a9a-4203df0f5d09
def test_test_remediation_like_patterns() -> None:
    with (
        patch(
            "shared.infrastructure.intent.test_namespaces._test_remediation_namespaces",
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
