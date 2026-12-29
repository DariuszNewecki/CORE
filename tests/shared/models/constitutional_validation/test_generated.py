from __future__ import annotations

from shared.models.constitutional_validation import ViolationLike


# ID: db4f8011-9e1e-4e49-be0d-479c5438ebd7
def test_ViolationLike():
    # ID: b58e573e-172f-4e6c-8a0f-d6d2e6f7eae9
    class FakeViolation:
        severity = "error"
        rule_name = "test_rule"
        message = "something went wrong"
        path = "src/example.py"

    violation: ViolationLike = FakeViolation()

    assert violation.severity == "error"
    assert violation.rule_name == "test_rule"
    assert violation.message == "something went wrong"
    assert violation.path == "src/example.py"

    for attr in ("severity", "rule_name", "message", "path"):
        assert hasattr(violation, attr)
        assert isinstance(getattr(violation, attr), str)


from shared.models.constitutional_validation import ConstitutionalValidationResult


# ID: 3b983383-0f18-41f7-a7b3-a27c6ac84b3e
def test_ConstitutionalValidationResult():
    result = ConstitutionalValidationResult(is_valid=True)

    assert result.is_valid is True
    assert len(result.violations) == 0
    assert len(result) == 0
    assert result.source == "unknown"
    assert result.metadata == {}
    assert result.error_count() == 0
    assert result.warning_count() == 0
    assert result.has_errors() is False

    result.add_violation({"severity": "warning", "message": "warn"})
    assert result.is_valid is False
    assert len(result) == 1
    assert result.warning_count() == 1
    assert result.error_count() == 0
    assert result.has_errors() is False

    result.add_violation({"severity": "error", "message": "err"})
    assert len(result) == 2
    assert result.warning_count() == 1
    assert result.error_count() == 1
    assert result.has_errors() is True

    other = ConstitutionalValidationResult(
        is_valid=False,
        violations=[{"severity": "error", "message": "other"}],
        metadata={"k": "v"},
    )
    result.metadata["a"] = 1
    result.merge(other)
    assert len(result) == 3
    assert result.is_valid is False
    assert result.error_count() == 2
    assert result.metadata == {"a": 1, "k": "v"}

    valid_other = ConstitutionalValidationResult(is_valid=True, metadata={"z": 2})
    result.merge(valid_other)
    assert result.is_valid is False
    assert result.metadata["z"] == 2
    assert len(result) == 3


from unittest.mock import MagicMock


# ID: b0b3f3e1-70a5-4ae3-a2f0-cbf2b9d854bb
def test_ConstitutionalValidationResult_add_violation():
    result = ConstitutionalValidationResult(is_valid=True)
    violation = MagicMock()

    result.add_violation(violation)

    assert violation in result.violations
    assert result.is_valid is False


# ID: 7b096283-5853-4f66-8d1f-a74d0cd40a9f
def test_ConstitutionalValidationResult_merge():
    result = ConstitutionalValidationResult(
        is_valid=True,
        violations=[],
        metadata={"a": 1},
    )

    other = ConstitutionalValidationResult(
        is_valid=False,
        violations=["violation_1", "violation_2"],
        metadata={"b": 2},
    )

    result.merge(other)

    assert result.violations == ["violation_1", "violation_2"]
    assert result.is_valid is False
    assert result.metadata == {"a": 1, "b": 2}


# ID: 7cee83c7-ff03-49e2-8978-7785c0c8acfa
def test_ConstitutionalValidationResult_error_count():
    result = ConstitutionalValidationResult(
        is_valid=False,
        violations=[
            {"severity": "error", "message": "bad one"},
            {"severity": "warning", "message": "warn one"},
            {"severity": "error", "message": "bad two"},
        ],
    )
    assert result.error_count() == 2


from unittest.mock import patch


# ID: ab40473e-03b4-4b68-b49c-b7821f5baa0f
def test_ConstitutionalValidationResult_warning_count():
    result = ConstitutionalValidationResult.__new__(ConstitutionalValidationResult)
    v1 = MagicMock()
    v2 = MagicMock()
    v3 = MagicMock()
    result.violations = [v1, v2, v3]

    with patch(
        "shared.models.constitutional_validation._get_severity",
        side_effect=lambda v: (
            "warning" if v is v1 else ("error" if v is v2 else "warning")
        ),
    ):
        count = result.warning_count()

    assert count == 2


# ID: d91e21b5-3c0c-4b68-9186-4c3ab4e28454
def test_ConstitutionalValidationResult_has_errors():
    result = ConstitutionalValidationResult(is_valid=True, violations=[])

    with patch(
        "shared.models.constitutional_validation._get_severity",
        side_effect=lambda v: "error" if v == "err" else "warning",
    ):
        result.violations = ["warn"]
        assert result.has_errors() is False

        result.violations = ["warn", "err"]
        assert result.has_errors() is True


from shared.models.constitutional_validation import ConstitutionalFileValidationResult


