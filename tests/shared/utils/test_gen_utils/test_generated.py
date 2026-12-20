from __future__ import annotations

from shared.utils.test_gen_utils import strip_leading_future_imports


# ID: d936e3d0-1285-4e55-816c-780b0fe0621f
def test_strip_leading_future_imports():
    code = "from __future__ import annotations\nfrom __future__ import division\n\ndef foo():\n    return 1\n"
    result = strip_leading_future_imports(code)
    assert "from __future__" not in result
    assert "def foo():" in result
    assert "return 1" in result


from shared.utils.test_gen_utils import extract_from_fences


# ID: be2a2a8f-ace8-4ade-aba6-e7e06e344988
def test_extract_from_fences():
    raw = "Here is the code:\n```python\ndef add(a, b):\n    return a + b\n```\nDone."
    result = extract_from_fences(raw)
    assert result == "def add(a, b):\n    return a + b"


from shared.utils.test_gen_utils import derive_module_path


# ID: 93def498-728d-4442-80e7-f6623d69907a
def test_derive_module_path():
    assert derive_module_path("src/will/workers/foo.py") == "will.workers.foo"
