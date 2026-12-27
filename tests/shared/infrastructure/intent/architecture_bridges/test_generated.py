from __future__ import annotations

from shared.infrastructure.intent.architecture_bridges import BridgeDeclaration


# ID: d98023ff-6625-4064-86e3-20bc16b48e85
def test_BridgeDeclaration():
    raw = {
        "id": "bridge-001",
        "title": "Order to Payment Bridge",
        "description": "  Bridges orders to payments.  ",
        "bridge_class": "event",
        "bridge_layer": "application",
        "source": {
            "layer": "domain",
            "context": "  ordering  ",
            "consuming_types": ["Order", "OrderLine"],
        },
        "sink": {
            "target": "PaymentService",
            "layer": "infrastructure",
            "via": "event_bus",
        },
        "attribution": {
            "mechanism": "header",
            "field": "x-correlation-id",
            "note": "  Propagated via message headers.  ",
        },
        "authority_adrs": ["ADR-001", "ADR-133"],
    }

    decl = BridgeDeclaration.from_dict(raw)

    assert isinstance(decl, BridgeDeclaration)
    assert decl.id == "bridge-001"
    assert decl.title == "Order to Payment Bridge"
    assert decl.description == "Bridges orders to payments."
    assert decl.bridge_class == "event"
    assert decl.bridge_layer == "application"
    assert decl.source_layer == "domain"
    assert decl.source_context == "ordering"
    assert decl.consuming_types == ["Order", "OrderLine"]
    assert decl.sink_target == "PaymentService"
    assert decl.sink_layer == "infrastructure"
    assert decl.sink_via == "event_bus"
    assert decl.attribution_mechanism == "header"
    assert decl.attribution_field == "x-correlation-id"
    assert decl.attribution_note == "Propagated via message headers."
    assert decl.authority_adrs == ["ADR-001", "ADR-133"]


# ID: c4781baf-a93d-4d9c-8b63-e225d21cfe8d
def test_BridgeDeclaration_from_dict():
    raw = {
        "id": "bridge-001",
        "title": "Billing to Ledger",
        "description": "  Syncs billing records into ledger  ",
        "bridge_class": "consumption",
        "bridge_layer": "service",
        "source": {
            "layer": "domain",
            "context": "  billing  ",
            "consuming_types": ["Invoice", "Payment"],
        },
        "sink": {
            "target": "ledger_service",
            "layer": "infrastructure",
            "via": "event_bus",
        },
        "attribution": {
            "mechanism": "decorator",
            "field": "attribution_id",
            "note": "  attributed via decorator  ",
        },
        "authority_adrs": ["ADR-001", "ADR-002"],
    }

    result = BridgeDeclaration.from_dict(raw)

    assert result.id == "bridge-001"
    assert result.title == "Billing to Ledger"
    assert result.description == "Syncs billing records into ledger"
    assert result.bridge_class == "consumption"
    assert result.bridge_layer == "service"
    assert result.source_layer == "domain"
    assert result.source_context == "billing"
    assert result.consuming_types == ["Invoice", "Payment"]
    assert result.sink_target == "ledger_service"
    assert result.sink_layer == "infrastructure"
    assert result.sink_via == "event_bus"
    assert result.attribution_mechanism == "decorator"
    assert result.attribution_field == "attribution_id"
    assert result.attribution_note == "attributed via decorator"
    assert result.authority_adrs == ["ADR-001", "ADR-002"]


from unittest.mock import MagicMock, patch

from shared.infrastructure.intent.architecture_bridges import load_bridges


# ID: aac484d3-0868-4111-bb30-fc175581f9d6
def test_load_bridges():
    bridge_doc = {
        "kind": "architecture_bridge",
        "from": "src/a",
        "to": "src/b",
    }
    parsed_bridge = MagicMock(name="BridgeDeclaration")

    mock_repo = MagicMock()
    mock_repo.iter_documents.return_value = [
        (None, bridge_doc),
        (None, {"kind": "other"}),
        (None, "not-a-dict"),
    ]

    with (
        patch(
            "shared.infrastructure.intent.intent_repository.get_intent_repository",
            return_value=mock_repo,
        ),
        patch(
            "shared.infrastructure.intent.architecture_bridges.BridgeDeclaration.from_dict",
            return_value=parsed_bridge,
        ) as mock_from_dict,
    ):
        result = load_bridges()

    mock_repo.iter_documents.assert_called_once_with(skip_components={"META"})
    mock_from_dict.assert_called_once_with(bridge_doc)
    assert result == [parsed_bridge]


from shared.infrastructure.intent.architecture_bridges import bridges_consuming


# ID: f05ba6af-b236-46a7-a89e-d9b0ab75c96a
def test_bridges_consuming():
    class _Bridge:
        def __init__(self, name, consuming_types):
            self.name = name
            self.consuming_types = consuming_types

    b1 = _Bridge("bridge_a", ["Order", "Invoice"])
    b2 = _Bridge("bridge_b", ["Invoice"])
    b3 = _Bridge("bridge_c", ["Customer"])

    with patch(
        "shared.infrastructure.intent.architecture_bridges.load_bridges",
        return_value=[b1, b2, b3],
    ):
        result = bridges_consuming("Invoice")

    assert result == [b1, b2]
