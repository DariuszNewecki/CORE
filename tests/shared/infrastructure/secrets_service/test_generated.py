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
