from __future__ import annotations

import shared.models.grc_verdict as grc_verdict


# ID: a975d556-c87d-4541-91f7-709a0b204b8e
def test_RequirementVerdict_is_verdict():
    RequirementVerdict = grc_verdict.RequirementVerdict
    is_verdict_attr = RequirementVerdict.__dict__["is_verdict"]

    # Support both plain methods and property-decorated implementations.
    # ID: 8084b3d7-8935-4234-8dfa-79208e795393
    def evaluate(instance):
        if isinstance(is_verdict_attr, property):
            return is_verdict_attr.fget(instance)
        return is_verdict_attr(instance)

    instance = RequirementVerdict.__new__(RequirementVerdict)

    instance.status = "passed"
    assert evaluate(instance) is True

    instance.status = "needs_human"
    assert evaluate(instance) is False

    instance.status = "unavailable"
    assert evaluate(instance) is False


from shared.models.grc_verdict import Applicability


# ID: 5ef84e98-766c-4c8a-8096-12516870645e
def test_Applicability():
    assert Applicability.IN_SCOPE.value == "in_scope"
    assert Applicability.OUT_OF_SCOPE.value == "out_of_scope"
    assert Applicability.UNCERTAIN.value == "uncertain"

    assert str(Applicability.IN_SCOPE) == "in_scope"
    assert str(Applicability.OUT_OF_SCOPE) == "out_of_scope"
    assert str(Applicability.UNCERTAIN) == "uncertain"

    assert Applicability("in_scope") is Applicability.IN_SCOPE
    assert Applicability("out_of_scope") is Applicability.OUT_OF_SCOPE
    assert Applicability("uncertain") is Applicability.UNCERTAIN
    assert isinstance(Applicability.IN_SCOPE, str)


from shared.models.grc_verdict import RequirementStatus


# ID: c2fb65df-dfc6-473a-b038-286b83b8dfdd
def test_RequirementStatus():
    assert RequirementStatus.SATISFIED.value == "satisfied"
    assert str(RequirementStatus.SATISFIED) == "satisfied"
    assert RequirementStatus.NOT_COVERED.value == "not_covered"
    assert str(RequirementStatus.NOT_COVERED) == "not_covered"
    assert (
        RequirementStatus("covered_unauthoritatively")
        is RequirementStatus.COVERED_UNAUTHORITATIVELY
    )
    assert RequirementStatus.UNAVAILABLE.value == "unavailable"


from shared.models.grc_verdict import ApplicabilityAssessment


# ID: 62931a08-b4ed-4254-bd8f-01c557af9997
def test_ApplicabilityAssessment():
    from shared.models.grc_verdict import Applicability, EvidenceClass

    assessment = ApplicabilityAssessment(
        framework_id="soc2",
        applicability=Applicability.IN_SCOPE,
        evidence_class=EvidenceClass.ATTESTED,
        detected_domains=["security", "compliance"],
        rationale="Framework clearly applies to the corpus.",
    )

    assert assessment.framework_id == "soc2"
    assert assessment.applicability is Applicability.IN_SCOPE
    assert assessment.evidence_class is EvidenceClass.ATTESTED
    assert assessment.detected_domains == ["security", "compliance"]
    assert assessment.rationale == "Framework clearly applies to the corpus."
    assert assessment.requires_confirmation is False


# ID: 53c7c93f-397b-4c27-b55e-909f31ea52a0
def test_ApplicabilityAssessment_requires_confirmation():
    in_scope = ApplicabilityAssessment(
        framework_id="fw-1",
        evidence_class="class-a",
        applicability=Applicability.IN_SCOPE,
    )
    assert in_scope.requires_confirmation is False

    out_of_scope = ApplicabilityAssessment(
        framework_id="fw-1",
        evidence_class="class-a",
        applicability=Applicability.OUT_OF_SCOPE,
    )
    assert out_of_scope.requires_confirmation is True

    uncertain = ApplicabilityAssessment(
        framework_id="fw-1",
        evidence_class="class-a",
        applicability=Applicability.UNCERTAIN,
    )
    assert uncertain.requires_confirmation is True


from shared.models.grc_verdict import EvidenceItem


# ID: 0a22161d-9df0-4775-9845-1da54d5f6b20
def test_EvidenceItem():
    item = EvidenceItem(
        document="docs/controls/access_control.md",
        relevance=0.87,
        authority=0.92,
        cite="Requires MFA for privileged access.",
    )

    assert item.document == "docs/controls/access_control.md"
    assert item.relevance == 0.87
    assert item.authority == 0.92
    assert item.cite == "Requires MFA for privileged access."

    default_item = EvidenceItem(document="docs/policy.md", relevance=0.5)
    assert default_item.document == "docs/policy.md"
    assert default_item.relevance == 0.5
    assert default_item.authority is None
    assert default_item.cite == ""


from unittest.mock import MagicMock, patch

from shared.models.grc_verdict import RequirementVerdict


# ID: 51bab1b4-8558-4a49-b9a0-3302a305253f
def test_RequirementVerdict():
    applicability = MagicMock()
    status = MagicMock()
    evidence_class = MagicMock()

    with patch("shared.models.grc_verdict._GAP_STATUSES", frozenset({status})):
        with patch("shared.models.grc_verdict._NON_VERDICT_STATUSES", frozenset()):
            verdict = RequirementVerdict(
                requirement_id="REQ-001",
                applicability=applicability,
                status=status,
                evidence_class=evidence_class,
                rationale="some rationale",
                statement="The system shall do X",
            )

            assert verdict.requirement_id == "REQ-001"
            assert verdict.applicability is applicability
            assert verdict.status is status
            assert verdict.evidence_class is evidence_class
            assert verdict.rationale == "some rationale"
            assert verdict.statement == "The system shall do X"
            assert verdict.evidence == []
            assert verdict.is_gap is True
            assert verdict.is_verdict is True


from shared.models.grc_verdict import _GAP_STATUSES


# ID: df038aa1-b30a-4107-94d5-f2e55389573c
def test_RequirementVerdict_is_gap():
    gap_status = next(iter(_GAP_STATUSES))

    verdict = MagicMock()
    verdict.status = gap_status

    result = RequirementVerdict.is_gap.fget(verdict)
    assert result is True
