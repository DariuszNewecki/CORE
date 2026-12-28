from __future__ import annotations

from shared.models.investigation_finding import InvestigationFinding


# ID: a4e8eb72-d954-4b42-a689-2f5dd6d946bc
def test_InvestigationFinding():
    finding = InvestigationFinding(
        path="src/app.py",
        scope="file",
        category="structure",
        statement="The module defines a single public entry point.",
        evidence_refs=["src/app.py", "sha256:abc123"],
        confidence=0.9,
    )

    payload = finding.as_payload()

    assert payload == {
        "path": "src/app.py",
        "scope": "file",
        "category": "structure",
        "statement": "The module defines a single public entry point.",
        "evidence_refs": ["src/app.py", "sha256:abc123"],
        "confidence": 0.9,
    }
    assert "authority" not in payload
    assert payload["evidence_refs"] is not finding.evidence_refs
