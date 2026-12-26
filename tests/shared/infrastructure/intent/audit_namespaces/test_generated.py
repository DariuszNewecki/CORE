from __future__ import annotations

from unittest.mock import patch

from shared.infrastructure.intent.audit_namespaces import is_audit_violation_subject


# ID: 988d1c8c-a8f1-4189-b137-4678774a9857
def test_is_audit_violation_subject():
    with patch(
        "shared.infrastructure.intent.audit_namespaces._audit_violation_namespaces",
        return_value={"purity", "architecture"},
    ):
        assert (
            is_audit_violation_subject("python::purity.docstrings.required::src/foo.py")
            is True
        )
        assert (
            is_audit_violation_subject(
                "python::architecture.channels.logger_not_presentation::src/bar.py"
            )
            is True
        )
        assert is_audit_violation_subject("python::test.coverage::src/foo.py") is False
        assert (
            is_audit_violation_subject("java::purity.docstrings.required::X.java")
            is False
        )


from shared.infrastructure.intent import audit_namespaces
from shared.infrastructure.intent.audit_namespaces import audit_violation_like_patterns


# ID: ae448138-3f26-42ce-b6b0-332bd2d29b2f
def test_audit_violation_like_patterns():
    namespaces = {"purity", "architecture"}

    with patch.object(
        audit_namespaces,
        "_audit_violation_namespaces",
        return_value=namespaces,
    ):
        patterns = audit_violation_like_patterns()

    assert patterns == [
        "python::architecture.%",
        "python::purity.%",
        "python::architecture::%",
        "python::purity::%",
    ]
