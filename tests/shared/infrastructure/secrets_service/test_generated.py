from __future__ import annotations

from cryptography.fernet import Fernet

from shared.infrastructure.secrets_service import SecretsService


# ID: f1dd71c1-4888-4cb3-9936-c7330e098308
def test_SecretsService():
    master_key = Fernet.generate_key().decode()
    service = SecretsService(master_key)

    encrypted = service.encrypt("super-secret-value")
    assert encrypted != "super-secret-value"
    assert service.decrypt(encrypted) == "super-secret-value"


# ID: 6ea922e0-40a1-43fc-9f73-5d6453164cb4
def test_SecretsService_encrypt():
    key = Fernet.generate_key().decode()
    service = SecretsService(key)
    plaintext = "my-secret-value"

    encrypted = service.encrypt(plaintext)

    assert isinstance(encrypted, str)
    assert encrypted != plaintext
    assert Fernet(key.encode()).decrypt(encrypted.encode()).decode() == plaintext


from unittest.mock import MagicMock


# ID: a88cdbfd-9fd5-44f2-9d6f-f80141228542
def test_SecretsService_decrypt():
    service = SecretsService.__new__(SecretsService)
    service.cipher = MagicMock()
    service.cipher.decrypt.return_value = b"my-secret-value"

    result = SecretsService.decrypt(service, "encrypted-token")

    assert result == "my-secret-value"
    service.cipher.decrypt.assert_called_once_with(b"encrypted-token")


from unittest.mock import AsyncMock, patch


# ID: 8e3cbd5b-2ccc-4f5e-ace6-a9f3dd46b319
async def test_set_secret() -> None:
    master_key = Fernet.generate_key().decode()
    service = SecretsService(master_key)

    db = MagicMock()
    db.execute = AsyncMock()
    db.commit = AsyncMock()

    service._audit_secret_access = AsyncMock()

    with patch(
        "shared.infrastructure.secrets_service.text", return_value="SQL"
    ) as mock_text:
        await service.set_secret(
            db=db,
            key="anthropic.api_key",
            value="sk-secret",
            description="my key",
            audit_context="test-context",
        )

    mock_text.assert_called_once()
    db.execute.assert_awaited_once()
    _, params = db.execute.await_args.args
    assert params["key"] == "anthropic.api_key"
    assert service.decrypt(params["value"]) == "sk-secret"

    db.commit.assert_awaited_once()
    service._audit_secret_access.assert_awaited_once_with(
        db, "anthropic.api_key", cognitive_role="test-context", action="Stored"
    )


# ID: 672e6e95-4f6e-45fd-a4ac-49043ad65940
async def test_SecretsService_get_secret():
    master_key = Fernet.generate_key()
    service = SecretsService(master_key.decode())
    encrypted_value = service.cipher.encrypt(b"super-secret").decode()

    row = MagicMock()
    row.__getitem__ = MagicMock(return_value=encrypted_value)
    result = MagicMock()
    result.fetchone.return_value = row

    db = AsyncMock()
    db.execute = AsyncMock(return_value=result)

    with patch.object(
        SecretsService, "_audit_secret_access", new=AsyncMock()
    ) as mock_audit:
        value = await service.get_secret(db, "my_key", audit_context="cli:get")

    assert value == "super-secret"
    db.execute.assert_awaited_once()
    mock_audit.assert_awaited_once()


import asyncio


# ID: dffefe2f-3913-4430-9622-9d08ff8a9876
def test_SecretsService_delete_secret():
    # Valid Fernet key (base64-encoded 32-byte key)
    master_key = "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="

    service = SecretsService(master_key=master_key)

    mock_db = AsyncMock()
    mock_result = MagicMock()
    mock_result.rowcount = 1
    mock_db.execute = AsyncMock(return_value=mock_result)
    mock_db.commit = AsyncMock()

    mock_audit = AsyncMock(return_value=None)
    service._audit_secret_access = mock_audit

    asyncio.run(service.delete_secret(mock_db, "my-secret-key", audit_context="tester"))

    mock_db.execute.assert_awaited_once()
    mock_db.commit.assert_awaited_once()
    mock_audit.assert_awaited_once_with(
        mock_db, "my-secret-key", cognitive_role="tester", action="Deleted"
    )


# ID: 268e697d-a4da-4325-883d-9131afb16dba
async def test_SecretsService_list_secrets():
    master_key = Fernet.generate_key().decode()
    service = SecretsService(master_key)

    mock_result = MagicMock()
    mock_result.fetchall.return_value = [
        ("api_key", "2024-01-02T00:00:00", "2024-01-01T00:00:00"),
        ("db_password", "2024-02-02T00:00:00", "2024-02-01T00:00:00"),
    ]

    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(return_value=mock_result)

    secrets_list = await service.list_secrets(mock_db)

    mock_db.execute.assert_awaited_once()
    assert secrets_list == [
        {
            "key": "api_key",
            "last_rotated_at": "2024-01-02T00:00:00",
            "created_at": "2024-01-01T00:00:00",
        },
        {
            "key": "db_password",
            "last_rotated_at": "2024-02-02T00:00:00",
            "created_at": "2024-02-01T00:00:00",
        },
    ]


import pytest


@pytest.mark.asyncio
# ID: 5e934140-cf91-42d1-a6be-4c4fde80d808
async def test_SecretsService_rotate_secret():
    master_key = Fernet.generate_key().decode()
    service = SecretsService(master_key=master_key)

    db = MagicMock()

    # Patch the instance methods the method under test delegates to.
    service.get_secret = AsyncMock(return_value="old_value")
    service.set_secret = AsyncMock(return_value=None)

    await service.rotate_secret(db, "my_key", "new_value")

    service.get_secret.assert_awaited_once()
    assert service.get_secret.await_args.args[0] is db
    assert service.get_secret.await_args.args[1] == "my_key"
    assert service.get_secret.await_args.kwargs.get("audit_context") == "rotation"

    service.set_secret.assert_awaited_once()
    args = service.set_secret.await_args.args
    assert args[0] is db
    assert args[1] == "my_key"
    assert args[2] == "new_value"
    assert service.set_secret.await_args.kwargs.get("audit_context") == "rotation"
    assert "Rotated on" in service.set_secret.await_args.kwargs.get("description", "")


from shared.infrastructure.secrets_service import get_secrets_service


# ID: eb4ca383-d81e-4183-b5ca-427003561885
async def test_get_secrets_service():
    db = AsyncMock()
    master_key = "test-master-key"

    with (
        patch("shared.infrastructure.secrets_service.settings") as mock_settings,
        patch(
            "shared.infrastructure.secrets_service.SecretsService"
        ) as mock_service_cls,
    ):
        mock_settings.CORE_MASTER_KEY = master_key
        mock_service = MagicMock()
        mock_service_cls.return_value = mock_service

        result = await get_secrets_service(db)

    mock_service_cls.assert_called_once_with(master_key)
    assert result is mock_service
