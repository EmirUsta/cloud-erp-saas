from __future__ import annotations

import uuid

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.core import ratelimit
from app.core.config import get_settings

GUN = 86400


def _istek(ip: str) -> Request:
    return Request(
        {"type": "http", "method": "POST", "path": "/", "headers": [], "client": (ip, 1), "query_string": b""}
    )


@pytest.fixture
def acik(monkeypatch: pytest.MonkeyPatch):
    ayar = get_settings().model_copy(
        update={"rate_limit_enabled": True, "trusted_proxy_count": 0, "trusted_proxies": [], "redis_url": ""}
    )
    monkeypatch.setattr("app.core.ratelimit.get_settings", lambda: ayar)
    ratelimit.reset_memory()
    yield
    ratelimit.reset_memory()


async def test_kontrol_ip_bagimsiz_farkli_ipler_sayaci_paylasir(acik: None) -> None:
    konu = str(uuid.uuid4())
    for i in range(3):
        await ratelimit.enforce(_istek(f"198.51.100.{i + 1}"), "ipsiz", 3, konu, ip_bagimsiz=True)
    with pytest.raises(HTTPException) as hata:
        await ratelimit.enforce(_istek("203.0.113.99"), "ipsiz", 3, konu, ip_bagimsiz=True)
    assert hata.value.status_code == 429


async def test_kontrol_varsayilan_ip_bagli_farkli_ipler_ayrisir(acik: None) -> None:
    konu = str(uuid.uuid4())
    for _ in range(2):
        await ratelimit.enforce(_istek("198.51.100.1"), "ipli", 2, konu)
        await ratelimit.enforce(_istek("198.51.100.2"), "ipli", 2, konu)
    with pytest.raises(HTTPException) as hata:
        await ratelimit.enforce(_istek("198.51.100.1"), "ipli", 2, konu)
    assert hata.value.status_code == 429


async def test_kontrol_gun_pencereli_sayac_ve_retry_after(acik: None) -> None:
    konu = str(uuid.uuid4())
    await ratelimit.enforce(_istek("198.51.100.1"), "gunluk", 1, konu, window_seconds=GUN)
    with pytest.raises(HTTPException) as hata:
        await ratelimit.enforce(_istek("198.51.100.1"), "gunluk", 1, konu, window_seconds=GUN)
    assert hata.value.status_code == 429
    retry = int(hata.value.headers["Retry-After"])
    assert 60 < retry <= GUN


async def test_kontrol_pencere_boyutu_ayri_sayac_tutar(acik: None) -> None:
    konu = str(uuid.uuid4())
    await ratelimit.enforce(_istek("198.51.100.1"), "ayri", 1, konu)
    await ratelimit.enforce(_istek("198.51.100.1"), "ayri", 1, konu, window_seconds=GUN)
    with pytest.raises(HTTPException):
        await ratelimit.enforce(_istek("198.51.100.1"), "ayri", 1, konu)


async def test_kontrol_ip_bagimsiz_subject_zorunlu(acik: None) -> None:
    with pytest.raises(ValueError):
        await ratelimit.enforce(_istek("198.51.100.1"), "ipsiz", 3, "", ip_bagimsiz=True)


async def test_kontrol_window_seconds_pozitif_olmali(acik: None) -> None:
    with pytest.raises(ValueError):
        await ratelimit.enforce(_istek("198.51.100.1"), "sifir", 3, "x", window_seconds=0)
