from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from httpx import AsyncClient

from app.core import ratelimit
from app.core.config import get_settings
from tests.conftest import musavir_eposta_dogrula
from tests.test_musavir import _h, musavir_giris
from tests.test_iki_asamali import (
    _firma_2fa_ac,
    _firma_giris,
    ileri,
    kod_at,
    saat,
    _yanlis,
)


SABIT_ZAMAN = 1_700_000_030.0


@pytest.fixture
def limit_acik(monkeypatch: pytest.MonkeyPatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "trusted_proxy_count", 1)
    monkeypatch.setattr(settings, "trusted_proxies", ["127.0.0.0/8"])
    monkeypatch.setattr(ratelimit, "time", SimpleNamespace(time=lambda: SABIT_ZAMAN))
    ratelimit.reset_memory()
    yield
    ratelimit.reset_memory()


def _xff(i: int) -> dict[str, str]:
    return {"X-Forwarded-For": f"203.0.113.{i % 250 + 1}, 10.{i // 250}.0.{i % 250 + 1}"}


async def test_firma_login_farkli_ipler_hesap_gecikmesi(client: AsyncClient, make_tenant, limit_acik) -> None:
    t = await make_tenant("hbl")
    ratelimit.reset_memory()
    payload = {"tenant_slug": t["slug"], "email": t["email"], "password": "yanlis-parola"}
    yanitlar = [
        await client.post("/api/auth/login", json=payload, headers=_xff(i))
        for i in range(ratelimit.HESAP_BASARISIZ_MUSAMAHA + 3)
    ]
    kodlar = [r.status_code for r in yanitlar]
    assert kodlar[: ratelimit.HESAP_BASARISIZ_MUSAMAHA] == [401] * ratelimit.HESAP_BASARISIZ_MUSAMAHA
    assert kodlar[ratelimit.HESAP_BASARISIZ_MUSAMAHA :] == [429] * 3
    assert int(yanitlar[-1].headers["Retry-After"]) >= 1


async def test_firma_login_hesap_siniri_baska_hesabi_etkilemez(
    client: AsyncClient, make_tenant, limit_acik
) -> None:
    t = await make_tenant("hbl")
    ratelimit.reset_memory()
    kotu = {"tenant_slug": t["slug"], "email": t["email"], "password": "yanlis-parola"}
    for i in range(ratelimit.HESAP_LOGIN_PER_MIN + 1):
        await client.post("/api/auth/login", json=kotu, headers=_xff(i))
    diger = {"tenant_slug": t["slug"], "email": f"diger.{uuid.uuid4().hex[:6]}@example.com", "password": "yanlis-parola"}
    assert (await client.post("/api/auth/login", json=diger, headers=_xff(999))).status_code == 401


async def test_musavir_login_farkli_ipler_hesap_gecikmesi(client: AsyncClient, limit_acik) -> None:
    email = f"hbl.{uuid.uuid4().hex[:8]}@example.com"
    payload = {"email": email, "password": "yanlis-parola"}
    kodlar = [
        (await client.post("/api/musavir/auth/login", json=payload, headers=_xff(i))).status_code
        for i in range(ratelimit.HESAP_BASARISIZ_MUSAMAHA + 2)
    ]
    assert kodlar[: ratelimit.HESAP_BASARISIZ_MUSAMAHA] == [401] * ratelimit.HESAP_BASARISIZ_MUSAMAHA
    assert kodlar[ratelimit.HESAP_BASARISIZ_MUSAMAHA :] == [429, 429]


async def test_firma_2fa_bes_hatali_sonrasi_dogru_kod_429(
    client: AsyncClient, make_tenant, saat, limit_acik
) -> None:
    t = await make_tenant("hbl2")
    ratelimit.reset_memory()
    secret, _ = await _firma_2fa_ac(client, t, saat)
    giris = await _firma_giris(client, t)
    mfa_token = giris["mfa_token"]

    for i in range(ratelimit.MFA_BASARISIZ_LIMITI):
        r = await client.post(
            "/api/auth/login/2fa",
            json={"mfa_token": mfa_token, "kod": _yanlis(kod_at(secret, saat["t"]))},
            headers=_xff(i),
        )
        assert r.status_code == 401, r.text

    dogru = await client.post(
        "/api/auth/login/2fa",
        json={"mfa_token": mfa_token, "kod": kod_at(secret, saat["t"])},
        headers=_xff(100),
    )
    assert dogru.status_code == 429, dogru.text
    assert "Retry-After" in dogru.headers


async def test_firma_2fa_sayac_yeni_token_ile_de_asilamaz(
    client: AsyncClient, make_tenant, saat, limit_acik
) -> None:
    t = await make_tenant("hbl3")
    ratelimit.reset_memory()
    secret, _ = await _firma_2fa_ac(client, t, saat)
    for i in range(ratelimit.MFA_BASARISIZ_LIMITI):
        giris = await _firma_giris(client, t)
        r = await client.post(
            "/api/auth/login/2fa",
            json={"mfa_token": giris["mfa_token"], "kod": _yanlis(kod_at(secret, saat["t"]))},
            headers=_xff(i),
        )
        assert r.status_code == 401, r.text
    yeni = await _firma_giris(client, t)
    dogru = await client.post(
        "/api/auth/login/2fa",
        json={"mfa_token": yeni["mfa_token"], "kod": kod_at(secret, saat["t"])},
        headers=_xff(200),
    )
    assert dogru.status_code == 429, dogru.text


async def test_musavir_2fa_bes_hatali_sonrasi_dogru_kod_429(
    client: AsyncClient, saat, limit_acik
) -> None:
    email = f"hbl.mfa.{uuid.uuid4().hex[:8]}@example.com"
    pw = "supersecret1"
    reg = await client.post(
        "/api/musavir/auth/register", json={"email": email, "password": pw, "ad": "Hesap Limit"}
    )
    assert reg.status_code == 201, reg.text
    await musavir_eposta_dogrula(email)
    h = _h((await musavir_giris(client, email, pw))["access_token"])
    kur = await client.post("/api/musavir/auth/2fa/kurulum", headers=h, json={"parola": pw})
    assert kur.status_code == 200, kur.text
    secret = kur.json()["secret"]
    et = await client.post(
        "/api/musavir/auth/2fa/etkinlestir", headers=h, json={"kod": kod_at(secret, saat["t"])}
    )
    assert et.status_code == 200, et.text
    ileri(saat)

    giris = await client.post("/api/musavir/auth/login", json={"email": email, "password": pw}, headers=_xff(0))
    assert giris.status_code == 200, giris.text
    mfa_token = giris.json()["mfa_token"]

    for i in range(ratelimit.MFA_BASARISIZ_LIMITI):
        r = await client.post(
            "/api/musavir/auth/login/2fa",
            json={"mfa_token": mfa_token, "kod": _yanlis(kod_at(secret, saat["t"]))},
            headers=_xff(i + 1),
        )
        assert r.status_code == 401, r.text

    dogru = await client.post(
        "/api/musavir/auth/login/2fa",
        json={"mfa_token": mfa_token, "kod": kod_at(secret, saat["t"])},
        headers=_xff(300),
    )
    assert dogru.status_code == 429, dogru.text
