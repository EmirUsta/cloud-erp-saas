from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from functools import lru_cache

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.core.config import get_settings

SURUM = "v2:"
NONCE_BYTES = 12
TAG_BYTES = 16
SALT = b"turkiye-erp/totp-kdf"


def _hkdf(ikm: bytes, info: bytes) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=SALT, info=info).derive(ikm)


@lru_cache
def _anahtarlar() -> tuple[bytes, bytes]:
    settings = get_settings()
    ikm = (settings.totp_enc_key or settings.jwt_secret).encode()
    return _hkdf(ikm, b"totp-aes-gcm"), _hkdf(ikm, b"totp-mac")


def sifrele(duz: str) -> str:
    enc, _ = _anahtarlar()
    nonce = secrets.token_bytes(NONCE_BYTES)
    sifreli = AESGCM(enc).encrypt(nonce, duz.encode(), SURUM.encode())
    return SURUM + base64.urlsafe_b64encode(nonce + sifreli).decode()


def coz(sifreli_metin: str) -> str:
    if not sifreli_metin.startswith(SURUM):
        raise ValueError("unsupported ciphertext")
    raw = base64.urlsafe_b64decode(sifreli_metin[len(SURUM) :])
    if len(raw) < NONCE_BYTES + TAG_BYTES:
        raise ValueError("ciphertext too short")
    enc, _ = _anahtarlar()
    try:
        return AESGCM(enc).decrypt(raw[:NONCE_BYTES], raw[NONCE_BYTES:], SURUM.encode()).decode()
    except InvalidTag as exc:
        raise ValueError("ciphertext authentication failed") from exc


def kurtarma_hash(kod: str) -> str:
    _, mac = _anahtarlar()
    return hmac.new(mac, b"recovery:" + kod.encode(), hashlib.sha256).hexdigest()
