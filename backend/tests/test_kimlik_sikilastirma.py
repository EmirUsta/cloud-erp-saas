from __future__ import annotations

import asyncio
import uuid
from types import SimpleNamespace

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

import app.core.email as email_mod
from app.core import ratelimit
from app.core.config import get_settings
from tests.conftest import musavir_eposta_dogrula
from tests.test_iki_asamali import (  # noqa: F401
    _firma_2fa_ac,
    _firma_giris,
    kod_at,
    saat,
    _yanlis,
)
from tests.test_musavir import _h, musavir_giris
from tests.test_oturum import yenileme_basliklari

PASSWORD = "supersecret1"
SABIT_ZAMAN = 1_700_000_030.0


class KayitEden:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str]] = []

    async def send(self, to: str, subject: str, body_text: str, ekler=()) -> None:
        self.sent.append((to, subject, body_text))

    def count(self, to: str) -> int:
        return sum(1 for rcpt, _, _ in self.sent if rcpt == to)


class Saat:
    def __init__(self) -> None:
        self.t = SABIT_ZAMAN

    def __call__(self) -> float:
        return self.t


@pytest.fixture
def mails(monkeypatch: pytest.MonkeyPatch) -> KayitEden:
    rec = KayitEden()
    monkeypatch.setattr(email_mod, "_sender", rec)
    return rec


@pytest.fixture
def limit_acik(monkeypatch: pytest.MonkeyPatch) -> Saat:
    settings = get_settings()
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "trusted_proxy_count", 1)
    monkeypatch.setattr(settings, "trusted_proxies", ["127.0.0.0/8"])
    saat_r = Saat()
    monkeypatch.setattr(ratelimit, "time", SimpleNamespace(time=saat_r))
    ratelimit.reset_memory()
    yield saat_r
    ratelimit.reset_memory()


def _xff(i: int) -> dict[str, str]:
    return {"X-Forwarded-For": f"203.0.113.{i % 250 + 1}, 10.{i // 250}.0.{i % 250 + 1}"}


def _slug() -> str:
    return f"ks-{uuid.uuid4().hex[:10]}"


async def _kullanici_kaydet(client: AsyncClient) -> dict:
    slug = _slug()
    email = f"ks-{uuid.uuid4().hex[:8]}@{slug}.example.com"
    r = await client.post(
        "/api/auth/register",
        json={"tenant_name": slug, "tenant_slug": slug, "email": email, "password": PASSWORD},
    )
    assert r.status_code == 201, r.text
    return {"slug": slug, "email": email}


async def _2fa_kurulu_kullanici(client: AsyncClient, make_tenant, saat_t: dict) -> tuple[dict, str]:
    t = await make_tenant("ks2fa")
    ratelimit.reset_memory()
    secret, _ = await _firma_2fa_ac(client, t, saat_t)
    return t, secret


async def test_2fa_eszamanli_on_yanlis_kod_en_fazla_bes_deneme(
    client: AsyncClient, make_tenant, saat, limit_acik
) -> None:
    t, secret = await _2fa_kurulu_kullanici(client, make_tenant, saat)
    giris = await _firma_giris(client, t)
    mfa_token = giris["mfa_token"]
    yanit = await asyncio.gather(
        *[
            client.post(
                "/api/auth/login/2fa",
                json={"mfa_token": mfa_token, "kod": _yanlis(kod_at(secret, saat["t"]))},
                headers=_xff(i),
            )
            for i in range(10)
        ]
    )
    kodlar = [r.status_code for r in yanit]
    assert kodlar.count(401) == ratelimit.MFA_BASARISIZ_LIMITI, kodlar
    assert kodlar.count(429) == 10 - ratelimit.MFA_BASARISIZ_LIMITI, kodlar


async def test_2fa_basarili_dogrulama_sayaci_sifirlar(
    client: AsyncClient, make_tenant, saat, limit_acik
) -> None:
    t, secret = await _2fa_kurulu_kullanici(client, make_tenant, saat)
    giris = await _firma_giris(client, t)
    mfa_token = giris["mfa_token"]
    for i in range(ratelimit.MFA_BASARISIZ_LIMITI - 1):
        r = await client.post(
            "/api/auth/login/2fa",
            json={"mfa_token": mfa_token, "kod": _yanlis(kod_at(secret, saat["t"]))},
            headers=_xff(i),
        )
        assert r.status_code == 401, r.text
    dogru = await client.post(
        "/api/auth/login/2fa",
        json={"mfa_token": mfa_token, "kod": kod_at(secret, saat["t"])},
        headers=_xff(50),
    )
    assert dogru.status_code == 200, dogru.text

    yeni = await _firma_giris(client, t)
    for i in range(ratelimit.MFA_BASARISIZ_LIMITI):
        r = await client.post(
            "/api/auth/login/2fa",
            json={"mfa_token": yeni["mfa_token"], "kod": _yanlis(kod_at(secret, saat["t"]))},
            headers=_xff(60 + i),
        )
        assert r.status_code == 401, r.text


