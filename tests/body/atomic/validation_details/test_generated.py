from __future__ import annotations

from body.atomic.validation_details import DETAIL_MAX_CHARS, capped


# ID: a8dec868-db83-43ba-84d7-da78ed650f3f
def test_capped():
    # Short text is returned unchanged (but stripped).
    assert capped("  hello  ") == "hello"
    assert capped("") == ""

    # Exactly at the limit: no truncation, no marker.
    exact = "a" * DETAIL_MAX_CHARS
    assert capped(exact) == exact
    assert capped("  " + exact + "  ") == exact

    # Over the limit, keep_start (default): prefix + marker.
    over = "a" * (DETAIL_MAX_CHARS + 10)
    result = capped(over)
    assert result == "a" * DETAIL_MAX_CHARS + "\n..."
    assert result.startswith("a" * DETAIL_MAX_CHARS)
    assert result.endswith("\n...")

    # Over the limit with whitespace: stripped before measuring/cutting.
    result = capped("  " + over + "  ")
    assert result == "a" * DETAIL_MAX_CHARS + "\n..."
    assert len(result) == DETAIL_MAX_CHARS + len("\n...")

    # Over the limit, keep_end=True: marker + suffix.
    tail_text = "b" * (DETAIL_MAX_CHARS + 5)
    result = capped(tail_text, keep_end=True)
    assert result == "...\n" + "b" * DETAIL_MAX_CHARS
    assert result.startswith("...\n")
    assert result.endswith("b" * DETAIL_MAX_CHARS)
    assert len(result) == len("...\n") + DETAIL_MAX_CHARS

    # keep_end=True on short text behaves like the normal early return.
    assert capped("  short  ", keep_end=True) == "short"

    # keep_end=True guards the boundary exactly at the limit.
    assert capped(exact, keep_end=True) == exact
