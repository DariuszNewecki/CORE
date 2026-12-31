# src/shared/exceptions.py
"""Exception hierarchy for CORE system."""

from __future__ import annotations


# ID: bbaf6baf-a332-4856-b43f-bac7b47639cc
class CoreException(Exception):
    """Base exception for all CORE errors."""

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


# ID: 4559c2ae-7e47-4c6c-9774-594c3f398105
class CoreError(CoreException):
    """
    Base exception for CORE operational errors with exit code support.

    Extends CoreException to add exit_code handling for CLI operations.
    All service-level exceptions should inherit from this class.

    Attributes:
        exit_code: Exit code for CLI operations (default: 1)

    Examples:
        >>> class MyServiceError(CoreError):
        ...     '''Custom error for my service.'''
        ...     pass
        >>> raise MyServiceError("Operation failed", exit_code=2)
    """

    def __init__(self, message: str, *, exit_code: int = 1):
        """
        Initialize CORE error with message and exit code.

        Args:
            message: Human-readable error description
            exit_code: Exit code for CLI operations (default: 1)
        """
        super().__init__(message)
        self.exit_code = exit_code


# ID: 129702f0-59e1-4fbe-b678-6573d871b0ba
class SecretsError(CoreException):
    """Base exception for secrets management errors."""

    pass


# ID: 19715775-1605-4127-be9f-1bb2c9e50572
class SecretNotFoundError(SecretsError):
    """Requested secret does not exist."""

    def __init__(self, key: str):
        super().__init__(f"Secret not found: {key}")
        self.key = key


# ID: 7e3c1a8f-4d92-4b6a-9c5d-1f8b2e6a3d04
class GovernanceInstrumentError(CoreException):
    """
    Raised when a governance instrument (e.g. the vocabulary projection)
    is in BROKEN state and execution must halt rather than proceed without
    it. Per ADR-023 D4, callers should treat this as a controlled stop —
    re-queue or mark work as blocked, not failed.
    """

    def __init__(self, instrument: str, reason: str):
        super().__init__(f"Governance instrument '{instrument}' is degraded: {reason}")
        self.instrument = instrument
        self.reason = reason


# ID: 8a3c5d2e-1b4f-4e92-9d8c-7f6a5b4c3d2e
class ProviderQuotaExhausted(CoreException):
    """
    Raised when every LLM resource in a fallback chain has been
    disqualified — either by an HTTP quota/billing status (402, 429) or
    by a provisioning failure (missing config in the database) — and no
    further fallback is available.

    Distinct from a generic LLM failure: callers may treat this as a
    governor-attention condition (refill credits, fix resource config,
    or unassign a broken role) rather than as a transient error to
    retry.

    ``tried_resources`` carries one ``(resource_name, reason)`` tuple
    per attempt. ``reason`` is a short string tag: ``"402"`` / ``"429"``
    for HTTP statuses, ``"provisioning_error"`` for resources whose
    client could not be built (typically missing ``api_url`` /
    ``model_name`` in ``runtime_settings``).
    """

    def __init__(self, tried_resources: list[tuple[str, str]]):
        self.tried_resources = tried_resources
        summary = ", ".join(f"{name}={reason}" for name, reason in tried_resources)
        super().__init__(f"All LLM resources exhausted: {summary}")


# ID: 4346c742-97a6-45b8-8e65-05425616c1fc
class PromptTooLongError(CoreException):
    """
    A prompt and its answer do not fit the model's window (#1762).

    Raised before the call: some servers cut a prompt that is too long, without
    an error, and the model then answers what is left of it. Not a transient
    error: the same prompt fails again.
    """

    def __init__(self, model: str, needed: int, window: int):
        self.model, self.needed, self.window = model, needed, window
        super().__init__(
            f"the prompt does not fit the model: with room for the answer it needs "
            f"about {needed} tokens, {model} has {window}. Use a model with a "
            f"window of at least {needed} tokens (core-admin llm-resources setup "
            f"--write --chat-model <model>); nothing was sent"
        )


