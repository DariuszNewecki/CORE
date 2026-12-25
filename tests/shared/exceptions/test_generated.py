from __future__ import annotations


# ID: 55da1f69-b1aa-414d-beba-e7c18ec61d7a
def test_CoreException():
    from shared.exceptions import CoreException

    exc = CoreException("something went wrong")

    assert exc.message == "something went wrong"
    assert str(exc) == "something went wrong"
    assert isinstance(exc, Exception)


from shared.exceptions import CoreError


# ID: e0dcb3ee-0058-44d8-ae51-fc2876b28c5f
def test_CoreError():
    error = CoreError("Operation failed", exit_code=2)
    assert isinstance(error, CoreError)
    assert str(error) == "Operation failed"
    assert error.exit_code == 2

    default_error = CoreError("Default error")
    assert default_error.exit_code == 1
    assert str(default_error) == "Default error"


from shared.exceptions import SecretsError


# ID: 399034d6-6fbb-4269-8c43-f972d5426398
def test_SecretsError():
    exc = SecretsError("secret not found")
    assert isinstance(exc, SecretsError)
    assert isinstance(exc, Exception)
    assert "secret not found" in str(exc)


from shared.exceptions import SecretNotFoundError


# ID: f35fff68-840f-4727-81c2-7fdaa6d0b8a0
def test_SecretNotFoundError():
    err = SecretNotFoundError("db_password")

    assert err.key == "db_password"
    assert "db_password" in str(err)
    assert str(err) == "Secret not found: db_password"
    assert isinstance(err, Exception)


from shared.exceptions import GovernanceInstrumentError


# ID: 17ac3946-6115-441a-9cd6-e96cc157163b
def test_GovernanceInstrumentError():
    err = GovernanceInstrumentError(
        instrument="vocabulary_projection", reason="BROKEN state"
    )

    assert err.instrument == "vocabulary_projection"
    assert err.reason == "BROKEN state"
    assert (
        str(err)
        == "Governance instrument 'vocabulary_projection' is degraded: BROKEN state"
    )
    assert isinstance(err, Exception)


from shared.exceptions import ProviderQuotaExhausted


# ID: f9e55a81-f84f-4b3e-a670-69313904b5b6
def test_ProviderQuotaExhausted():
    tried = [("resource_a", "429"), ("resource_b", "provisioning_error")]

    exc = ProviderQuotaExhausted(tried)

    assert exc.tried_resources == tried
    message = str(exc)
    assert "All LLM resources exhausted:" in message
    assert "resource_a=429" in message
    assert "resource_b=provisioning_error" in message


from shared.exceptions import RepositoryBoundaryViolationError


# ID: 0caff6ba-9aa6-404b-a139-79f4cff7a8b8
def test_RepositoryBoundaryViolationError():
    attempted = "/tmp/outside/evil.txt"
    root = "/repo"

    err = RepositoryBoundaryViolationError(attempted_path=attempted, bound_root=root)

    assert isinstance(err, ValueError)
    assert err.attempted_path == attempted
    assert err.bound_root == root
    assert err.rule_id == "architecture.execution_write.repository_containment"
    assert attempted in err.message
    assert root in err.message

    payload = err.to_payload()
    assert payload == {
        "rule_id": "architecture.execution_write.repository_containment",
        "attempted_path": attempted,
        "bound_root": root,
        "message": err.message,
    }


# ID: 4a04aa1f-b28a-4061-b068-de5fa70eb06b
def test_RepositoryBoundaryViolationError_to_payload():
    error = RepositoryBoundaryViolationError(
        attempted_path="/repo/../secret.txt",
        bound_root="/repo",
    )

    payload = error.to_payload()

    assert payload == {
        "rule_id": error.rule_id,
        "attempted_path": "/repo/../secret.txt",
        "bound_root": "/repo",
        "message": error.message,
    }


from shared.exceptions import MetadataProofViolationError


# ID: 6baa3357-092c-40ca-bb50-787ecd8f568a
def test_MetadataProofViolationError():
    err = MetadataProofViolationError(
        action_id="act-123",
        rel_path="src/shared/foo.py",
        violations=["Function foo changed body"],
    )

    assert err.action_id == "act-123"
    assert err.rel_path == "src/shared/foo.py"
    assert err.violations == ["Function foo changed body"]
    assert err.rule_id == "metadata.semantic_preservation"
    assert "act-123" in str(err)
    assert "src/shared/foo.py" in str(err)
    assert isinstance(err, ValueError)

    payload = err.to_payload()
    assert payload == {
        "rule_id": "metadata.semantic_preservation",
        "action_id": "act-123",
        "path": "src/shared/foo.py",
        "violations": ["Function foo changed body"],
    }


# ID: eda11395-db49-41f5-a107-c32a43d1a1e2
def test_MetadataProofViolationError_to_payload():
    error = MetadataProofViolationError(
        action_id="act-123",
        rel_path="docs/readme.md",
        violations=["Line 1 exceeds 80 chars", "Line 2 exceeds 80 chars"],
    )

    payload = error.to_payload()

    assert payload == {
        "rule_id": "metadata.operations.comment_length_limit",
        "action_id": "act-123",
        "path": "docs/readme.md",
        "violations": ["Line 1 exceeds 80 chars", "Line 2 exceeds 80 chars"],
    }
    assert isinstance(payload["violations"], list)


from shared.exceptions import NoLLMConfiguredError


# ID: 245194b1-07d7-41ee-823a-d74e842a4d3a
def test_NoLLMConfiguredError():
    err = NoLLMConfiguredError("reasoner")
    assert err.role_name == "reasoner"
    assert "No LLM configured" in str(err)
    assert "reasoner" in str(err)
    assert "core-admin llm-resources setup --write" in str(err)
    assert isinstance(err, RuntimeError)