async def test_hesap_girisi_yalniz_basarisizlari_sayar(
    client: AsyncClient, make_tenant, limit_acik
) -> None:
    t = await make_tenant("ksok")
    ratelimit.reset_memory()
    dogru = {"tenant_slug": t["slug"], "email": t["email"], "password": t["password"]}
    for i in range(30):
        r = await client.post("/api/auth/login", json=dogru, headers=_xff(i))
        assert r.status_code == 200, r.text
    kotu = {**dogru, "password": "yanlis-parola"}
    r = await client.post("/api/auth/login", json=kotu, headers=_xff(100))
    assert r.status_code == 401, r.text


async def test_hesap_basarisiz_giris_artan_gecikme_uygular(client: AsyncClient, make_tenant, limit_acik) -> None:
    saat_r = limit_acik
    t = await make_tenant("ksgec")
    ratelimit.reset_memory()
    kotu = {"tenant_slug": t["slug"], "email": t["email"], "password": "yanlis-parola"}
    for i in range(ratelimit.HESAP_BASARISIZ_MUSAMAHA):
        assert (await client.post("/api/auth/login", json=kotu, headers=_xff(i))).status_code == 401
    bloke = await client.post("/api/auth/login", json=kotu, headers=_xff(20))
    assert bloke.status_code == 429
    assert int(bloke.headers["Retry-After"]) == 2

    saat_r.t += 2
    assert (await client.post("/api/auth/login", json=kotu, headers=_xff(21))).status_code == 401
    bloke = await client.post("/api/auth/login", json=kotu, headers=_xff(22))
    assert bloke.status_code == 429
    assert int(bloke.headers["Retry-After"]) == 4

    for i in range(12):
        saat_r.t += 61
        assert (await client.post("/api/auth/login", json=kotu, headers=_xff(30 + i))).status_code == 401
        bloke = await client.post("/api/auth/login", json=kotu, headers=_xff(60 + i))
        assert bloke.status_code == 429
        assert int(bloke.headers["Retry-After"]) <= ratelimit.HESAP_BASARISIZ_MAKS_BEKLEME


async def test_hesap_basarili_giris_gecikme_sayacini_sifirlar(client: AsyncClient, make_tenant, limit_acik) -> None:
    t = await make_tenant("ksres")
    ratelimit.reset_memory()
    kotu = {"tenant_slug": t["slug"], "email": t["email"], "password": "yanlis-parola"}
    dogru = {"tenant_slug": t["slug"], "email": t["email"], "password": t["password"]}
    for i in range(ratelimit.HESAP_BASARISIZ_MUSAMAHA - 1):
        assert (await client.post("/api/auth/login", json=kotu, headers=_xff(i))).status_code == 401
    assert (await client.post("/api/auth/login", json=dogru, headers=_xff(40))).status_code == 200
    for i in range(ratelimit.HESAP_BASARISIZ_MUSAMAHA):
        assert (await client.post("/api/auth/login", json=kotu, headers=_xff(41 + i))).status_code == 401


async def test_musavir_hesap_basarisiz_giris_gecikmesi(client: AsyncClient, limit_acik) -> None:
    email = f"ks.mus.{uuid.uuid4().hex[:8]}@example.com"
    payload = {"email": email, "password": "yanlis-parola"}
    kodlar = [
        (await client.post("/api/musavir/auth/login", json=payload, headers=_xff(i))).status_code
        for i in range(ratelimit.HESAP_BASARISIZ_MUSAMAHA + 1)
    ]
    assert kodlar[-1] == 429


async def test_eposta_hedef_adres_saatte_uc_ip_bagimsiz(client: AsyncClient, mails: KayitEden, limit_acik) -> None:
    kayit = await _kullanici_kaydet(client)
    onceki = mails.count(kayit["email"])
    yanitlar = []
    for i in range(4):
        yanitlar.append(
            await client.post(
                "/api/auth/dogrulama-yeniden-gonder",
                json={"tenant_slug": kayit["slug"], "email": kayit["email"]},
                headers=_xff(i),
            )
        )
    assert [r.status_code for r in yanitlar] == [202] * 4
    assert len({r.text for r in yanitlar}) == 1
    assert mails.count(kayit["email"]) == onceki + ratelimit.HEDEF_ADRES_LIMITI - 1


async def test_eposta_yanit_varlik_sizdirmaz(client: AsyncClient, mails: KayitEden, limit_acik) -> None:
    yok = f"yok-{uuid.uuid4().hex[:8]}@example.com"
    yanitlar = [
        await client.post("/api/auth/password-reset/request", json={"tenant_slug": _slug(), "email": yok}, headers=_xff(i))
        for i in range(4)
    ]
    assert [r.status_code for r in yanitlar] == [202] * 4
    assert len({r.text for r in yanitlar}) == 1
    assert mails.count(yok) == 0


