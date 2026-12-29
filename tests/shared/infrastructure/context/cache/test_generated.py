from __future__ import annotations

from unittest.mock import MagicMock, patch


# ID: fb51bc34-6ab7-42de-aebe-b5fe4d1d4222
def test_ContextCache(tmp_path):
    from shared.infrastructure.context.cache import ContextCache

    cache_dir = tmp_path / "context_cache"
    handler = MagicMock()
    cache = ContextCache(cache_dir=str(cache_dir), file_handler=handler)

    # The folder is only remembered here
    assert cache.cache_dir == cache_dir
    # Nothing is made before the first write (#1698); that write is faked below.
    assert not cache_dir.exists()
    cache_dir.mkdir()

    packet = {"key": "value"}
    cache_file = cache_dir / "abc123.yaml"

    # avoid the repository-boundary check inside the real serializer by mocking it
    # and manually creating the cache file to exercise get()/clear_all() happy paths
    with (
        patch(
            "shared.infrastructure.context.cache.ContextSerializer.to_yaml"
        ) as mock_to_yaml,
        patch(
            "shared.infrastructure.context.cache.ContextSerializer.from_yaml",
            return_value=packet,
        ) as mock_from_yaml,
    ):
        cache.set("abc123", packet)
        mock_to_yaml.assert_called_once_with(packet, str(cache_file), handler)

        cache_file.write_text("key: value\n", encoding="utf-8")

        result = cache.get("abc123")
        assert result == packet
        mock_from_yaml.assert_called_once_with(str(cache_file))

    # clear_all removes yaml entries and reports the count
    removed = cache.clear_all()
    assert removed == 1
    assert not cache_file.exists()


from pathlib import Path

from shared.infrastructure.context.cache import ContextCache


# ID: 844ab362-a115-42c7-a26a-ad715e11e0b1
def test_ContextCache_get(tmp_path: Path):
    cache = ContextCache(cache_dir=str(tmp_path), file_handler=MagicMock())
    cache.ttl_hours = 24

    cache_file = cache.cache_dir / "abc123.yaml"
    cache_file.write_text("dummy: yaml")

    expected_packet = {"key": "value"}

    with (
        patch.object(cache, "_get_age_hours", return_value=1.0),
        patch(
            "shared.infrastructure.context.cache.ContextSerializer.from_yaml",
            return_value=expected_packet,
        ) as mock_from_yaml,
    ):
        result = cache.get("abc123")

    assert result == expected_packet
    mock_from_yaml.assert_called_once_with(str(cache_file))


# ID: fbc3d331-564d-4893-a631-9472b8604f5f
def test_ContextCache_set(tmp_path):
    cache = ContextCache(cache_dir=str(tmp_path))
    packet = {"key": "value"}

    with patch(
        "shared.infrastructure.context.cache.ContextSerializer.to_yaml"
    ) as mock_to_yaml:
        cache.set("mycachekey1234", packet)

    mock_to_yaml.assert_called_once_with(
        packet, str(tmp_path / "mycachekey1234.yaml"), cache._file_handler
    )


# ID: e8df6a0a-9662-41b9-9dd6-55788e52062a
def test_ContextCache_put(tmp_path):
    cache = ContextCache(cache_dir=str(tmp_path / "context_cache"))

    with patch.object(ContextCache, "set") as mock_set:
        packet = {"key": "value"}
        cache.put("some-cache-key", packet)

        mock_set.assert_called_once_with("some-cache-key", packet)


# ID: 6339e628-f3a3-4093-9b29-b119512c0f79
def test_ContextCache_clear_all(tmp_path):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)

    file_a = cache_dir / "a.yaml"
    file_b = cache_dir / "b.yaml"
    file_c = cache_dir / "c.yaml"
    for f in (file_a, file_b, file_c):
        f.write_text("data: value\n", encoding="utf-8")

    # Non-yaml file should be left untouched
    other = cache_dir / "keep.txt"
    other.write_text("keep\n", encoding="utf-8")

    cache = ContextCache(cache_dir=str(cache_dir))

    removed = cache.clear_all()

    assert removed == 3
    assert not file_a.exists()
    assert not file_b.exists()
    assert not file_c.exists()
    assert other.exists()
