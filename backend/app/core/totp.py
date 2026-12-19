from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

PERIOD = 30
DIGITS = 6
WINDOW = 1
SECRET_BYTES = 20


def yeni_gizli_anahtar() -> str:
    return base64.b32encode(secrets.token_bytes(SECRET_BYTES)).decode().rstrip("=")


def _anahtar_coz(secret: str) -> bytes:
    pad = "=" * (-len(secret) % 8)
    return base64.b32decode(secret.upper() + pad)


def hotp(key: bytes, counter: int, digits: int = DIGITS, digest=hashlib.sha1) -> str:
    mac = hmac.new(key, struct.pack(">Q", counter), digest).digest()
    offset = mac[-1] & 0x0F
    value = struct.unpack(">I", mac[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(value % (10**digits)).zfill(digits)


def _simdi() -> float:
    return time.time()


def adim(zaman: float | None = None) -> int:
    return int((_simdi() if zaman is None else zaman) // PERIOD)


def kod_uret(secret: str, zaman: float | None = None) -> str:
    return hotp(_anahtar_coz(secret), adim(zaman))


def dogrula(
    secret: str, kod: str, son_adim: int | None, zaman: float | None = None
) -> int | None:
    if len(kod) != DIGITS or not (kod.isascii() and kod.isdigit()):
        return None
    key = _anahtar_coz(secret)
    merkez = adim(zaman)
    eslesen: int | None = None
    for aday in range(merkez - WINDOW, merkez + WINDOW + 1):
        if son_adim is not None and aday <= son_adim:
            continue
        if hmac.compare_digest(hotp(key, aday), kod) and eslesen is None:
            eslesen = aday
    return eslesen


def otpauth_uri(secret: str, hesap: str, issuer: str) -> str:
    etiket = quote(f"{issuer}:{hesap}")
    return (
        f"otpauth://totp/{etiket}?secret={secret}&issuer={quote(issuer)}"
        f"&algorithm=SHA1&digits={DIGITS}&period={PERIOD}"
    )