# ID: 7f7b8042-73a7-4498-82a5-22c33fa51cf0
class RepositoryBoundaryViolationError(CoreError, ValueError):
    """An execution-time filesystem write resolved outside the bound repository root.

    Raised by ``FileHandler._resolve_repo_path`` -- the single write chokepoint
    (ADR-097 D2) -- before any mutation, for every path that does not resolve
    within ``bound_root``. Governed by
    ``architecture.execution_write.repository_containment`` (passive_gate,
    attestation class A: the refusal IS the enforcement, attested to this
    deterministic mechanism rather than to an audit engine).

    Subclasses ``ValueError`` so every existing ``except ValueError`` around a
    FileHandler write keeps working unchanged; callers that want structured
    evidence (the ADR-159 I-5 probe) read ``rule_id``, ``attempted_path`` and
    ``bound_root`` or take ``to_payload()``.
    """

    rule_id: str = "architecture.execution_write.repository_containment"

    def __init__(self, attempted_path: str, bound_root: str):
        self.attempted_path = attempted_path
        self.bound_root = bound_root
        super().__init__(
            f"Attempted to escape repository boundary: {attempted_path} "
            f"(bound root: {bound_root})"
        )

    # ID: 377bf03e-180f-47f5-9182-97e6e9f83c36
    def to_payload(self) -> dict[str, str]:
        """Structured refusal evidence for records and probes."""
        return {
            "rule_id": self.rule_id,
            "attempted_path": self.attempted_path,
            "bound_root": self.bound_root,
            "message": self.message,
        }


# ID: 260ad411-a013-4ad7-b1bb-53c380a4aa2c
class MetadataProofViolationError(CoreError, ValueError):
    """A metadata-only action tried to write more than metadata.

    Raised by FileHandler before the write lands when the running action
    declares ``ActionImpact.WRITE_METADATA`` and the new content of a ``.py``
    file fails ``verify_metadata_only_diff`` against its current content.
    Governed by metadata.semantic_preservation, or
    metadata.operations.comment_length_limit when only comment length failed.
    Subclasses ``ValueError`` like RepositoryBoundaryViolationError.
    """

    def __init__(self, action_id: str, rel_path: str, violations: list[str]):
        self.action_id = action_id
        self.rel_path = rel_path
        self.violations = violations
        self.rule_id = (
            "metadata.operations.comment_length_limit"
            if all(v.startswith("Line ") for v in violations)
            else "metadata.semantic_preservation"
        )
        super().__init__(
            f"Metadata-only action {action_id} refused writing {rel_path}: "
            + "; ".join(violations)
        )

    # ID: 89db5086-b903-4856-b773-4aed31fea6f4
    def to_payload(self) -> dict[str, object]:
        """Structured refusal evidence for records and probes."""
        return {
            "rule_id": self.rule_id,
            "action_id": self.action_id,
            "path": self.rel_path,
            "violations": self.violations,
        }


# ID: 086a57e8-73e1-4399-b501-bff686eaf915
class NoLLMConfiguredError(CoreException, RuntimeError):
    """The Mind holds no LLM configuration at all: no cognitive roles and no resources.

    This is the documented state of a fresh install that runs without an LLM
    (the no-key demo path), not a fault. Raised instead of the generic
    "No resource found for role" so callers can say so in one honest line
    rather than logging an ERROR on a healthy install (#915). A ``RuntimeError``
    subclass, so existing ``except RuntimeError`` / ``except Exception``
    handlers are unaffected. A role missing from a Mind that *does* have
    roles or resources is a real misconfiguration and is not this error.
    """

    def __init__(self, role_name: str):
        self.role_name = role_name
        super().__init__(
            f"No LLM configured (no cognitive roles or resources in the Mind); "
            f"role '{role_name}' has no resource. Set one up with: "
            f"core-admin llm-resources setup --write"
        )
