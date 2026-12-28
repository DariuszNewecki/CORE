from __future__ import annotations

from shared.infrastructure.repo_code import CollectOutcome


# ID: 12393d2c-8ff2-4b11-b918-4b3bfe5e1a25
def test_CollectOutcome():
    outcome = CollectOutcome(status="passed")

    assert outcome.status == "passed"
    assert outcome.output == ""
    assert outcome.reason == ""


from unittest.mock import MagicMock

from shared.infrastructure import repo_code
from shared.infrastructure.repo_code import register_test_collector


# ID: ff4e408f-dd9a-4196-b474-2f0995171734
def test_register_test_collector(monkeypatch):
    collector = MagicMock()
    monkeypatch.setattr(repo_code, "_collector", None)
    register_test_collector(collector)
    assert repo_code._collector is collector


from unittest.mock import patch

from shared.infrastructure.repo_code import get_test_collector


# ID: 71c3de94-59c0-4a64-8563-dd5201d95442
def test_get_test_collector():
    collector = object()
    with patch("shared.infrastructure.repo_code._collector", collector):
        assert get_test_collector() is collector
