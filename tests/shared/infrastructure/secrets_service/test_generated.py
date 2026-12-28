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
