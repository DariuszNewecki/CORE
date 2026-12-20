from __future__ import annotations

from shared.utils.test_gen_utils import strip_leading_future_imports


# ID: d936e3d0-1285-4e55-816c-780b0fe0621f
def test_strip_leading_future_imports():
    code = "from __future__ import annotations\nfrom __future__ import division\n\ndef foo():\n    return 1\n"
    result = strip_leading_future_imports(code)
    assert "from __future__" not in result
    assert "def foo():" in result
    assert "return 1" in result
