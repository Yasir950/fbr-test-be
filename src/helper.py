from src.encryption import encrypt, decrypt


def encrypt_data(data: str) -> str:
    """Encrypt a string and return the encrypted value."""
    return encrypt(data)


def decrypt_data(encrypted_data: str) -> str:
    """Decrypt an encrypted string and return the original value."""
    return decrypt(encrypted_data)
