# src/will/phases/sandbox_validation_phase.py

"""
Sandbox Validation Phase - Validates generated tests in isolation.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from shared.infrastructure.intent.operational_config import load_operational_config
from shared.infrastructure.intent.test_coverage_paths import is_test_file
from shared.logger import getLogger
from shared.models.workflow_models import PhaseResult
from will.test_generation.sandbox import PytestSandboxRunner


_CFG = load_operational_config().testing


if TYPE_CHECKING:
    from shared.context import CoreContext
    from will.orchestration.workflow_orchestrator import WorkflowContext

logger = getLogger(__name__)


# ID: 0c2755e4-d5e3-43ba-bba6-53769de54d57
class SandboxValidationPhase:
    """
    Validates generated tests by running them in an isolated sandbox.

    CONSTITUTIONAL COMPLIANCE:
    - Receives CoreContext via dependency injection.
    - Resolves filesystem paths via context services, not global settings.
    """

    def __init__(self, context: CoreContext):
        self.context = context
        self.file_service = context.file_service
        repo_root = str(context.git_service.repo_path)
        self.sandbox = PytestSandboxRunner(
            file_handler=self.file_service, repo_root=repo_root
        )

    # ID: 3902df50-3fc5-4b54-971c-3f3b7f36ce8c
    async def execute(self, ctx: WorkflowContext) -> PhaseResult:
        """
        Execute sandbox validation on generated tests.

        Test files are collected from the code_generation phase's DetailedPlan
        (results['code_generation']['detailed_plan']). Every plan step whose
        file_path is a test file (per is_test_file) is run in its own sandbox
        invocation, with that file's own path passed as test_path.

        Args:
            ctx: Workflow context containing generated test code

        Returns:
            PhaseResult with validation results. ok=True only when there is at
            least one test file and all of them pass.
        """
        start_time = time.time()

        # Collect test files from the DetailedPlan written by the code_generation phase.
        code_gen_data = ctx.results.get("code_generation", {})
        detailed_plan = code_gen_data.get("detailed_plan")

        if detailed_plan is None:
            logger.info("No detailed plan to validate")
            return PhaseResult(
                name="sandbox_validation",
                ok=False,
                data={"skipped": True, "reason": "no test files in plan"},
                error="no test files found in detailed plan",
                duration_sec=time.time() - start_time,
            )

        test_steps: list[tuple[str, str]] = []
        for step in detailed_plan.steps:
            params = step.params or {}
            file_path = params.get("file_path", "")
            if not file_path or not is_test_file(str(file_path)):
                continue
            test_code = params.get("code", "")
            test_steps.append((str(file_path), str(test_code)))

        if not test_steps:
            logger.info("No test files to validate")
            return PhaseResult(
                name="sandbox_validation",
                ok=False,
                data={"skipped": True, "reason": "no test files in plan"},
                error="no test files found in detailed plan",
                duration_sec=time.time() - start_time,
            )

        passed_count = 0
        failed_count = 0
        results = []
        error_parts: list[str] = []

        for test_path, test_code in test_steps:
            if not test_code.strip():
                failed_count += 1
                message = f"test file has no code: {test_path}"
                logger.warning("❌ %s", message)
                error_parts.append(message)
                results.append(
                    {
                        "symbol_name": test_path,
                        "test_path": test_path,
                        "passed": False,
                        "error": message,
                        "passed_tests": 0,
                        "failed_tests": 0,
                    }
                )
                continue

            logger.info("🧪 Validating test file: %s", test_path)

            # Run in sandbox, each test file in its own invocation with its own path
            sandbox_result = await self.sandbox.run(
                code=test_code,
                symbol_name=test_path,
                timeout_seconds=_CFG.sandbox_timeout_sec,
                test_path=test_path,
            )

            if sandbox_result.passed:
                passed_count += 1
                logger.info("✅ Test passed: %s", test_path)
            else:
                failed_count += 1
                message = f"test failed: {test_path} - {sandbox_result.error}"
                logger.warning("❌ %s", message)
                error_parts.append(message)

            results.append(
                {
                    "symbol_name": test_path,
                    "test_path": test_path,
                    "passed": sandbox_result.passed,
                    "error": sandbox_result.error,
                    "passed_tests": sandbox_result.passed_tests,
                    "failed_tests": sandbox_result.failed_tests,
                }
            )

        duration = time.time() - start_time
        ok = failed_count == 0 and passed_count > 0

        logger.info(
            "🏁 Sandbox validation complete: %d passed, %d failed",
            passed_count,
            failed_count,
        )

        return PhaseResult(
            name="sandbox_validation",
            ok=ok,
            data={
                "total_tests": len(test_steps),
                "passed": passed_count,
                "failed": failed_count,
                "results": results,
            },
            error="; ".join(error_parts),
            duration_sec=duration,
        )
