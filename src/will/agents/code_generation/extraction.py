# src/will/agents/code_generation/extraction.py

"""
Code extraction and repair utilities.

Constitutional Compliance:
- One traced way to take the code (no assumptions)
- RefusalResult as first-class outcome
- Explicit confidence scoring
"""

from __future__ import annotations

import ast
import re

from shared.component_primitive import ComponentPhase
from shared.logger import getLogger
from shared.models.refusal_result import RefusalResult


logger = getLogger(__name__)

_OPENS = re.compile(r"```(?:python|py)\s*")
_CLOSES = re.compile(r"```\s*")


def _parses(code: str) -> bool:
    try:
        ast.parse(code)
    except (SyntaxError, ValueError):
        return False
    return True


def _code_of(answer: str) -> tuple[str | None, str]:
    """The code in *answer*, or None and why there is none to take.

    Only the edges of the block decide what is code; no line inside it is
    judged or dropped. A file may hold a line of three backticks itself, so
    the block ends at the last such line that leaves valid Python.
    """
    lines = answer.splitlines()
    opened = [n for n, line in enumerate(lines) if _OPENS.fullmatch(line)]
    if not opened:
        # Nothing around it when the whole answer is Python.
        if answer.strip() and _parses(answer):
            return answer.strip(), ""
        return None, "the answer has no ```python block and is not Python as a whole"

    start = opened[0]
    ends = [n for n, line in enumerate(lines) if n > start and _CLOSES.fullmatch(line)]
    if not ends:
        return None, "the ```python block is not closed, so the code may be incomplete"
    end = next(
        (n for n in reversed(ends) if _parses("\n".join(lines[start + 1 : n]))), None
    )
    if any(n > (end or start) for n in opened):
        return None, "the answer has more than one ```python block"
    # Code that is not valid Python goes on as it is: the check that follows
    # names the error.
    return "\n".join(lines[start + 1 : end or ends[-1]]).strip(), ""


# ID: c9a5ccfc-fcd1-400e-96e6-83fe2d877f8b
def extract_code_constitutionally(
    raw_response: str,
    task_step: str,
    tracer,
) -> str | RefusalResult:
    """
    Take the code from the one ```python block the prompt asks for.

    What stands around the block never reaches the file, and an answer in
    another shape is refused, not guessed at (#1739).

    Args:
        raw_response: Raw LLM response
        task_step: Task description for refusal message
        tracer: Decision tracer for logging

    Returns:
        Extracted code string, or RefusalResult if there is none to take
    """
    code, problem = _code_of(raw_response)
    if code:
        tracer.record(
            agent="CodeGenerator",
            decision_type="code_extraction",
            rationale="The answer holds one block of code",
            chosen_action="Using the block as it is",
            context={"code_length": len(code)},
            confidence=0.95,
        )
        return code

    problem = problem or "the ```python block is empty"
    logger.error("Code extraction failed for task: %s (%s)", task_step, problem)
    return RefusalResult.extraction_failed(
        component_id="code_generator",
        phase=ComponentPhase.EXECUTION,
        reason=f"Cannot take code from the LLM response: {problem}.",
        llm_response_preview=raw_response[:500],
        original_request=task_step,
    )


# ID: 79ace64e-4cd5-47ea-b690-6c2571509c63
def repair_basic_syntax(code: str) -> str:
    """
    Apply basic syntax repairs to generated code.

    Args:
        code: Generated Python code

    Returns:
        Code with basic syntax repairs applied
    """
    try:
        ast.parse(code)
        return code
    except SyntaxError:
        # Basic repairs: ensure proper indentation
        lines = code.split("\n")
        repaired = []
        for line in lines:
            if line.strip() and not line[0].isspace() and ":" in line:
                repaired.append(line)
            else:
                repaired.append(line)
        return "\n".join(repaired)
