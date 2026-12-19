from __future__ import annotations

import asyncio
import uuid
from datetime import timedelta

import jwt
import pytest
from httpx import AsyncClient
from pydantic import ValidationError

from app.core import oturum as oturum_mod
from app.core.config import Settings, get_settings
from app.main import create_app
from tests.conftest import cerez_degeri, yenileme_basliklari

YARIS_KODU = {"detail": "Oturum yenileniyor, tekrar deneyin", "kod": "yenileme_yarisi"}


def _saat_ilerlet(monkeypatch: pytest.MonkeyPatch, saniye: int) -> None:
    gercek = oturum_mod._simdi
    monkeypatch.setattr(oturum_mod, "_simdi", lambda: gercek() + timedelta(seconds=saniye))


def _giris_basliklari(resp, ad: str) -> str | None:
    for baslik in resp.headers.get_list("set-cookie"):
        if baslik.startswith(f"{ad}="):
            return baslik
    return None


async def _giris(client: AsyncClient, t: dict):
    resp = await client.post(
        "/api/auth/login",
        json={"tenant_slug": t["slug"], "email": t["email"], "password": t["password"]},
    )
    assert resp.status_code == 200, resp.text
    return resp


async def test_refresh_yaris_penceresinde_yeniden_kullanim_409_ve_aile_acik(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r1, c1 = t["refresh"], t["csrf"]
    ilk = await client.post("/api/auth/refresh", headers=yenileme_basliklari(t, refresh=r1, csrf=c1))
    assert ilk.status_code == 200, ilk.text
    r2, c2 = cerez_degeri(ilk, "erp_refresh"), cerez_degeri(ilk, "erp_csrf")
    assert r2 and r2 != r1

    tekrar = await client.post("/api/auth/refresh", headers=yenileme_basliklari(t, refresh=r1, csrf=c1))
    assert tekrar.status_code == 409
    assert tekrar.json() == YARIS_KODU
    assert not any(b.startswith("erp_refresh=") for b in tekrar.headers.get_list("set-cookie"))

    aile_yeni = await client.post("/api/auth/refresh", headers=yenileme_basliklari(t, refresh=r2, csrf=c2))
    assert aile_yeni.status_code == 200, aile_yeni.text


async def test_refresh_yaris_penceresi_disinda_yeniden_kullanim_aileyi_iptal_eder(
    client: AsyncClient, make_tenant, monkeypatch: pytest.MonkeyPatch
) -> None:
    t = await make_tenant()
    r1, c1 = t["refresh"], t["csrf"]
    ilk = await client.post("/api/auth/refresh", headers=yenileme_basliklari(t, refresh=r1, csrf=c1))
    assert ilk.status_code == 200, ilk.text
    r2, c2 = cerez_degeri(ilk, "erp_refresh"), cerez_degeri(ilk, "erp_csrf")

    _saat_ilerlet(monkeypatch, 30)
    ikinci = await client.post("/api/auth/refresh", headers=yenileme_basliklari(t, refresh=r1, csrf=c1))
    assert ikinci.status_code == 401

    aile_yeni = await client.post("/api/auth/refresh", headers=yenileme_basliklari(t, refresh=r2, csrf=c2))
    assert aile_yeni.status_code == 401


async def test_halef_kullanildiktan_sonra_eski_token_aileyi_iptal_eder(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r1, c1 = t["refresh"], t["csrf"]
    ilk = await client.post("/api/auth/refresh", headers=yenileme_basliklari(t, refresh=r1, csrf=c1))
    assert ilk.status_code == 200, ilk.text
    r2, c2 = cerez_degeri(ilk, "erp_refresh"), cerez_degeri(ilk, "erp_csrf")
    ikinci = await client.post("/api/auth/refresh", headers=yenileme_basliklari(t, refresh=r2, csrf=c2))
    assert ikinci.status_code == 200, ikinci.text
    r3, c3 = cerez_degeri(ikinci, "erp_refresh"), cerez_degeri(ikinci, "erp_csrf")

    tekrar = await client.post("/api/auth/refresh", headers=yenileme_basliklari(t, refresh=r1, csrf=c1))
    assert tekrar.status_code == 401
    assert (
        await client.post("/api/auth/refresh", headers=yenileme_basliklari(t, refresh=r3, csrf=c3))
    ).status_code == 401


async def test_eszamanli_iki_yenileme_aileyi_oldurmez(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r1, c1 = t["refresh"], t["csrf"]
    yanitlar = await asyncio.gather(
        client.post("/api/auth/refresh", headers=yenileme_basliklari(t, refresh=r1, csrf=c1)),
        client.post("/api/auth/refresh", headers=yenileme_basliklari(t, refresh=r1, csrf=c1)),
    )
    assert sorted(y.status_code for y in yanitlar) == [200, 409]
    kazanan = next(y for y in yanitlar if y.status_code == 200)
    yaris = next(y for y in yanitlar if y.status_code == 409)
    assert yaris.json() == YARIS_KODU
    assert not any(b.startswith("erp_refresh=") for b in yaris.headers.get_list("set-cookie"))
    r2, c2 = cerez_degeri(kazanan, "erp_refresh"), cerez_degeri(kazanan, "erp_csrf")
    assert (await client.post("/api/auth/refresh", headers=yenileme_basliklari(t, refresh=r2, csrf=c2))).status_code == 200


async def test_logout_sonrasi_refresh_401(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cikis = await client.post("/api/auth/logout", headers=yenileme_basliklari(t))
    assert cikis.status_code == 204
    cikis_cerez = _giris_basliklari(cikis, "erp_refresh")
    assert cikis_cerez is not None and "Max-Age=0" in cikis_cerez
    assert (await client.post("/api/auth/refresh", headers=yenileme_basliklari(t))).status_code == 401


async def test_logout_all_tum_refresh_jetonlarini_iptal_eder(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    ikinci = await _giris(client, t)
    r_ikinci = cerez_degeri(ikinci, "erp_refresh")
    c_ikinci = cerez_degeri(ikinci, "erp_csrf")
    cikis = await client.post("/api/auth/logout-all", headers=t["headers"])
    assert cikis.status_code == 204
    assert (
        await client.post("/api/auth/refresh", headers=yenileme_basliklari(t, refresh=t["refresh"], csrf=t["csrf"]))
    ).status_code == 401
    assert (
        await client.post("/api/auth/refresh", headers=yenileme_basliklari(t, refresh=r_ikinci, csrf=c_ikinci))
    ).status_code == 401


async def test_giris_cerezleri_guvenlik_bayraklariyla_yazilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    giris = await _giris(client, t)
    refresh = _giris_basliklari(giris, "erp_refresh")
    assert refresh is not None
    bayraklar = refresh.lower()
    assert "httponly" in bayraklar
    assert "samesite=strict" in bayraklar
    assert "path=/api/auth" in bayraklar
    csrf = _giris_basliklari(giris, "erp_csrf")
    assert csrf is not None
    csrf_bayraklar = csrf.lower()
    assert "httponly" not in csrf_bayraklar
    assert "samesite=strict" in csrf_bayraklar
    assert "path=/;" in csrf_bayraklar or csrf_bayraklar.endswith("path=/")


async def test_giris_govdesi_yalniz_access_token_icerir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    govde = (await _giris(client, t)).json()
    assert set(govde) == {"access_token", "token_type"}
    assert govde["token_type"] == "bearer"


async def test_csrf_basligi_olmadan_refresh_ve_logout_403(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cerezli = {"Cookie": f"erp_refresh={t['refresh']}; erp_csrf={t['csrf']}"}
    assert (await client.post("/api/auth/refresh", headers=cerezli)).status_code == 403
    assert (await client.post("/api/auth/logout", headers=cerezli)).status_code == 403
    yanlis = {**cerezli, "X-CSRF-Token": "yanlis-deger"}
    assert (await client.post("/api/auth/refresh", headers=yanlis)).status_code == 403
    dogru = await client.post("/api/auth/refresh", headers=yenileme_basliklari(t))
    assert dogru.status_code == 200


async def test_refresh_cerezsiz_401(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    yanit = await client.post(
        "/api/auth/refresh", headers={"X-CSRF-Token": t["csrf"], "Cookie": f"erp_csrf={t['csrf']}"}
    )
    assert yanit.status_code == 401


async def test_access_token_15_dakika(make_tenant) -> None:
    t = await make_tenant()
    claims = jwt.decode(t["tokens"]["access_token"], get_settings().jwt_secret, algorithms=["HS256"])
    assert claims["exp"] - claims["iat"] == 15 * 60


async def test_kayit_yaniti_yeni_eposta_icin_genel(client: AsyncClient) -> None:
    slug = f"yeni-{uuid.uuid4().hex[:10]}"
    yanit = await client.post(
        "/api/auth/register",
        json={
            "tenant_name": slug,
            "tenant_slug": slug,
            "email": f"{slug}@example.com",
            "password": "supersecret1",
        },
    )
    assert yanit.status_code == 201
    assert yanit.json() == {
        "mesaj": "Kayıt alındı. E-posta adresinize gönderilen bağlantıyla hesabınızı doğrulayın."
    }
    assert "access_token" not in yanit.json()


async def test_kayitli_eposta_yeni_firma_acmaz(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    yeni_slug = f"yeni-{uuid.uuid4().hex[:10]}"
    yanit = await client.post(
        "/api/auth/register",
        json={
            "tenant_name": yeni_slug,
            "tenant_slug": yeni_slug,
            "email": t["email"],
            "password": "supersecret1",
        },
    )
    assert yanit.status_code == 201
    assert yanit.json()["mesaj"].startswith("Kayıt alındı.")
    giris = await client.post(
        "/api/auth/login",
        json={"tenant_slug": yeni_slug, "email": t["email"], "password": "supersecret1"},
    )
    assert giris.status_code == 401


async def test_slug_cakismasi_genel_mesaj(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    yanit = await client.post(
        "/api/auth/register",
        json={
            "tenant_name": "x",
            "tenant_slug": t["slug"],
            "email": f"baska-{uuid.uuid4().hex[:6]}@example.com",
            "password": "supersecret1",
        },
    )
    assert yanit.status_code == 409
    assert yanit.json() == {"detail": "Bu firma kısa adı kullanılamıyor, başka bir ad deneyin."}


async def test_dogrulanmamis_kullanici_giris_403_kodla(client: AsyncClient) -> None:
    slug = f"dgr-{uuid.uuid4().hex[:10]}"
    email = f"dgr@{slug}.example.com"
    await client.post(
        "/api/auth/register",
        json={"tenant_name": slug, "tenant_slug": slug, "email": email, "password": "supersecret1"},
    )
    yanit = await client.post(
        "/api/auth/login", json={"tenant_slug": slug, "email": email, "password": "supersecret1"}
    )
    assert yanit.status_code == 403
    assert yanit.json() == {"detail": "E-posta adresiniz doğrulanmadı", "kod": "eposta_dogrulanmadi"}


async def test_gelistirme_ucu_uretimde_yok(monkeypatch: pytest.MonkeyPatch) -> None:
    assert "/api/dev/eposta-dogrula" in create_app().openapi()["paths"]
    monkeypatch.setattr(get_settings(), "app_env", "production")
    assert "/api/dev/eposta-dogrula" not in create_app().openapi()["paths"]


def test_uretimde_guvensiz_cerez_reddedilir() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            jwt_secret="a" * 40,
            app_env="production",
            cerez_secure=False,
            email_backend="disabled",
        )
    Settings(
        _env_file=None,
        jwt_secret="a" * 40,
        app_env="development",
        cerez_secure=False,
        email_backend="disabled",
    )