# ID: 9a96b186-bd93-4616-8baf-3b3b6bce40e6
def test_ConstitutionalFileValidationResult():
    result = ConstitutionalFileValidationResult(
        is_valid=True,
        file_path="src/example.py",
        schema_path="schemas/example.json",
    )

    assert result.is_valid is True
    assert result.file_path == "src/example.py"
    assert result.schema_path == "schemas/example.json"


from shared.models.constitutional_validation import ConstitutionalBatchValidationResult


# ID: 34366621-7575-464d-af38-0c7f91de95a7
def test_ConstitutionalBatchValidationResult():
    result_a = MagicMock()
    result_a.is_valid = True
    result_a.violations = ["v1", "v2"]
    result_a.error_count.return_value = 0
    result_a.warning_count.return_value = 2
    result_a.has_errors.return_value = False

    result_b = MagicMock()
    result_b.is_valid = True
    result_b.violations = ["v3"]
    result_b.error_count.return_value = 0
    result_b.warning_count.return_value = 1
    result_b.has_errors.return_value = False

    batch = ConstitutionalBatchValidationResult(results=[result_a, result_b])

    assert batch.is_valid is True
    assert batch.total_files == 2
    assert batch.all_violations == ["v1", "v2", "v3"]
    assert batch.total_errors == 0
    assert batch.total_warnings == 3
    assert batch.has_errors() is False

    empty_batch = ConstitutionalBatchValidationResult()
    assert empty_batch.is_valid is True
    assert empty_batch.total_files == 0
    assert empty_batch.all_violations == []
    assert empty_batch.total_errors == 0
    assert empty_batch.total_warnings == 0
    assert empty_batch.has_errors() is False


# ID: d3e773ef-f0b5-49fb-bcdb-7d5a142124d3
def test_ConstitutionalBatchValidationResult_is_valid() -> None:
    result_one = MagicMock()
    result_one.is_valid = True
    result_two = MagicMock()
    result_two.is_valid = True

    batch = ConstitutionalBatchValidationResult.__new__(
        ConstitutionalBatchValidationResult
    )
    batch.results = [result_one, result_two]

    assert batch.is_valid is True


# ID: 4dc40899-d9f7-4f3d-95a7-feb28082ef33
def test_ConstitutionalBatchValidationResult_total_files():
    # Create a result object without invoking __init__ (avoids unknown required args)
    batch = ConstitutionalBatchValidationResult.__new__(
        ConstitutionalBatchValidationResult
    )
    batch.results = [MagicMock(), MagicMock(), MagicMock()]

    assert batch.total_files == 3

    batch.results = []
    assert batch.total_files == 0


# ID: c5b6f895-813c-413a-ac70-5cffe0b24bfa
def test_ConstitutionalBatchValidationResult_total_errors() -> None:
    from shared.models.constitutional_validation import (
        ConstitutionalBatchValidationResult,
    )

    r1 = MagicMock()
    r1.error_count.return_value = 2
    r2 = MagicMock()
    r2.error_count.return_value = 0
    r3 = MagicMock()
    r3.error_count.return_value = 3

    batch = ConstitutionalBatchValidationResult(results=[r1, r2, r3])

    assert batch.total_errors == 5
    r1.error_count.assert_called_once()
    r2.error_count.assert_called_once()
    r3.error_count.assert_called_once()


# ID: 4140cc2e-ff91-418f-8a72-e76f2d3bd7df
def test_ConstitutionalBatchValidationResult_total_warnings():
    result_one = MagicMock()
    result_one.warning_count.return_value = 2

    result_two = MagicMock()
    result_two.warning_count.return_value = 3

    batch = ConstitutionalBatchValidationResult.__new__(
        ConstitutionalBatchValidationResult
    )
    batch.results = [result_one, result_two]

    assert batch.total_warnings == 5
    result_one.warning_count.assert_called_once()
    result_two.warning_count.assert_called_once()


# ID: aa552780-fae4-47c6-b12f-41b820f4cd32
def test_ConstitutionalBatchValidationResult_has_errors():
    batch = ConstitutionalBatchValidationResult.__new__(
        ConstitutionalBatchValidationResult
    )

    clean_result = MagicMock()
    clean_result.has_errors.return_value = False
    error_result = MagicMock()
    error_result.has_errors.return_value = True

    batch.results = [clean_result, error_result]
    assert batch.has_errors() is True

    batch.results = [clean_result]
    assert batch.has_errors() is False

    batch.results = []
    assert batch.has_errors() is False


# ID: 22b4bc3a-905f-45a1-99a6-6f61ed64520d
def test_ConstitutionalBatchValidationResult_all_violations():
    result_a = MagicMock()
    result_a.violations = ["violation_1", "violation_2"]
    result_b = MagicMock()
    result_b.violations = ["violation_3"]

    batch = ConstitutionalBatchValidationResult(results=[result_a, result_b])

    violations = batch.all_violations

    assert violations == ["violation_1", "violation_2", "violation_3"]
