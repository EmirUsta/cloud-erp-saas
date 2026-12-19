from __future__ import annotations

import asyncio
import uuid
from datetime import timedelta

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core import oturum as oturum_mod
from app.core.config import get_settings
from app.modules.musavir import router as musavir_router
from tests.test_musavir import (  # noqa: F401
    MUSAVIR_CEREZ,
    MUSAVIR_CSRF_CEREZ,
    _h,
    make_musavir,
    musavir_giris,
    musavir_yenile,
)

PAROLA = "supersecret1"
KAYIT_MESAJI = "Kayıt alındı. E-posta adresinize gönderilen bağlantıyla hesabınızı doğrulayın."


@pytest_asyncio.fixture
async def eposta_kayitlari(monkeypatch) -> list[tuple[str, str, str]]:
    kayitlar: list[tuple[str, str, str]] = []

    async def kaydet(to: str, subject: str, body: str) -> None:
        kayitlar.append((to, subject, body))

    monkeypatch.setattr(musavir_router, "safe_send", kaydet)
    return kayitlar


async def _eposta_dogrulamasini_geri_al(email: str) -> None:
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        async with engine.begin() as c:
            await c.execute(
                text("UPDATE musavirler SET email_verified_at = NULL WHERE email = :e"), {"e": email.lower()}
            )
    finally:
        await engine.dispose()


async def test_login_refresh_cerezi_ve_govde_sozlesmesi(client: AsyncClient, make_musavir) -> None:
    m = await make_musavir()
    r = await client.post("/api/musavir/auth/login", json={"email": m["email"], "password": PAROLA})
    assert r.status_code == 200, r.text
    assert set(r.json()) == {"access_token", "token_type"}
    assert "refresh_token" not in r.json()
    cerez = next(c for c in r.headers.get_list("set-cookie") if c.startswith(f"{MUSAVIR_CEREZ}="))
    assert "HttpOnly" in cerez and "Path=/api/musavir/auth" in cerez and "samesite=strict" in cerez.lower()
    assert r.cookies.get(MUSAVIR_CSRF_CEREZ)
    client.cookies.clear()


async def test_refresh_donusumu_ve_yaris_penceresinde_tekrar_kullanim(client: AsyncClient, make_musavir) -> None:
    m = await make_musavir()
    giris = await musavir_giris(client, m["email"])
    ilk = await musavir_yenile(client, giris["refresh_token"], giris["csrf"])
    assert ilk.status_code == 200, ilk.text
    assert ilk.json()["access_token"] and set(ilk.json()) == {"access_token", "token_type"}
    yeni = ilk.cookies.get(MUSAVIR_CEREZ)
    assert yeni and yeni != giris["refresh_token"]
    assert (await client.get("/api/musavir/me", headers=_h(ilk.json()["access_token"]))).status_code == 200

    tekrar = await musavir_yenile(client, giris["refresh_token"], giris["csrf"])
    assert tekrar.status_code == 409
    assert tekrar.json() == {"detail": "Oturum yenileniyor, tekrar deneyin", "kod": "yenileme_yarisi"}
    assert (await musavir_yenile(client, yeni, giris["csrf"])).status_code == 200


async def test_refresh_yaris_penceresi_disinda_tekrar_kullanim_aileyi_iptal_eder(
    client: AsyncClient, make_musavir, monkeypatch: pytest.MonkeyPatch
) -> None:
    m = await make_musavir()
    giris = await musavir_giris(client, m["email"])
    ilk = await musavir_yenile(client, giris["refresh_token"], giris["csrf"])
    assert ilk.status_code == 200, ilk.text
    yeni = ilk.cookies.get(MUSAVIR_CEREZ)

    gercek = oturum_mod._simdi
    monkeypatch.setattr(oturum_mod, "_simdi", lambda: gercek() + timedelta(seconds=30))
    tekrar = await musavir_yenile(client, giris["refresh_token"], giris["csrf"])
    assert tekrar.status_code == 401
    assert (await musavir_yenile(client, yeni, giris["csrf"])).status_code == 401


async def test_musavir_eszamanli_iki_yenileme_409_uretir_aile_acik_kalir(client: AsyncClient, make_musavir) -> None:
    m = await make_musavir()
    giris = await musavir_giris(client, m["email"])
    istek = {"cookies": {MUSAVIR_CEREZ: giris["refresh_token"], MUSAVIR_CSRF_CEREZ: giris["csrf"]}}
    basliklar = {"X-CSRF-Token": giris["csrf"]}
    yanitlar = await asyncio.gather(
        client.post("/api/musavir/auth/refresh", headers=basliklar, **istek),
        client.post("/api/musavir/auth/refresh", headers=basliklar, **istek),
    )
    client.cookies.clear()
    assert sorted(y.status_code for y in yanitlar) == [200, 409]
    kazanan = next(y for y in yanitlar if y.status_code == 200)
    yaris = next(y for y in yanitlar if y.status_code == 409)
    assert yaris.json() == {"detail": "Oturum yenileniyor, tekrar deneyin", "kod": "yenileme_yarisi"}
    assert not any(b.startswith(f"{MUSAVIR_CEREZ}=") for b in yaris.headers.get_list("set-cookie"))
    yeni = kazanan.cookies.get(MUSAVIR_CEREZ)
    assert (await musavir_yenile(client, yeni, giris["csrf"])).status_code == 200


