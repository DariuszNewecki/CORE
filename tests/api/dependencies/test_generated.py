from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from api.dependencies import get_thesis_latest


@pytest.mark.asyncio
# ID: 96cd2f8a-6712-4ba5-8a8b-9d4211d8bf61
async def test_get_thesis_latest():
    records = [{"report": "a"}, {"report": "b"}]
    mock_daily_records = AsyncMock(return_value=records)
    with patch(
        "body.services.thesis.record.daily_records",
        new=mock_daily_records,
    ):
        result = await get_thesis_latest()

    mock_daily_records.assert_awaited_once()
    assert result == {"report": "b"}


from unittest.mock import MagicMock

import pytest


@pytest.mark.asyncio
# ID: 2e83dbd6-380e-4d89-8927-290b6f78a1a2
async def test_get_secrets_service_dep():
    from api.dependencies import get_secrets_service_dep

    session = MagicMock()
    expected_service = MagicMock()

    with patch(
        "api.dependencies._get_secrets_svc",
        new=AsyncMock(return_value=expected_service),
    ) as mock_get_secrets_svc:
        result = await get_secrets_service_dep(session=session)

    assert result is expected_service
    mock_get_secrets_svc.assert_awaited_once_with(session)


from api.dependencies import get_capability_docs_generator


# ID: 31559c0d-b0b6-429d-a03f-bbc766d1d10e
def test_get_capability_docs_generator():
    sentinel = object()
    with patch("api.dependencies._generate_capability_docs", sentinel):
        result = get_capability_docs_generator()
    assert result is sentinel


from api.dependencies import get_drift_analysis


# ID: 45fd08fa-5ce2-48de-9aae-2aeb47361f00
def test_get_drift_analysis():
    from api.dependencies import run_drift_analysis_async

    result = get_drift_analysis()

    assert result is run_drift_analysis_async
    assert callable(result)


from api.dependencies import get_scout_analyzer


# ID: be1860e5-190b-454e-88c1-cc113baaf7c0
def test_get_scout_analyzer():
    with patch("api.dependencies.ScoutAnalyzer") as mock_analyzer_cls:
        instance = MagicMock()
        mock_analyzer_cls.return_value = instance

        result = get_scout_analyzer()

        mock_analyzer_cls.assert_called_once_with()
        assert result is instance


from api.dependencies import get_consequence_log_service


# ID: a4fd966f-d296-4073-988d-5c6ba4124ab9
def test_get_consequence_log_service():
    with patch("api.dependencies.ConsequenceLogService") as mock_service_cls:
        mock_instance = MagicMock()
        mock_service_cls.return_value = mock_instance

        result = get_consequence_log_service()

        mock_service_cls.assert_called_once_with()
        assert result is mock_instance


import pytest
from fastapi import HTTPException

from api.dependencies import require_identified_producer


# ID: 1eef254b-14d0-49f9-bd5c-9db132bd94d5
def test_require_identified_producer() -> None:
    from api.dependencies import CANDIDATE_CODE_ROLES

    roles = sorted(CANDIDATE_CODE_ROLES)
    valid_role = roles[0]

    class _Principal:
        def __init__(self, uid, role, account, binding_error=None):
            self.uid = uid
            self.role = role
            self.account = account
            self.binding_error = binding_error

    identified = _Principal(uid=1000, role=valid_role, account="some-account")
    assert require_identified_producer(identified) == "some-account"

    tcp_principal = _Principal(uid=None, role=valid_role, account="some-account")
    with pytest.raises(HTTPException) as excinfo:
        require_identified_producer(tcp_principal)
    assert excinfo.value.status_code == 403

    no_account = _Principal(uid=1000, role=valid_role, account=None)
    with pytest.raises(HTTPException) as excinfo:
        require_identified_producer(no_account)
    assert excinfo.value.status_code == 403

    unknown_role = _Principal(uid=1000, role="AUDITOR", account="auditor-account")
    with pytest.raises(HTTPException) as excinfo:
        require_identified_producer(unknown_role)
    assert excinfo.value.status_code == 403


import asyncio

from api.dependencies import get_governor


