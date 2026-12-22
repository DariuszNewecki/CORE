from __future__ import annotations

from shared.infrastructure.storage.file_classifier import get_file_classification


# ID: 313863df-2cf9-4be3-8fd8-b5bb3d882618
def test_get_file_classification():
    assert get_file_classification("example.py") == "python"
    assert get_file_classification("config.yaml") == "yaml"
    assert get_file_classification("config.yml") == "yaml"
    assert get_file_classification("README.md") == "text"
    assert get_file_classification("notes.txt") == "text"
    assert get_file_classification("data.json") == "text"
    assert get_file_classification("archive.zip") == "unknown"
