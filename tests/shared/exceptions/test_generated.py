from __future__ import annotations


# ID: 55da1f69-b1aa-414d-beba-e7c18ec61d7a
def test_CoreException():
    from shared.exceptions import CoreException

    exc = CoreException("something went wrong")

    assert exc.message == "something went wrong"
    assert str(exc) == "something went wrong"
    assert isinstance(exc, Exception)
