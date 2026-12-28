from __future__ import annotations

from unittest.mock import patch

from shared.infrastructure.vector.adapters.constitutional.doc_key_resolver import (
    compute_doc_key,
)


# ID: 1f3f036d-c763-4d2a-a3c6-2f6ffed3133a
def test_compute_doc_key(tmp_path):
    intent_root = tmp_path / ".intent"
    meta_file = intent_root / "META" / "architecture" / "adr-001.md"
    meta_file.parent.mkdir(parents=True)
    meta_file.write_text("content", encoding="utf-8")

    with patch(
        "shared.infrastructure.vector.adapters.constitutional.doc_key_resolver._get_known_roots",
        return_value=["META", "specs"],
    ):
        result = compute_doc_key(
            meta_file,
            key_root="project",
            intent_root=intent_root,
        )

    assert result == "metadata/architecture/adr-001"