# ID: 41696513-06a9-4913-a552-c08e364c0dde
def test_get_governor():
    principal = MagicMock()
    principal.uid = 1000
    principal.account = "governor_acct"
    principal.role = "governor"
    principal.binding_error = None
    principal.solo = False

    import api.dependencies as deps

    governor_const = getattr(deps, "GOVERNOR", principal.role)
    principal.role = governor_const

    result = asyncio.run(get_governor(principal=principal))

    assert result == {"sub": "governor_acct", "principal": governor_const}


from types import SimpleNamespace

from api.dependencies import get_caller_principal


PEER_CRED_EXTENSION = "peer_cred"


# ID: 764133d3-fc83-4887-b88f-c119e04d065f
def test_get_caller_principal():
    peer_cred = {"uid": 1000}
    request = MagicMock()
    request.scope = {"extensions": {PEER_CRED_EXTENSION: peer_cred}}

    fake_pw = SimpleNamespace(pw_name="alice")
    fake_binding = MagicMock()
    fake_binding.role_for.return_value = "admin"
    fake_binding.error = None

    with (
        patch("api.dependencies.pwd.getpwuid", return_value=fake_pw) as mock_getpwuid,
        patch(
            "api.dependencies.load_principal_binding", return_value=fake_binding
        ) as mock_load,
    ):
        result = asyncio.run(get_caller_principal(request))

    mock_getpwuid.assert_called_once_with(1000)
    mock_load.assert_called_once_with()
    fake_binding.role_for.assert_called_once_with(1000)

    assert result.uid == 1000
    assert result.account == "alice"
    assert result.role == "admin"
    assert result.binding_error is None


from api.dependencies import CallerPrincipal


# ID: 39ad01e4-0cf2-4abd-978e-09d124f38969
def test_CallerPrincipal():
    principal = CallerPrincipal(uid=1000, account="alice", role="admin")

    assert principal.uid == 1000
    assert principal.account == "alice"
    assert principal.role == "admin"
    assert principal.binding_error is None


import pytest

from api.dependencies import open_background_session


@pytest.mark.asyncio
# ID: 7ce58083-1c96-4516-8969-477ba226d1f1
async def test_open_background_session():
    mock_session = AsyncMock()
    mock_cm = AsyncMock()
    mock_cm.__aenter__ = AsyncMock(return_value=mock_session)
    mock_cm.__aexit__ = AsyncMock(return_value=None)

    with patch("api.dependencies.get_session", return_value=mock_cm):
        agen = open_background_session()
        session = await agen.__anext__()
        assert session is mock_session
        await agen.aclose()


import pytest

from api.dependencies import get_api_session


@pytest.mark.asyncio
# ID: 86434aa1-e399-426b-ba0d-2685ac82f76a
async def test_get_api_session():
    mock_session = MagicMock(name="AsyncSession")

    async def _fake_db_session():
        yield mock_session

    with patch("api.dependencies.get_db_session", _fake_db_session):
        agen = get_api_session()
        yielded = await agen.__anext__()

        assert yielded is mock_session

        with pytest.raises(StopAsyncIteration):
            await agen.__anext__()


from api.dependencies import get_finding_resolver


# ID: 3e419e5b-b1ad-4e1f-8e8c-98c96c2a8bd9
def test_get_finding_resolver():
    with patch("api.dependencies.BlackboardService") as mock_service_cls:
        mock_service = MagicMock()
        mock_service.resolve_indeterminate_entry = MagicMock()
        mock_service_cls.return_value = mock_service

        resolver = get_finding_resolver()

        mock_service_cls.assert_called_once_with()
        assert resolver is mock_service.resolve_indeterminate_entry


# ID: b0bd1e8d-9006-4e28-a53a-41f9c6d2c90e
def test_caller_principal():
    principal = CallerPrincipal(uid=1001, account="alice", role="operator")

    assert principal.uid == 1001
    assert principal.account == "alice"
    assert principal.role == "operator"
    assert principal.binding_error is None


# ID: ad35687a-d206-44e6-9b6e-51a9dfce7d12
def test_get_finding_resolver_returns_bound_resolver() -> None:
    mock_bound = MagicMock(name="resolve_indeterminate_entry")
    mock_instance = MagicMock(name="BlackboardServiceInstance")
    mock_instance.resolve_indeterminate_entry = mock_bound

    with patch(
        "api.dependencies.BlackboardService", return_value=mock_instance
    ) as MockService:
        result = get_finding_resolver()

    MockService.assert_called_once_with()
    assert result is mock_bound