async def test_refresh_csrf_olmadan_403(client: AsyncClient, make_musavir) -> None:
    m = await make_musavir()
    giris = await musavir_giris(client, m["email"])
    r = await client.post(
        "/api/musavir/auth/refresh", cookies={MUSAVIR_CEREZ: giris["refresh_token"], MUSAVIR_CSRF_CEREZ: giris["csrf"]}
    )
    assert r.status_code == 403
    uyumsuz = await client.post(
        "/api/musavir/auth/refresh",
        cookies={MUSAVIR_CEREZ: giris["refresh_token"], MUSAVIR_CSRF_CEREZ: giris["csrf"]},
        headers={"X-CSRF-Token": "baska-deger"},
    )
    assert uyumsuz.status_code == 403
    client.cookies.clear()
    assert (await musavir_yenile(client, giris["refresh_token"], giris["csrf"])).status_code == 200


async def test_refresh_cerezsiz_401_ve_cerez_silinir(client: AsyncClient, make_musavir) -> None:
    m = await make_musavir()
    giris = await musavir_giris(client, m["email"])
    r = await client.post(
        "/api/musavir/auth/refresh",
        cookies={MUSAVIR_CSRF_CEREZ: giris["csrf"]},
        headers={"X-CSRF-Token": giris["csrf"]},
    )
    assert r.status_code == 401
    assert any(c.startswith(f"{MUSAVIR_CEREZ}=") for c in r.headers.get_list("set-cookie"))
    client.cookies.clear()


async def test_logout_sonrasi_refresh_401(client: AsyncClient, make_musavir) -> None:
    m = await make_musavir()
    giris = await musavir_giris(client, m["email"])
    assert (await client.post("/api/musavir/auth/logout")).status_code == 403
    r = await client.post(
        "/api/musavir/auth/logout",
        cookies={MUSAVIR_CEREZ: giris["refresh_token"], MUSAVIR_CSRF_CEREZ: giris["csrf"]},
        headers={"X-CSRF-Token": giris["csrf"]},
    )
    assert r.status_code == 204
    client.cookies.clear()
    assert (await musavir_yenile(client, giris["refresh_token"], giris["csrf"])).status_code == 401


async def test_logout_all_refresh_oturumlarini_kapatir(client: AsyncClient, make_musavir) -> None:
    m = await make_musavir()
    giris = await musavir_giris(client, m["email"])
    r = await musavir_yenile(client, giris["refresh_token"], giris["csrf"])
    yeni = r.cookies.get(MUSAVIR_CEREZ)
    assert (await client.post("/api/musavir/auth/logout-all", headers=_h(giris["access_token"]))).status_code == 204
    assert (await musavir_yenile(client, yeni, giris["csrf"])).status_code == 401
    assert (await musavir_yenile(client, giris["refresh_token"], giris["csrf"])).status_code == 401


async def test_dogrulanmamis_login_403_kod(client: AsyncClient, make_musavir) -> None:
    m = await make_musavir(verified=False)
    r = await client.post("/api/musavir/auth/login", json={"email": m["email"], "password": PAROLA})
    assert r.status_code == 403
    assert r.json() == {"detail": "E-posta adresiniz doğrulanmadı", "kod": "eposta_dogrulanmadi"}


async def test_dogrulamasi_geri_alinan_musavirin_refresh_403_kod(client: AsyncClient, make_musavir) -> None:
    m = await make_musavir()
    giris = await musavir_giris(client, m["email"])
    await _eposta_dogrulamasini_geri_al(m["email"])
    r = await musavir_yenile(client, giris["refresh_token"], giris["csrf"])
    assert r.status_code == 403
    assert r.json() == {"detail": "E-posta adresiniz doğrulanmadı", "kod": "eposta_dogrulanmadi"}
    r = await client.post("/api/musavir/auth/login", json={"email": m["email"], "password": PAROLA})
    assert r.status_code == 403 and r.json()["kod"] == "eposta_dogrulanmadi"


