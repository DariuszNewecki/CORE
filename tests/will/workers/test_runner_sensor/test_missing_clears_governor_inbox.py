"""A "missing test" finding handed to the governor closes itself once its
source is covered or gone (ADR-127); one still uncovered stays."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from will.workers.test_runner_sensor import TestRunnerSensor


async def test_covered_source_clears_its_delegated_missing_finding() -> None:
    worker = TestRunnerSensor()
    worker.post_report = AsyncMock()
    svc = AsyncMock()
    svc.adjudicate_awaiting_reaudit_findings.return_value = {
        "released_subjects": [],
        "resolved_subjects": [],
    }
    svc.adjudicate_indeterminate_findings.return_value = {
        "resolved_subjects": ["python::test.runner.missing::src/now_covered.py"]
    }
    svc.fetch_awaiting_reaudit_subjects_by_prefix.return_value = []

    with (
        patch("body.services.service_registry.service_registry") as registry,
        patch(
            "will.workers.test_runner_sensor.uncovered_source_files",
            return_value=["src/still_uncovered.py"],
        ),
    ):
        registry.get_blackboard_service = AsyncMock(return_value=svc)
        await worker._adjudicate_test_quarantine({})

    svc.adjudicate_indeterminate_findings.assert_awaited_once_with(
        subject_prefix="python::test.runner.missing",
        current_violation_subjects={
            "python::test.runner.missing::src/still_uncovered.py"
        },
        resolved_by="test_runner_sensor",
    )
    report = worker.post_report.await_args.kwargs
    assert report["subject"] == "audit.indeterminate.cleared::test.runner.missing"