async def test_musavir_hedef_adres_saatte_uc(client: AsyncClient, mails: KayitEden, limit_acik) -> None:
    email = f"ks.hedef.{uuid.uuid4().hex[:8]}@example.com"
    r = await client.post("/api/musavir/auth/register", json={"email": email, "password": PASSWORD, "ad": "Hedef"})
    assert r.status_code == 201, r.text
    onceki = mails.count(email)
    for i in range(4):
        r = await client.post(
            "/api/musavir/auth/dogrulama-yeniden-gonder", json={"email": email}, headers=_xff(i)
        )
        assert r.status_code == 202, r.text
    assert mails.count(email) == onceki + ratelimit.HEDEF_ADRES_LIMITI - 1


async def test_parola_sifirlama_bekleme_suresi_yeni_token_uretmez(client: AsyncClient, make_tenant, mails) -> None:
    t = await make_tenant("ksrst")
    for _ in range(2):
        r = await client.post(
            "/api/auth/password-reset/request", json={"tenant_slug": t["slug"], "email": t["email"]}
        )
        assert r.status_code == 202
    sifirlama = [b for _, s, b in mails.sent if "Parola sıfırlama" in s]
    assert len(sifirlama) == 1


async def test_refresh_mutlak_omur_sonrasi_reddedilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("ksmut")
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE oturumlar SET olusturma = now() - interval '31 days', "
                    "bitis = now() + interval '1 day' "
                    "WHERE sahip_id = (SELECT id FROM users WHERE email = :e)"
                ),
                {"e": t["email"]},
            )
    finally:
        await engine.dispose()
    yanit = await client.post("/api/auth/refresh", headers=yenileme_basliklari(t))
    assert yanit.status_code == 401, yanit.text


async def test_parola_72_bayt_siniri_kayitta(client: AsyncClient) -> None:
    slug = _slug()
    uzun = "ş" * 37
    r = await client.post(
        "/api/auth/register",
        json={"tenant_name": slug, "tenant_slug": slug, "email": f"b-{uuid.uuid4().hex[:6]}@example.com", "password": uzun},
    )
    assert r.status_code == 422, r.text
    assert "Parola en fazla 72 bayt olabilir" in r.text


async def test_parola_72_bayt_siniri_sifirlama_ve_musavir(client: AsyncClient) -> None:
    uzun = "ş" * 37
    r = await client.post("/api/auth/password-reset/confirm", json={"token": "x", "new_password": uzun})
    assert r.status_code == 422, r.text
    assert "72 bayt" in r.text
    r = await client.post(
        "/api/musavir/auth/register",
        json={"email": f"b-{uuid.uuid4().hex[:6]}@example.com", "password": uzun, "ad": "Bayt"},
    )
    assert r.status_code == 422, r.text
    assert "72 bayt" in r.text


async def test_parola_tam_72_bayt_kabul_edilir(client: AsyncClient) -> None:
    slug = _slug()
    tam = "ş" * 36
    r = await client.post(
        "/api/auth/register",
        json={"tenant_name": slug, "tenant_slug": slug, "email": f"b-{uuid.uuid4().hex[:6]}@example.com", "password": tam},
    )
    assert r.status_code == 201, r.text


async def test_auth_govde_ust_siniri_content_length(client: AsyncClient) -> None:
    govde = b'{"tenant_slug":"x","email":"a@example.com","password":"' + b"a" * 70_000 + b'"}'
    r = await client.post("/api/auth/login", content=govde, headers={"Content-Type": "application/json"})
    assert r.status_code == 413, r.text


async def test_auth_govde_ust_siniri_akis(client: AsyncClient) -> None:
    async def parcalar():
        yield b'{"tenant_slug":"x","email":"a@example.com","password":"'
        for _ in range(70):
            yield b"a" * 1024
        yield b'"}'

    r = await client.post("/api/auth/login", content=parcalar(), headers={"Content-Type": "application/json"})
    assert r.status_code == 413, r.text


async def test_musavir_auth_govde_ust_siniri(client: AsyncClient) -> None:
    govde = b'{"email":"a@example.com","password":"' + b"a" * 70_000 + b'"}'
    r = await client.post("/api/musavir/auth/login", content=govde, headers={"Content-Type": "application/json"})
    assert r.status_code == 413, r.text


async def test_normal_govde_sinir_altinda_calisir(client: AsyncClient) -> None:
    r = await client.post("/api/auth/login", json={"tenant_slug": "yok", "email": "a@example.com", "password": "x"})
    assert r.status_code == 401, r.text
