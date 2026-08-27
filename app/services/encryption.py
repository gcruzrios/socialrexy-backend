import base64
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import get_settings

settings = get_settings()

_NONCE_SIZE = 12  # 96-bit nonce, standard for AES-GCM


def _key() -> bytes:
    if not settings.token_encryption_key:
        raise RuntimeError("TOKEN_ENCRYPTION_KEY is not set; cannot encrypt/decrypt provider tokens")
    return base64.b64decode(settings.token_encryption_key)


def encrypt_token(plaintext: str) -> str:
    """AES-256-GCM encrypt (§20: 'encrypted OAuth tokens (AES-256 at rest)').

    Output is base64(nonce || ciphertext_with_tag), safe to store in a
    single text column.
    """
    aesgcm = AESGCM(_key())
    nonce = os.urandom(_NONCE_SIZE)
    ciphertext = aesgcm.encrypt(nonce, plaintext.encode("utf-8"), associated_data=None)
    return base64.b64encode(nonce + ciphertext).decode("ascii")


def decrypt_token(encoded: str) -> str:
    raw = base64.b64decode(encoded)
    nonce, ciphertext = raw[:_NONCE_SIZE], raw[_NONCE_SIZE:]
    aesgcm = AESGCM(_key())
    return aesgcm.decrypt(nonce, ciphertext, associated_data=None).decode("utf-8")
