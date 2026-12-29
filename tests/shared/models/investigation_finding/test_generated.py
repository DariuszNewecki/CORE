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


from unittest.mock import MagicMock


# ID: 3f2e3abe-1370-40eb-b0e8-876ac9e99a09
def test_InvestigationFinding_as_payload():
    finding = MagicMock(spec=InvestigationFinding)
    finding.path = "/src/app.py"
    finding.scope = "module"
    finding.category = "correctness"
    finding.statement = "Function may raise unhandled exception"
    finding.evidence_refs = ("ref-1", "ref-2")
    finding.confidence = 0.85
    finding.authority = "security-review"

    payload = InvestigationFinding.as_payload(finding)

    assert payload == {
        "path": "/src/app.py",
        "scope": "module",
        "category": "correctness",
        "statement": "Function may raise unhandled exception",
        "evidence_refs": ["ref-1", "ref-2"],
        "confidence": 0.85,
        "authority": "security-review",
    }
