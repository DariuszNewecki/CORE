from __future__ import annotations


# ID: 2def5b8e-af04-49be-b2a9-6361fed624e2
def test_LlmResource():
    from shared.infrastructure.database.models.operations import LlmResource

    resource = LlmResource(
        name="local-llama",
        env_prefix="LLAMA_",
        provided_capabilities=["chat", "embedding"],
        performance_metadata={"latency_ms": 120},
        is_available=True,
        model_name="llama-3",
        api_url="http://localhost:8000",
        locality="local",
        max_concurrent=4,
        rate_limit_seconds=0,
        retry_attempts=2,
        retry_backoff_seconds=5,
        health_status="unknown",
    )

    assert resource.name == "local-llama"
    assert resource.env_prefix == "LLAMA_"
    assert resource.provided_capabilities == ["chat", "embedding"]
    assert resource.performance_metadata == {"latency_ms": 120}
    assert resource.is_available is True
    assert resource.model_name == "llama-3"
    assert resource.api_url == "http://localhost:8000"
    assert resource.locality == "local"
    assert resource.max_concurrent == 4
    assert resource.rate_limit_seconds == 0
    assert resource.retry_attempts == 2
    assert resource.retry_backoff_seconds == 5
    assert resource.health_status == "unknown"
    assert LlmResource.__tablename__ == "llm_resources"
    assert LlmResource.__table_args__ == ({"schema": "core"},)