async def test_kayit_mevcut_ve_yeni_eposta_icin_ayni_yanit(
    client: AsyncClient, make_musavir, eposta_kayitlari
) -> None:
    mevcut = await make_musavir()
    eposta_kayitlari.clear()
    yeni_email = f"yeni-{uuid.uuid4().hex[:10]}@example.com"
    govde_yeni = {"email": yeni_email, "password": PAROLA, "ad": "Yeni"}
    govde_mevcut = {"email": mevcut["email"], "password": "baskaparola1", "ad": "Baska"}

    yeni = await client.post("/api/musavir/auth/register", json=govde_yeni)
    eski = await client.post("/api/musavir/auth/register", json=govde_mevcut)

    assert yeni.status_code == 201 and eski.status_code == 201
    assert yeni.json() == eski.json() == {"mesaj": KAYIT_MESAJI}
    assert "access_token" not in yeni.json() and "refresh_token" not in yeni.json()
    assert not yeni.headers.get_list("set-cookie") and not eski.headers.get_list("set-cookie")

    alicilar = [kayit[0] for kayit in eposta_kayitlari]
    assert yeni_email in alicilar and mevcut["email"] in alicilar
    bilgi = next(kayit for kayit in eposta_kayitlari if kayit[0] == mevcut["email"])
    assert "doğrulama" not in bilgi[2].lower() and "sıfırlayın" in bilgi[2]


async def test_mevcut_hesapla_kayit_yeni_hesap_olusturmaz(client: AsyncClient, make_musavir) -> None:
    mevcut = await make_musavir()
    r = await client.post(
        "/api/musavir/auth/register", json={"email": mevcut["email"].upper(), "password": "baskaparola1", "ad": "X"}
    )
    assert r.status_code == 201
    giris = await client.post("/api/musavir/auth/login", json={"email": mevcut["email"], "password": PAROLA})
    assert giris.status_code == 200
    client.cookies.clear()


async def test_firma_giris_tokeni_degismez(client: AsyncClient, make_tenant, make_musavir) -> None:
    t = await make_tenant("oturum-firma")
    m = await make_musavir()
    davet = await client.post("/api/musavir-davet", json={"email": m["email"]}, headers=t["headers"])
    assert davet.status_code == 201, davet.text
    kabul = await client.post(
        "/api/musavir/davetler/kabul", json={"kod": davet.json()["kod"]}, headers=m["headers"]
    )
    assert kabul.status_code == 204, kabul.text
    giris = await musavir_giris(client, m["email"])
    firmalar = (await client.get("/api/musavir/firmalar", headers=_h(giris["access_token"]))).json()
    tid = next(f["tenant_id"] for f in firmalar if f["slug"] == t["slug"])
    tt = await client.post(f"/api/musavir/firmalar/{tid}/token", headers=_h(giris["access_token"]))
    assert tt.status_code == 200, tt.text
    assert set(tt.json()) == {"access_token", "token_type", "expires_in", "tenant_id"}
    assert (await client.get("/api/cari", headers=_h(tt.json()["access_token"]))).status_code == 200


async def test_sifre_degisimi_eski_refresh_oturumlarini_kapatir(client: AsyncClient, make_musavir) -> None:
    m = await make_musavir()
    giris = await musavir_giris(client, m["email"])
    r = await client.post(
        "/api/musavir/auth/change-password",
        json={"old_password": PAROLA, "new_password": "yenisifre123"},
        headers=_h(giris["access_token"]),
    )
    assert r.status_code == 200, r.text
    assert set(r.json()) == {"access_token", "token_type"}
    assert (await musavir_yenile(client, giris["refresh_token"], giris["csrf"])).status_code == 401
    yeni = r.cookies.get(MUSAVIR_CEREZ)
    assert yeni
    client.cookies.clear()
    ok = await musavir_yenile(client, yeni, giris["csrf"])
    assert ok.status_code == 200, ok.text


async def test_firma_ve_musavir_csrf_cerezleri_birbirini_ezmez(client: AsyncClient, make_tenant, make_musavir) -> None:
    t = await make_tenant("csrfcak")
    m = await make_musavir()
    client.cookies.clear()
    firma = await client.post(
        "/api/auth/login", json={"tenant_slug": t["slug"], "email": t["email"], "password": t["password"]}
    )
    assert firma.status_code == 200, firma.text
    musavir = await client.post("/api/musavir/auth/login", json={"email": m["email"], "password": PAROLA})
    assert musavir.status_code == 200, musavir.text
    assert client.cookies.get("erp_csrf") and client.cookies.get("erp_m_csrf")
    firma_yenile = await client.post(
        "/api/auth/refresh", headers={"X-CSRF-Token": client.cookies.get("erp_csrf")}
    )
    assert firma_yenile.status_code == 200, firma_yenile.text
    musavir_yenile_yaniti = await client.post(
        "/api/musavir/auth/refresh", headers={"X-CSRF-Token": client.cookies.get("erp_m_csrf")}
    )
    assert musavir_yenile_yaniti.status_code == 200, musavir_yenile_yaniti.text
    client.cookies.clear()
