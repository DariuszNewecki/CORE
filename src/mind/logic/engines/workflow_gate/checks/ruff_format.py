# src/mind/logic/engines/workflow_gate/checks/ruff_format.py

"""
Ruff format workflow check.

Verifies that source files conform to ruff's formatting standard.
Enforces: code.style.ruff_format

Runs `ruff format --check --output-format concise` asynchronously and reports
files that would be reformatted as violations.
"""

from __future__ import annotations

import asyncio
import re
from pathlib import Path
from typing import Any

from mind.logic.engines.workflow_gate.base_check import WorkflowCheck
from shared.infrastructure.intent.operational_config import load_operational_config
from shared.logger import getLogger
from shared.utils.subprocess_utils import run_command_async


logger = getLogger(__name__)

_CFG = load_operational_config().workflow_gate

# Matches concise-format lines such as:
#   src/a.py:1:3: unformatted: File would be reformatted
# The path is captured so only the path is reported as a violation.
_CONCISE_UNFORMATTED_RE = re.compile(r"^(?P<path>.+?):\d+:\d+:\s*unformatted\b")


# ID: 58a4df52-9edf-475e-b196-781cabfcfbe5
class RuffFormatCheck(WorkflowCheck):
    """
    Verifies source files conform to ruff formatting.

    Runs `ruff format --check` asynchronously and reports files that
    would be reformatted. Files matching the exclude pattern (e.g.
    scripts/ or dev-scripts/) are skipped.
    """

    check_type = "ruff_format_check"

    # ID: a3ceba34-e217-48ec-9a03-6d488ebaba77
    async def verify(self, file_path: Path | None, params: dict[str, Any]) -> list[str]:
        """
        Run ruff format --check asynchronously.

        Args:
            file_path: Unused (context-level check, always None)
            params: Check parameters; supports 'exclude_pattern' regex

        Returns:
            List of violation messages (empty = all files formatted correctly)
        """
        target = "src"
        exclude_pattern = params.get("exclude_pattern", r"^(scripts|dev-scripts)/")
        violations: list[str] = []

        try:
            result = await asyncio.wait_for(
                run_command_async(
                    [
                        "ruff",
                        "format",
                        "--check",
                        "--output-format",
                        "concise",
                        target,
                    ]
                ),
                timeout=_CFG.ruff_format_timeout_sec,
            )

            if result.returncode != 0:
                output = result.stdout
                if output:
                    for line in output.splitlines():
                        line = line.strip()
                        if not line:
                            continue
                        # Concise output: "<path>:<line>:<col>: unformatted: ..."
                        match = _CONCISE_UNFORMATTED_RE.match(line)
                        if match is None:
                            # Ignore summary lines and any other non-matching output.
                            continue
                        path = match.group("path").strip()
                        if path and not re.search(exclude_pattern, path):
                            violations.append(path)
                else:
                    violations.append(f"Ruff format check failed: {result.stderr}")

        except TimeoutError:
            violations.append(
                f"Ruff format check timed out (>{_CFG.ruff_format_timeout_sec:g}s)"
            )
        except FileNotFoundError as exc:
            # ruff not installed in this environment. Silent skip; see #549.
            logger.debug("%s skipped: ruff not installed (%s)", self.check_type, exc)
            return []
        except Exception as e:
            violations.append(f"Ruff format check error: {e}")

        return violations
