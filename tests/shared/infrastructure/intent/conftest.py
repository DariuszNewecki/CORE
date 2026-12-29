# tests/shared/infrastructure/intent/conftest.py
"""Every test here starts and ends with empty law caches.

These modules keep what they read from the law once per process. A test that
replaces the loader passes alone, but in a full run an earlier test has already
filled the cache and the replacement is never asked. The other way round, the
replaced value stayed in the cache for the tests that came after.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from shared.infrastructure.intent import operational_mode
from shared.infrastructure.intent.canonical_enums import reload_enums_cache
from shared.infrastructure.intent.generation_budget import load_generation_budget
from shared.infrastructure.intent.rule_registry import (
    get_rule_enforcement_map,
    get_rule_registry,
)
from shared.infrastructure.intent.target_class import reset_target_class_cache


def _empty_caches() -> None:
    reload_enums_cache()
    reset_target_class_cache()
    get_rule_registry.cache_clear()
    get_rule_enforcement_map.cache_clear()
    load_generation_budget.cache_clear()
    operational_mode._first_call_logged = False


@pytest.fixture(autouse=True)
def _fresh_law_caches() -> Iterator[None]:
    _empty_caches()
    yield
    _empty_caches()
