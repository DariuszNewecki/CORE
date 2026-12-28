from __future__ import annotations

from shared.infrastructure.repo_code import CollectOutcome


# ID: 12393d2c-8ff2-4b11-b918-4b3bfe5e1a25
def test_CollectOutcome():
    outcome = CollectOutcome(status="passed")

    assert outcome.status == "passed"
    assert outcome.output == ""
    assert outcome.reason == ""
