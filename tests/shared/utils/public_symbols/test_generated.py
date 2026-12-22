from __future__ import annotations

from shared.utils.public_symbols import name_key


# ID: 9b667119-2388-4b88-a7e6-022de546d3a8
def test_name_key():
    assert name_key("Svc.run") == "svcrun"
    assert name_key("Svc_run") == "svcrun"
    assert name_key("svc_run") == "svcrun"
