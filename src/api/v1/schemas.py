# src/api/v1/schemas.py

"""
Shared Pydantic response models for API v1 routes.

CONSTITUTIONAL:
- Pure data layer — no I/O, no business logic, no layer imports.
- All models carry `from __future__ import annotations` per Python 3.12 project standard.
- Every public API route MUST declare response_model= using a type defined here
  (architecture.api.response_must_use_declared_schema — reporting, ramps to blocking).
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field


# ── Async dispatch ────────────────────────────────────────────────────────────


# ID: a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d
class AsyncDispatchResponse(BaseModel):
    """Standard 202 response for all async-dispatch POST endpoints.

    Callers poll `href` to read the persisted run record once the
    background task completes.
    """

    run_id: str
    status: str
    href: str


# ── Cognitive-role projection (#821 Unit 2) ────────────────────────────────────


# ID: b3e7c1a9-4f8d-4b2e-9a6c-1d7f3e8b2c5a
class CognitiveRoleProjectionResponse(BaseModel):
    """Response for POST /v1/cognitive-roles/project.

    `data` carries the ActionResult.data shape from `project.cognitive_roles`:
    in_sync, drift, db_only_roles, yaml_only_roles, non_canonical, dry_run,
    and (when write=True) applied/blocked.
    """

    ok: bool
    data: dict[str, Any]
    duration_sec: float


# ── llm_resources authoring (#821 Unit 3) ──────────────────────────────────────


# ID: 3f7c1e5a-9d2b-4c6e-a0f4-8b2d6a0c4e8f
class LlmResourceAuthoringResponse(BaseModel):
    """Response for POST /v1/llm-resources/author.

    `data` carries the ActionResult.data shape from `author.llm_resource`:
    valid, violations, dry_run, and (on a successful write) `resource`.
    """

    ok: bool
    data: dict[str, Any]
    duration_sec: float


# ── Audit runs ────────────────────────────────────────────────────────────────


# ID: b2c3d4e5-f6a7-4b8c-9d0e-1f2a3b4c5d6e
class AuditRunResponse(BaseModel):
    """GET /v1/audit/runs/{run_id} response shape (ADR-054 amendment)."""

    run_id: str
    verdict: str | None
    finding_count: int
    blocking_count: int
    started_at: str | None
    finished_at: str | None
    status: str
    findings: list[Any]


# ── Fix runs ──────────────────────────────────────────────────────────────────


# ID: cdd1d849-df18-4c26-89b1-d5380d0fecb5
class FixRunResponse(BaseModel):
    """GET /v1/fix/runs/{run_id} response shape (ADR-055 D2)."""

    run_id: str
    kind: str | None
    fix_id: str | None
    target_files: list[str] | None
    write: bool
    status: str
    requested_by: str | None
    requested_at: str | None
    started_at: str | None
    finished_at: str | None
    result: dict[str, Any] | None
    error: str | None


# ID: 3f1a2b4c-5d6e-4f7a-8b9c-0d1e2f3a4b5c
class FixIRResponse(BaseModel):
    """POST /v1/fix/ir synchronous response — the written scaffold path."""

    path: str


# ID: 4a2b3c5d-6e7f-4a8b-9c0d-1e2f3a4b5c6d
class ActionCommandItem(BaseModel):
    """Metadata for one registered atomic action (GET /v1/fix/commands)."""

    action_id: str
    description: str | None = None
    category: str | None = None
    policies: list[str] = []
    impact_level: str | None = None
    requires_db: bool = False
    requires_vectors: bool = False
    remediates: list[str] = []


# ID: 4d400b0b-e01b-4169-bd0f-b3e45ab4fb97
class FixCommandListResponse(BaseModel):
    """GET /v1/fix/commands response — whitelisted action metadata."""

    count: int
    commands: list[ActionCommandItem]


# ── Remediation runs ──────────────────────────────────────────────────────────


# ID: a8926799-be01-4b50-b367-16349c35038c
class RemediationRunResponse(BaseModel):
    """GET /v1/audit/remediations/{run_id} response shape."""

    run_id: str
    audit_run_id: str | None
    mode: str
    write: bool
    status: str
    requested_by: str | None
    requested_at: str | None
    started_at: str | None
    finished_at: str | None
    result: dict[str, Any] | None
    error: str | None


# ── Governance chain ──────────────────────────────────────────────────────────


# ID: f9fa4af8-b42b-4055-8cf0-f27110f7d425
class FindingEvidence(BaseModel):
    """A single blackboard finding linked to a proposal."""

    entry_id: str
    subject: str | None = None
    status: str | None = None
    check_id: str | None = None
    rule_id: str | None = None
    file_path: str | None = None
    severity: str | None = None
    evidence: Any | None = None
    evidence_class: str | None = None
    created_at: str | None = None


# ID: d72c4f19-5869-4d07-878d-ef678fc19561
class ProposalSummary(BaseModel):
    """Proposal fields relevant to the governance chain."""

    proposal_id: str
    goal: str
    status: str
    risk: dict[str, Any] | None = None
    approval_authority: str | None = None
    approved_by: str | None = None
    approved_at: str | None = None
    execution_results: dict[str, Any] | None = None
    created_by: str | None = None
    created_at: str
    failure_reason: str | None = None


# ID: 7164f225-7fda-4582-81fa-d2f65cb5650d
class ConsequenceRecord(BaseModel):
    """Execution consequence: what the proposal actually changed."""

    pre_execution_sha: str | None = None
    post_execution_sha: str | None = None
    files_changed: list[Any] = []
    findings_resolved: list[Any] = []
    authorized_by_rules: list[Any] = []
    recorded_at: str


# ID: 1782750c-371c-441f-8862-c42ff4ced4fe
class GovernanceChainResponse(BaseModel):
    """GET /v1/proposals/{id}/chain and /v1/findings/{id}/chain response.

    Traces a finding from detection through approval, execution, and file
    changes. consequence is None when the proposal has not yet been executed.
    """

    proposal: ProposalSummary
    findings: list[FindingEvidence] = []
    consequence: ConsequenceRecord | None = None


# ── Proposals ─────────────────────────────────────────────────────────────────


# ID: a3555752-a120-4726-b02f-aeb213033785
class ProposalActionItem(BaseModel):
    """Single action entry in a ProposalResponse."""

    action_id: str | None = None
    flow_id: str | None = None
    parameters: dict[str, Any] = {}
    order: int = 0


# ID: ed8dd1a6-2970-4a3c-8ed7-2c86f040cb6c
class ProposalResponse(BaseModel):
    """GET /v1/proposals/{id} response shape (Proposal.to_dict() surface)."""

    proposal_id: str
    goal: str
    actions: list[ProposalActionItem]
    scope: dict[str, Any]
    risk: dict[str, Any] | None = None
    status: str
    created_at: str
    created_by: str | None = None
    validation_checks: Any = None
    validation_results: Any = None
    execution_started_at: str | None = None
    execution_completed_at: str | None = None
    execution_results: Any = None
    constitutional_constraints: Any = None
    approval_required: bool = False
    approved_by: str | None = None
    approved_at: str | None = None
    approval_authority: str | None = None
    failure_reason: str | None = None
    # Set when the change can no longer run, with what to do next (#1648).
    notice: str | None = None
    # Why the planner chose this plan, for a proposal made from a goal (#905).
    planner_reasons: list[dict[str, Any]] = []


# ── Lane (Assisted Remediation) ───────────────────────────────────────────────


# ID: e122f23a-e4b2-44e1-8860-5359d6c887b4
class LaneBundleRule(BaseModel):
    """Rule metadata within a lane finding bundle (ADR-109 #653)."""

    id: str | None = None
    rationale: str | None = None
    in_registry: bool = False


# ID: 87a590ef-ad76-4c50-b442-efb99cbb7cc9
class LaneBundle(BaseModel):
    """Context bundle attached to a delegated finding (ADR-109 #653)."""

    rule: LaneBundleRule
    remediation: dict[str, Any] | None = None


# ID: 6a2f8d13-94be-4c07-a5d8-e3b01c7f6924
class LaneCouldNotSolve(BaseModel):
    """What CORE tried on a finding before its tries ran out, and why it fails."""

    attempts: int | None = None
    tried: list[str]
    reason: str


# ID: df6cb07b-19dd-4013-9b5c-dae1ca48e1aa
class LaneFindingItem(BaseModel):
    """A single delegated finding from the Assisted Remediation Lane."""

    id: str
    subject: str
    payload: dict[str, Any]
    created_at: str | None = None
    could_not_solve: LaneCouldNotSolve | None = None


# ID: 4fed5e01-9d32-40d8-9a72-9838a7b1a580
class LaneFindingWithBundle(LaneFindingItem):
    """Delegated finding enriched with the ADR-109 #653 context bundle."""

    bundle: LaneBundle


# ID: 30145ff5-0d2b-4887-999a-5eb10b16ac25
class GovernorInboxItem(LaneFindingItem):
    """One subject that waits for the governor."""

    status: str
    copies: int
    for_lane: bool
    close_command: str


# ID: fac60698-1614-4e2c-8f6b-0a805f7aa13c
class LaneFindingListResponse(BaseModel):
    """GET /v1/lane response — what waits for the governor."""

    count: int
    findings: list[GovernorInboxItem]


# ID: 1b2c3d4e-5f6a-4b7c-8d9e-0f1a2b3c4d5e
class LaneClaimResponse(BaseModel):
    """POST /v1/lane/{finding_id}/claim response."""

    finding_id: str
    claimed_by: str
    status: str


# ID: 2c3d4e5f-6a7b-4c8d-9e0f-1a2b3c4d5e6f
class LaneProposeResponse(BaseModel):
    """POST /v1/lane/{finding_id}/propose response (201)."""

    proposal_id: str
    status: str
    approval_required: bool
    scope_files: list[str]


# ID: 8f81f778-03fb-4de0-8ec2-908636564bbf
class SubmitChangeResponse(BaseModel):
    """POST /v1/proposals/submit response (201): the pending proposal and the
    step-0 report shown to the approver (ADR-168 Amendment 2026-10-10)."""

    proposal_id: str
    status: str
    approval_required: bool
    scope_files: list[str]
    step_zero: dict[str, Any]
    # Set when the change's code ran under the owner's account (solo mode).
    isolation_note: str | None = None


# ── Census ────────────────────────────────────────────────────────────────────


# ID: c36d9db2-a3dd-427d-8cd8-4357abf615dd
class CensusRunResponse(BaseModel):
    """GET /v1/census/runs/{run_id} response.

    Intentionally omits `requested_by` (internal username) per #727.
    """

    run_id: str
    snapshot: bool
    baseline_name: str | None = None
    status: str
    requested_at: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    result: dict[str, Any] | None = None
    error: str | None = None


# ID: b28bad4b-0a94-4fef-921d-e183e237987f
class CensusBaselineItem(BaseModel):
    """A single named census baseline record."""

    name: str
    snapshot_file: str
    git_commit: str | None = None
    created_at: str | None = None


# ID: f82efd2c-109d-4227-ba40-fb250641ede9
class CensusBaselineCreateResponse(BaseModel):
    """POST /v1/census/baselines/{name} response."""

    baseline: CensusBaselineItem


# ID: c2cad90b-6403-4276-a6e7-ed298ecc3f7f
class CensusBaselineListResponse(BaseModel):
    """GET /v1/census/baselines response."""

    count: int
    baselines: list[CensusBaselineItem]


# ID: 6183dbb5-9c23-43f0-80f9-43d074246b2a
class CensusDiffResponse(BaseModel):
    """GET /v1/census/diff response.

    `available=False` when no snapshot or baseline exists; `diff` carries
    the CensusDiff model_dump when available.
    """

    available: bool
    error: str | None = None
    baseline: str | None = None
    diff: dict[str, Any] | None = None


# ── Governed-repository checks (consumer surface, ADR-146 amendment 2026-10-03) ─


# ID: 6f4849e4-514d-4f36-b1d1-954fcf9a98a1
class LintToolResult(BaseModel):
    """One tool's outcome inside a POST /v1/lint response."""

    returncode: int
    stdout: str
    stderr: str


# ID: e2afca6a-9158-4b96-b0f5-a9303ccf4068
class LintResponse(BaseModel):
    """POST /v1/lint response.

    `ok` is the verdict; `tools` is keyed by tool name (`black`, `ruff`) and is
    empty when `error` reports a missing tool binary.
    """

    ok: bool
    tools: dict[str, LintToolResult]
    error: str | None = None


# ID: 49ce782f-dd28-40b7-9296-ae043c446e47
class ImportViolation(BaseModel):
    """One unresolved or stale import found by POST /v1/quality/imports."""

    file: str
    line: int
    rule: str
    message: str


# ID: b26207cf-5cfe-420b-abf6-dc1c052d73b6
class QualityImportsResponse(BaseModel):
    """POST /v1/quality/imports response. `status` is `ok` or `failed`."""

    status: str
    violations: list[ImportViolation]


# ID: 08ddd3cf-9d12-4d1e-a17f-ac5b7f2db58b
class IntegrityBaselineResponse(BaseModel):
    """POST /v1/integrity/baseline response. `path` is repository-relative."""

    label: str
    path: str
    files_hashed: int


# ID: 204ae775-20ac-4e69-9eae-81e9ba7f132e
class IntegrityVerifyResponse(BaseModel):
    """POST /v1/integrity/verify response."""

    label: str
    ok: bool
    errors: list[str]
    checked_at: str | None = None


# ID: 017c06a1-e7a5-4ce9-b06f-246d260212f4
class IntegrateResponse(BaseModel):
    """POST /v1/integrate success response (a failed workflow returns 502)."""

    ok: bool
    message: str | None = None
    error: str | None = None
    exit_code: int


# ── Orders ────────────────────────────────────────────────────────────────────


# ID: 01f9694d-c67c-4c3a-8f97-3d1423eca8c2
class OrderCost(BaseModel):
    """What the order's AI calls cost. With `unpriced` above 0 the sum is incomplete."""

    usd: float | None = None
    calls: int | None = None
    unpriced: int | None = None


# ID: a6e05410-469d-48fa-ba89-a9dc2938181a
class OrderSummary(BaseModel):
    """One order in the list. `notes` says why a field is empty."""

    run_id: str
    order: str | None = None
    started_at: str | None = None
    state: str
    ai_cost: OrderCost | None = None
    proposal_id: str | None = None
    notes: dict[str, str] = {}


# ID: cafe0c80-a27a-4d39-a6c9-d6c4bcbcd448
class OrderListResponse(BaseModel):
    """GET /v1/orders response, newest first."""

    count: int
    orders: list[OrderSummary]


# ID: 381d9dff-0c6e-4305-9937-da873bce8359
class StoryPart[T](BaseModel):
    """One part of an order's story.

    `reason` says why `value` is null. `notes` has, by field, why a field of
    `value` is empty or how to read it.
    """

    status: Literal["recorded", "not yet", "did not happen", "not recorded"]
    reason: str | None = None
    value: T | None = None
    notes: dict[str, str] = {}


# ID: b40a9d52-1091-42e5-84c5-a9805cac8f45
class OrderAsked(BaseModel):
    """The order, word for word, and when it started."""

    order: str | None = None
    started_at: str | None = None


# ID: 0be6fde6-bf90-4905-84b8-9868d5bec263
class OrderAdviceGiven(BaseModel):
    """The advice before the order was planned. CORE looked up the facts; the
    answer is an AI's opinion.
    """

    facts: list[str] = []
    outcome: str | None = None
    answer: str | None = None
    model: str | None = None
    cost_usd: float | None = None


# ID: 85c4a238-10da-4a99-88c5-3753fde9920e
class OrderGovernorAnswer(BaseModel):
    """`answer` is `go`, `no` or `no answer`."""

    answer: str | None = None
    answered_at: str | None = None
    detail: str | None = None


# ID: a3f1de3c-7546-4733-b6e0-add5d50a1590
class OrderDecision(BaseModel):
    """One decision of the planner, as recorded."""

    index: int | None = None
    recorded_at: str | None = None
    record: dict[str, Any] = {}


# ID: 9fbd1d21-089a-4cf5-887c-b674674df819
class OrderPlan(BaseModel):
    """The planner's decisions, in order."""

    decisions: list[OrderDecision] = []


# ID: a2cfab08-a3fb-4390-b27f-c6fd2c8525a5
class OrderIndependentTest(BaseModel):
    """The test another AI wrote before the code. `not_met` has the sentences of
    the test that the change did not meet.
    """

    path: str | None = None
    written_by: str | None = None
    tries: int
    not_met: list[str] = []


# ID: a27b1faa-287e-4b25-b150-b463fda4b1f7
class OrderResultResponse(BaseModel):
    """How CORE's own work on the order ended."""

    ok: bool | None = None
    reason: str | None = None
    detail: str | None = None
    files: list[str] = []
    checks: dict[str, bool] = {}
    drafts: str | None = None
    code_written_by: list[str] = []


# ID: 8b46b1f3-ee58-4636-9692-53d849b7be04
class OrderProposal(BaseModel):
    """The proposal that carries the change."""

    proposal_id: str
    status: str
    approved_by: str | None = None
    approved_at: str | None = None
    failure_reason: str | None = None


# ID: a32f9924-5572-4c09-a59a-991e76a07539
class OrderCommit(BaseModel):
    """CORE's commit of the approved change."""

    sha: str
    files_changed: list[str] = []
    recorded_at: str | None = None


# ID: 9548d444-fb11-4392-9eb1-529061bc08df
class OrderInRelease(BaseModel):
    """Whether the commit is in the running release. `no` means only that."""

    answer: Literal["yes", "no", "unknown"]
    release_commit: str | None = None
    reason: str


# ID: a376a76f-63f2-4477-8a37-500e0709cfe8
class NotRecorded(BaseModel):
    """Something CORE does not record, or not for this order."""

    what: str
    why: str


# ID: 0f7b38cb-ff18-4d5d-bb5d-93d19b05502b
class OrderStoryResponse(BaseModel):
    """GET /v1/orders/{run_id} response: one order from request to release."""

    run_id: str
    state: str
    asked: StoryPart[OrderAsked]
    advice: StoryPart[OrderAdviceGiven]
    governor_answer: StoryPart[OrderGovernorAnswer]
    plan: StoryPart[OrderPlan]
    independent_test: StoryPart[OrderIndependentTest]
    result: StoryPart[OrderResultResponse]
    ai_cost: StoryPart[OrderCost]
    proposal: StoryPart[OrderProposal]
    commit: StoryPart[OrderCommit]
    in_running_release: StoryPart[OrderInRelease]
    not_recorded: list[NotRecorded]


# ── What waits for the governor ───────────────────────────────────────────────


# ID: 050ead2c-6c9e-4116-816e-fb50544e6144
class WaitingAct(BaseModel):
    """How to act on an item: a command to paste in the governor's account, or a
    link. `reason` says why there is neither."""

    command: str | None = None
    link: str | None = None
    reason: str | None = None


# ID: e242d80d-204a-4720-9f98-8e5dff071b64
class WaitingItemBase(BaseModel):
    """What every item has. `since_reason` says why `since` is null."""

    id: str
    title: str
    since: str | None = None
    since_reason: str | None = None
    act: WaitingAct


# ID: a84e3a01-e5d3-4ab5-b654-5e8020ca661e
class WaitingFindingDetails(BaseModel):
    """`copies` is the number of rows of the subject; the command closes them all."""

    subject: str
    status: str
    copies: int
    for_lane: bool


# ID: 5c9c7e3e-6a13-45de-9d35-b38ec17cacad
class WaitingFinding(WaitingItemBase):
    """A finding in the inbox (GET /v1/lane has all of it)."""

    kind: Literal["finding"]
    details: WaitingFindingDetails


# ID: 3358d96a-a734-4c3b-bf21-ce21460e4258
class WaitingProposalDetails(BaseModel):
    """What the proposal wants to do. GET /v1/proposals has all of it."""

    goal: str
    created_by: str | None = None
    risk: str | None = None
    files: list[str] = []


# ID: 68f71600-c37c-4180-a030-e735621b38a2
class WaitingProposal(WaitingItemBase):
    """A proposal to approve. `since` is when it was made. The command needs a
    terminal: it shows the proposal and asks for its short id."""

    kind: Literal["proposal"]
    details: WaitingProposalDetails


# ID: 194c70c3-6e97-47fe-8947-0694aa8bf430
class WaitingOrderDetails(BaseModel):
    """`certain` is false when CORE cannot tell whether the order still waits."""

    order: str | None = None
    certain: bool


# ID: 7ce5a9a2-f1a1-4da3-82b2-4a3fcaeedd68
class WaitingOrder(WaitingItemBase):
    """An order that asked for go or no. One that stopped a few minutes ago can
    still be listed."""

    kind: Literal["order"]
    details: WaitingOrderDetails


# ID: 32c4de5b-9e16-452c-9178-0b13cb666d54
class WaitingPromotionDetails(BaseModel):
    """The commit that would go live."""

    commit: str


# ID: 2b880e8d-0921-4dd3-b835-c7f228468f3f
class WaitingPromotion(WaitingItemBase):
    """A promotion to approve on GitHub. It can stay listed for up to 5 minutes
    after the approval. One that was closed without a merge stays listed as long
    as its branch exists."""

    kind: Literal["promotion"]
    details: WaitingPromotionDetails


# ID: a4f5db78-fec7-424b-a267-6d1f65c87487
class WaitingCounts(BaseModel):
    """How many items of each kind. 0 for a source that could not be read."""

    finding: int
    proposal: int
    order: int
    promotion: int


# ID: 639f3d41-a562-43bf-8f0a-227849ab03d5
class WaitingSource(BaseModel):
    """Whether one kind could be read. `reason` says why not, or why this
    installation has nothing to read."""

    kind: Literal["finding", "proposal", "order", "promotion"]
    readable: bool
    reason: str | None = None


# ID: 42b4699c-55ae-44ff-9b95-d986e2b06888
class WaitingElsewhere(BaseModel):
    """Something that also waits for the governor and is not in the list."""

    what: str
    where: str


# ID: e57aec68-75b2-4f4a-95f6-0c3aa57d2273
class WaitingListResponse(BaseModel):
    """GET /v1/waiting response. With `complete` false, a source could not be
    read and more can wait than the list shows."""

    count: int
    counts: WaitingCounts
    complete: bool
    sources: list[WaitingSource]
    not_included: list[WaitingElsewhere]
    items: list[
        Annotated[
            WaitingFinding | WaitingProposal | WaitingOrder | WaitingPromotion,
            Field(discriminator="kind"),
        ]
    ]
