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


from unittest.mock import MagicMock, patch

from shared.infrastructure.intent.external_run_egress import configured_endpoints


# ID: c0939633-d9aa-4344-849b-cdaeb0274ed3
def test_configured_endpoints():
    seed_resources = [
        {"name": "zeta", "api_url": "https://zeta.example.com"},
        {"name": "alpha", "api_url": "https://alpha.example.com"},
    ]

    created = []

    # ID: 4131d1c7-e7fe-4b40-b6ff-dd185e5513e4
    def fake_endpoint_from_url(kind, name, url, *, source):
        endpoint = MagicMock()
        endpoint.kind = kind
        endpoint.name = name
        endpoint.url = url
        endpoint.source = source
        created.append(endpoint)
        return endpoint

    with patch(
        "shared.infrastructure.intent.external_run_egress.endpoint_from_url",
        side_effect=fake_endpoint_from_url,
    ) as mock_from_url:
        endpoints = configured_endpoints(
            seed_resources,
            database_url="postgres://user:pass@localhost/db",
            qdrant_url="http://localhost:6333",
        )

    assert len(endpoints) == 4
    for returned, expected in zip(endpoints, created):
        assert returned is expected

    # Seed resources are sorted by name before endpoint construction.
    assert [e.name for e in created[:2]] == ["alpha", "zeta"]
    assert created[0].kind == "llm_resource"
    assert created[0].url == "https://alpha.example.com"
    assert created[0].source == "seed:llm_resources/alpha.yaml::api_url"

    assert created[2].kind == "database"
    assert created[2].name == "DATABASE_URL"
    assert created[2].url == "postgres://user:pass@localhost/db"
    assert created[2].source == "env"

    assert created[3].kind == "vector_store"
    assert created[3].name == "QDRANT_URL"
    assert created[3].url == "http://localhost:6333"
    assert created[3].source == "env"

    assert mock_from_url.call_count == 4


from shared.infrastructure.intent.external_run_egress import is_allowed


# ID: 48ab3a6c-6edf-4618-9baf-26493239e38c
def test_is_allowed():
    # An unbound endpoint reaches nothing and is always allowed
    unbound = MagicMock()
    unbound.unbound = True
    assert is_allowed(unbound, ()) is True

    # Bound endpoint matching a host-only allowed entry
    bound = MagicMock()
    bound.unbound = False
    bound.host = "example.com"
    bound.port = 443

    assert is_allowed(bound, ("example.com",)) is True

    # Bound endpoint matching a host:port allowed entry
    assert is_allowed(bound, ("example.com:443",)) is True

    # Bound endpoint with a non-matching port is rejected
    assert is_allowed(bound, ("example.com:80",)) is False

    # Bound endpoint with a non-matching host is rejected
    assert is_allowed(bound, ("other.com",)) is False


from shared.infrastructure.intent.external_run_egress import rejected_endpoints


# ID: 916276ba-45f7-4e32-afdb-6459960908af
def test_rejected_endpoints():
    allowed = ("api.example.com", "cdn.example.com")
    allowed_ep = MagicMock(name="allowed")
    rejected_ep = MagicMock(name="rejected")
    another_rejected = MagicMock(name="another_rejected")

    with patch(
        "shared.infrastructure.intent.external_run_egress.is_allowed",
        side_effect=[True, False, False],
    ):
        result = rejected_endpoints(
            [allowed_ep, rejected_ep, another_rejected], allowed
        )

    assert result == [rejected_ep, another_rejected]


from dataclasses import asdict, dataclass


# ID: 24475ed9-b515-4ae8-8a15-ad0ea2fd4709
def test_Endpoint_to_payload():
    @dataclass
    # ID: 4bc1fbc2-c367-4f25-aff7-cbda533061b7
    class FakeEndpoint:
        name: str = "net"
        url: str = "http://example.com"
        unbound: bool = False

        # ID: 296e6637-0a77-4c63-a10a-3589e685f905
        def to_payload(self) -> dict:
            payload = asdict(self)
            payload["status"] = "unbound" if self.unbound else "configured"
            return payload

    e = FakeEndpoint(name="net", url="http://example.com", unbound=False)
    payload = e.to_payload()
    assert payload == {
        "name": "net",
        "url": "http://example.com",
        "unbound": False,
        "status": "configured",
    }

    e2 = FakeEndpoint(name="net", url="http://example.com", unbound=True)
    payload2 = e2.to_payload()
    assert payload2["status"] == "unbound"
