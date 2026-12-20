from __future__ import annotations

import uuid

from shared.utils.common_knowledge import get_deterministic_id


# ID: 863392e9-ac17-49c3-aaa9-fb800681c9a6
def test_get_deterministic_id():
    text = "constitutional-test-text"

    result = get_deterministic_id(text)

    assert isinstance(result, str)
    assert result == str(uuid.uuid5(uuid.NAMESPACE_URL, text))
    # Deterministic: same input yields the same ID
    assert get_deterministic_id(text) == result
