from __future__ import annotations

from shared.infrastructure.intent.external_run_egress import Endpoint


# ID: ee986c84-45d8-4875-810a-cfb7ad7908ce
def test_Endpoint():
    endpoint = Endpoint(
        role="database",
        name="DATABASE_URL",
        scheme="postgresql",
        host="db.example.com",
        port=5432,
        source="env",
    )

    assert endpoint.unbound is False

    payload = endpoint.to_payload()
    assert payload["status"] == "configured"
    assert payload["role"] == "database"
    assert payload["name"] == "DATABASE_URL"
    assert payload["host"] == "db.example.com"
    assert payload["port"] == 5432


# ID: e2d4fa8b-322b-41dc-aeab-8daafbd83166
def test_Endpoint_unbound():
    endpoint = Endpoint(
        role="egress",
        name="test",
        scheme="https",
        host=None,
        port=443,
        source="test_source",
    )
    assert endpoint.host is None
    assert endpoint.unbound is True


from shared.infrastructure.intent.external_run_egress import endpoint_from_url


# ID: bb251416-8da7-4ecd-b824-15fa71d213ab
def test_endpoint_from_url():
    endpoint = endpoint_from_url(
        "egress",
        "primary",
        "https://user:secret@Example.COM:8443/api/v1?token=abc",
        source="config",
    )

    assert "egress" in repr(endpoint)
    assert "primary" in repr(endpoint)
    assert "https" in repr(endpoint)
    assert "example.com" in repr(endpoint)
    assert "8443" in repr(endpoint)
    assert "config" in repr(endpoint)
