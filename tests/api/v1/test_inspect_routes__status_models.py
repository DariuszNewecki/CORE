# tests/api/v1/test_inspect_routes__status_models.py

"""GET /v1/status/models forwards to get_role_models and returns its payload."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from api.v1.inspect_routes import status_models


# ID: 05048ac8-4dfb-4444-afbb-2427f55b4fd4
async def test_status_models_delegates_to_facade() -> None:
    session = MagicMock()
    with patch(
        "api.v1.inspect_routes.get_role_models",
        new=AsyncMock(return_value={"operating_mode": "hybrid", "roles": []}),
    ) as facade:
        out = await status_models(session=session)
    facade.assert_awaited_once_with(session)
    assert out == {"operating_mode": "hybrid", "roles": []}
