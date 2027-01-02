# tests/will/phases/test_sandbox_validation_real_plan.py

"""Tests for issue 1680: sandbox validation must really run the tests of a DetailedPlan."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from shared.models.workflow_models import DetailedPlan, DetailedPlanStep


def _step(file_path, code="def test_x():\n    assert True\n", with_code=True):
    params = {"file_path": file_path}
    if with_code:
        params["code"] = code
    return DetailedPlanStep(
        action="file.create",
        description=f"create {file_path}",
        params=params,
    )


def _plan(*steps):
    return DetailedPlan(goal="cover things", steps=list(steps))


def _sandbox_result(passed=True, error=""):
    return SimpleNamespace(
        passed=passed,
        error=error,
        passed_tests=1 if passed else 0,
        failed_tests=0 if passed else 1,
        output="",
    )


def _make_phase(run_side_effect):
    from will.phases.sandbox_validation_phase import SandboxValidationPhase

    core = MagicMock()
    core.git_service.repo_path = "/tmp/fake_repo_1680"
    phase = SandboxValidationPhase(core)
    phase.sandbox = MagicMock()
    phase.sandbox.run = AsyncMock(side_effect=run_side_effect)
    return phase


def _ctx(workflow_type="coverage_remediation", **results):
    from will.orchestration.workflow_orchestrator import WorkflowContext

    ctx = WorkflowContext("goal", workflow_type, False)
    ctx.results.update(results)
    return ctx


def _ctx_with_plan(plan, workflow_type="coverage_remediation"):
    return _ctx(workflow_type, code_generation={"detailed_plan": plan})


# ID: 149720e3-654b-4ca4-b0c7-7e6b9cf2070b
async def test_new_each_test_file_runs_with_its_own_path():
    """Every test file in the plan is run in the sandbox with its own path as test_path."""
    calls = []

    # ID: eea451a1-256c-4556-9706-8d9d93014c51
    async def fake_run(*args, **kwargs):
        calls.append(kwargs)
        return _sandbox_result(True)

    phase = _make_phase(fake_run)
    plan = _plan(
        _step("tests/will/test_alpha.py", "def test_a():\n    assert 1\n"),
        _step("tests/will/test_beta.py", "def test_b():\n    assert 2\n"),
    )
    result = await phase.execute(_ctx_with_plan(plan))
    assert result.ok is True
    assert sorted(c.get("test_path") for c in calls) == [
        "tests/will/test_alpha.py",
        "tests/will/test_beta.py",
    ]
    by_path = {c["test_path"]: c.get("code") for c in calls}
    assert "test_a" in by_path["tests/will/test_alpha.py"]
    assert "test_b" in by_path["tests/will/test_beta.py"]


# ID: ecdd1cac-2e9a-49dd-b8ae-264a89d5019a
async def test_new_non_test_files_are_not_run_and_do_not_change_result():
    """Source files, conftest.py and empty __init__.py in the plan are not run and do not affect the result."""
    calls = []

    # ID: 5bc55606-a48b-49de-be4e-fd8d200a3b31
    async def fake_run(*args, **kwargs):
        calls.append(kwargs)
        return _sandbox_result(True)

    phase = _make_phase(fake_run)
    plan = _plan(
        _step("src/will/thing.py", "x = 1\n"),
        _step("tests/will/conftest.py", "import pytest\n"),
        _step("tests/will/__init__.py", "", with_code=True),
        _step("tests/will/test_real.py"),
    )
    result = await phase.execute(_ctx_with_plan(plan))
    assert result.ok is True
    assert [c.get("test_path") for c in calls] == ["tests/will/test_real.py"]


# ID: aa3f870b-5fe7-4a75-a6bd-687490902fc3
async def test_new_only_non_test_files_means_not_ok():
    """A plan with files but no test file is not ok and says why."""
    calls = []

    # ID: f68f64e3-64ac-4d3e-8161-ff209f9fa0d6
    async def fake_run(*args, **kwargs):
        calls.append(kwargs)
        return _sandbox_result(True)

    phase = _make_phase(fake_run)
    plan = _plan(
        _step("src/will/thing.py", "x = 1\n"),
        _step("tests/will/conftest.py", "import pytest\n"),
        _step("tests/will/__init__.py", ""),
    )
    result = await phase.execute(_ctx_with_plan(plan))
    assert result.ok is False
    assert result.error
    assert calls == []


# ID: c3f79779-f2d9-4b84-b7c8-846f975b40c5
async def test_new_empty_plan_means_not_ok():
    """A plan with no steps at all is not ok and says why."""
    phase = _make_phase(lambda *a, **k: _sandbox_result(True))
    result = await phase.execute(_ctx_with_plan(_plan()))
    assert result.ok is False
    assert result.error


# ID: ae29e7e5-75e5-4530-8545-5c91935613da
async def test_new_missing_plan_means_not_ok():
    """No detailed plan in the results at all is not ok and says why."""
    phase = _make_phase(lambda *a, **k: _sandbox_result(True))
    result = await phase.execute(_ctx())
    assert result.ok is False
    assert result.error


# ID: 3e4b8115-cab6-4032-bad2-10deccd67f4e
async def test_new_one_failing_test_means_not_ok():
    """When one of several test files fails, the whole result is not ok and gives a reason."""

    # ID: 3ff9cfda-23c3-4d83-a4e5-5c88c9d4eb69
    async def fake_run(*args, **kwargs):
        if kwargs.get("test_path") == "tests/will/test_bad.py":
            return _sandbox_result(False, "AssertionError boom")
        return _sandbox_result(True)

    phase = _make_phase(fake_run)
    plan = _plan(
        _step("tests/will/test_good.py"),
        _step("tests/will/test_bad.py", "def test_b():\n    assert False\n"),
    )
    result = await phase.execute(_ctx_with_plan(plan))
    assert result.ok is False
    assert result.error


# ID: b2aeeda8-98c8-4eb3-9f28-6d8b24a363c7
async def test_new_only_failing_test_means_not_ok():
    """A single failing test file gives ok=False with an error message."""
    phase = _make_phase(lambda *a, **k: _sandbox_result(False, "failed hard"))
    plan = _plan(_step("tests/will/test_bad.py", "def test_b():\n    assert False\n"))
    result = await phase.execute(_ctx_with_plan(plan))
    assert result.ok is False
    assert result.error


# ID: 02264e43-7804-4d68-a9f0-71c7f219c497
async def test_new_test_file_without_code_means_not_ok_even_if_another_passes():
    """A test file step with no code makes the result not ok even when another test passes."""

    # ID: c5eeb505-7fc3-41c3-b6d2-f9d9af2a6575
    async def fake_run(*args, **kwargs):
        return _sandbox_result(True)

    phase = _make_phase(fake_run)
    plan = _plan(
        _step("tests/will/test_good.py"),
        _step("tests/will/test_nocode.py", with_code=False),
    )
    result = await phase.execute(_ctx_with_plan(plan))
    assert result.ok is False
    assert result.error


# ID: 2e3ddc74-870d-4f12-ad9a-218b3b97658c
async def test_new_test_file_with_empty_code_means_not_ok():
    """A test file step whose code is empty gives ok=False with an error."""
    phase = _make_phase(lambda *a, **k: _sandbox_result(True))
    plan = _plan(_step("tests/will/test_empty.py", code=""))
    result = await phase.execute(_ctx_with_plan(plan))
    assert result.ok is False
    assert result.error


# ID: c1036f51-5815-4051-ba83-853fd47e305d
async def test_new_all_passing_gives_ok():
    """When every test file passes the result is ok."""
    phase = _make_phase(lambda *a, **k: _sandbox_result(True))
    plan = _plan(_step("tests/will/test_one.py"), _step("tests/will/test_two.py"))
    result = await phase.execute(_ctx_with_plan(plan))
    assert result.ok is True


# ID: 80369f3f-c21e-4d6c-bd55-7806e805a2eb
async def test_new_old_generated_tests_key_is_not_read():
    """Tests placed under the old unused key are ignored, so no plan still means not ok."""
    phase = _make_phase(lambda *a, **k: _sandbox_result(True))
    ctx = _ctx(test_generation={"generated_tests": [{"code": "x", "symbol_name": "s"}]})
    result = await phase.execute(ctx)
    assert result.ok is False


# ID: c97d47a6-a244-44b2-8d5f-7e94fd1c481a
async def test_new_audit_blocks_coverage_remediation_when_sandbox_not_ok():
    """In the coverage_remediation workflow the audit is not ok when the sandbox stage is not ok."""
    from shared.models.workflow_models import PhaseResult
    from will.phases.audit_phase import AuditPhase

    core = MagicMock()
    core.git_service.repo_path = "/tmp/fake_repo_1680"
    audit = AuditPhase(core)
    audit._sandbox = MagicMock()
    audit._sandbox.execute = AsyncMock(
        return_value=PhaseResult(
            name="sandbox_validation",
            ok=False,
            error="a test failed",
            data={"failed": 1},
            duration_sec=0.0,
        )
    )
    ctx = _ctx("coverage_remediation")
    result = await audit.execute(ctx)
    assert result.ok is False


# ID: 97c44b6d-08fa-4d90-8fcf-a1222dedc833
async def test_stays_audit_passes_coverage_remediation_when_sandbox_ok():
    """In the coverage_remediation workflow the audit stays ok when the sandbox stage is ok."""
    from shared.models.workflow_models import PhaseResult
    from will.phases.audit_phase import AuditPhase

    core = MagicMock()
    core.git_service.repo_path = "/tmp/fake_repo_1680"
    audit = AuditPhase(core)
    audit._sandbox = MagicMock()
    audit._sandbox.execute = AsyncMock(
        return_value=PhaseResult(
            name="sandbox_validation",
            ok=True,
            data={"passed": 1},
            duration_sec=0.0,
        )
    )
    ctx = _ctx("coverage_remediation")
    result = await audit.execute(ctx)
    assert result.ok is True
