# src/body/sandbox/break_proof.py

"""Does a test notice when its function is broken? (#1706)

Runs a test that passes on versions of its function that were broken on
purpose (body.validators.code_breaks). Each version replaces the source file in
the sandbox's own copy of the repository; the checkout is never written, and
the runs stay out of the test records.

Only a failing test counts as noticed. A run that did not happen, timed out or
broke before the test itself began says nothing about the test, and counts in
neither direction.
"""

from __future__ import annotations

import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from body.sandbox.repo_tests import run_tests
from body.validators.code_breaks import CodeBreak, find_breaks
from shared.action_types import ActionImpact, ActionResult
from shared.infrastructure.intent.operational_config import load_operational_config
from shared.logger import getLogger


logger = getLogger(__name__)

# One test needs a few seconds. A break can make a loop endless.
BREAK_TIMEOUT_SEC = 60


# ID: 72c68c4d-3af7-44a9-be73-1c71b0ce1eeb
async def prove_on_breaks(
    *,
    source_file: str,
    symbol_name: str,
    test_file: tuple[str, bytes],
    new_tests: Sequence[str],
    repo_root: Path,
    action_id: str,
) -> ActionResult:
    """Run ``new_tests`` of *test_file* (path in the copy, content) on broken
    versions of *symbol_name*; ok when enough of them are noticed.

    ``data["proof"]`` holds the numbers; ``data["error"]`` tells the writer of
    the test which breaks went unnoticed.
    """
    start = time.perf_counter()

    def _result(ok: bool, proof: dict[str, Any], **data: Any) -> ActionResult:
        return ActionResult(
            action_id=action_id,
            ok=ok,
            data={"proof": proof, **data},
            duration_sec=time.perf_counter() - start,
            impact=ActionImpact.READ_ONLY,
        )

    config = load_operational_config().test_proof
    limit, share = config.max_breaks, config.min_share_noticed
    if limit is None or share is None or limit < 1 or not 0 < share <= 1:
        return _result(
            False,
            {},
            error="test_proof.max_breaks (1 or more) and test_proof.min_share_noticed "
            "(a share above 0, at most 1) must be set in operational_config.yaml",
            retryable=False,
        )
    if not new_tests:
        return _result(False, {}, error="The code defines no test function.")

    source = (repo_root / source_file).read_text(encoding="utf-8")
    breaks = find_breaks(source, symbol_name, limit)
    if not breaks:
        logger.info("Nothing to break in %s::%s", source_file, symbol_name)
        return _result(
            True, {"proof": "not provable", "breaks_tried": 0, "breaks_noticed": 0}
        )

    targets = [f"{test_file[0]}::{name}" for name in new_tests]
    noticed = 0
    unnoticed: list[CodeBreak] = []
    not_judged: list[str] = []
    for broken in breaks:
        run = await run_tests(
            target=targets[0],
            extra_targets=targets[1:],
            action_id=action_id,
            repo_root=repo_root,
            timeout_sec=BREAK_TIMEOUT_SEC,
            overlay=(test_file, (source_file, broken.source.encode("utf-8"))),
            record=False,
        )
        if _test_failed(run.data):
            noticed += 1
        elif run.ok:
            unnoticed.append(broken)
        else:
            not_judged.append(str(run.data.get("status")))

    judged = noticed + len(unnoticed)
    proven = judged > 0 and noticed >= share * judged
    proof = {
        "proof": "proven" if proven else "refused",
        "breaks_tried": len(breaks),
        "breaks_noticed": noticed,
        "breaks_not_judged": len(not_judged),
    }
    if proven:
        return _result(True, proof)
    if not judged:
        return _result(
            False,
            proof,
            error="The test passes, but whether it notices a fault could not be "
            f"judged: none of the {len(breaks)} runs on a broken version of "
            f"`{symbol_name}` reached the test ({', '.join(sorted(set(not_judged)))}).",
            # The sandbox did not run anything: another test changes nothing.
            retryable=set(not_judged) != {"not_run"},
        )
    return _result(
        False, proof, error=_what_was_missed(symbol_name, noticed, judged, unnoticed)
    )


def _test_failed(data: dict[str, Any]) -> bool:
    """The test itself failed. pytest reports a failure before the test began, in
    its preparation or its import, as ERROR."""
    return data.get("status") == "failed" and any(
        line.startswith("FAILED ") for line in str(data.get("stdout", "")).splitlines()
    )


def _what_was_missed(
    symbol_name: str, noticed: int, judged: int, unnoticed: list[CodeBreak]
) -> str:
    lines = [
        f"The test passes, but it noticed only {noticed} of {judged} faults that were "
        f"put into `{symbol_name}` on purpose. It still passed after each of these "
        "changes, made one at a time:",
        *(f"- line {b.line}: {b.change}" for b in unnoticed),
        "Keep what the test checks now and add, in the same test function, the cases "
        "and exact assertions that fail after these changes.",
    ]
    return "\n".join(lines)
