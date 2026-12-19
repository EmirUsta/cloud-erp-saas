from __future__ import annotations

import uuid

from httpx import AsyncClient

from app.core.db import get_sessionmaker
from app.modules.identity import service as identity_service
from tests.conftest import musavir_eposta_dogrula

PAROLA = "supersecret1"


async def _giris_ve_cerez(client: AsyncClient, email: str) -> dict:
    r = await client.post("/api/musavir/auth/login", json={"email": email, "password": PAROLA})
    assert r.status_code == 200, r.text
    giris = {
        "access_token": r.json()["access_token"],
        "refresh_token": r.cookies.get("erp_m_refresh"),
        "csrf": r.cookies.get("erp_csrf"),
    }
    client.cookies.clear()
    return giris


def _email(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"


async def _aktif_musavir(client: AsyncClient, make_tenant, prefix: str) -> tuple[dict, dict, dict, str, dict]:
    t = await make_tenant(prefix)
    email = _email(prefix)
    davet = await client.post("/api/musavir-davet", json={"email": email}, headers=t["headers"])
    assert davet.status_code == 201, davet.text
    kayit = await client.post(
        "/api/musavir/auth/register", json={"email": email, "password": PAROLA, "ad": "Musavir"}
    )
    assert kayit.status_code == 201, kayit.text
    await musavir_eposta_dogrula(email)
    giris = await _giris_ve_cerez(client, email)
    mh = {"Authorization": f"Bearer {giris['access_token']}"}
    kabul = await client.post("/api/musavir/davetler/kabul", json={"kod": davet.json()["kod"]}, headers=mh)
    assert kabul.status_code == 204, kabul.text
    firmalar = (await client.get("/api/musavir/firmalar", headers=mh)).json()
    tid = next(f["tenant_id"] for f in firmalar if f["slug"] == t["slug"])
    tt = await client.post(f"/api/musavir/firmalar/{tid}/token", headers=mh)
    assert tt.status_code == 200, tt.text
    tenant_h = {"Authorization": f"Bearer {tt.json()['access_token']}"}
    return t, mh, tenant_h, tid, {"email": email}


async def test_kontrol_logout_all_firma_tenant_tokenini_de_gecersiz_kilar(client: AsyncClient, make_tenant) -> None:
    _, mh, tenant_h, _, _ = await _aktif_musavir(client, make_tenant, "surum-lo")
    assert (await client.get("/api/cari", headers=tenant_h)).status_code == 200
    assert (await client.post("/api/musavir/auth/logout-all", headers=mh)).status_code == 204
    assert (await client.get("/api/cari", headers=tenant_h)).status_code == 401
    assert (await client.get("/api/musavir/firmalar", headers=mh)).status_code == 401


async def test_kontrol_parola_degisimi_firma_tenant_tokenini_gecersiz_kilar(
    client: AsyncClient, make_tenant
) -> None:
    _, mh, tenant_h, tid, _ = await _aktif_musavir(client, make_tenant, "surum-pw")
    yeni = "yenisifre123"
    degisim = await client.post(
        "/api/musavir/auth/change-password",
        json={"old_password": PAROLA, "new_password": yeni},
        headers=mh,
    )
    assert degisim.status_code == 200, degisim.text
    assert (await client.get("/api/cari", headers=tenant_h)).status_code == 401
    yeni_mh = {"Authorization": f"Bearer {degisim.json()['access_token']}"}
    yeni_tt = await client.post(f"/api/musavir/firmalar/{tid}/token", headers=yeni_mh)
    assert yeni_tt.status_code == 200, yeni_tt.text
    yeni_h = {"Authorization": f"Bearer {yeni_tt.json()['access_token']}"}
    assert (await client.get("/api/cari", headers=yeni_h)).status_code == 200


async def test_kontrol_logout_all_sonrasi_yeniden_giris_yeni_surumle_calisir(
    client: AsyncClient, make_tenant
) -> None:
    _, mh, _, tid, ctx = await _aktif_musavir(client, make_tenant, "surum-yg")
    assert (await client.post("/api/musavir/auth/logout-all", headers=mh)).status_code == 204
    giris = await _giris_ve_cerez(client, ctx["email"])
    yeni_mh = {"Authorization": f"Bearer {giris['access_token']}"}
    assert (await client.get("/api/musavir/firmalar", headers=yeni_mh)).status_code == 200
    tt = await client.post(f"/api/musavir/firmalar/{tid}/token", headers=yeni_mh)
    assert tt.status_code == 200, tt.text
    assert (
        await client.get("/api/cari", headers={"Authorization": f"Bearer {tt.json()['access_token']}"})
    ).status_code == 200


async def test_kontrol_iptal_edilmis_firmaya_musavir_davet_kabulu_403(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("surum-iptal-musavir")
    email = _email("surum-iptal-musavir")
    davet = await client.post("/api/musavir-davet", json={"email": email}, headers=t["headers"])
    assert davet.status_code == 201, davet.text
    iptal = await client.post(
        "/api/hesap/iptal", json={"parola": t["password"], "gerekce": "test"}, headers=t["headers"]
    )
    assert iptal.status_code == 200, iptal.text
    kayit = await client.post(
        "/api/musavir/auth/register", json={"email": email, "password": PAROLA, "ad": "Musavir"}
    )
    assert kayit.status_code == 201, kayit.text
    await musavir_eposta_dogrula(email)
    giris = await _giris_ve_cerez(client, email)
    mh = {"Authorization": f"Bearer {giris['access_token']}"}
    kabul = await client.post("/api/musavir/davetler/kabul", json={"kod": davet.json()["kod"]}, headers=mh)
    assert kabul.status_code == 403, kabul.text
    firmalar = (await client.get("/api/musavir/firmalar", headers=mh)).json()
    assert all(f["slug"] != t["slug"] for f in firmalar)


async def test_kontrol_iptal_sonrasi_parola_sifirlama_calisir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("surum-iptal-pw")
    iptal = await client.post(
        "/api/hesap/iptal", json={"parola": t["password"], "gerekce": "test"}, headers=t["headers"]
    )
    assert iptal.status_code == 200, iptal.text
    async with get_sessionmaker()() as session:
        async with session.begin():
            issued = await identity_service.request_password_reset(session, t["slug"], t["email"])
    assert issued is not None
    _, raw = issued
    yeni = "yenisifre123"
    async with get_sessionmaker()() as session:
        async with session.begin():
            await identity_service.confirm_password_reset(session, raw, yeni)
    giris = await client.post(
        "/api/auth/login", json={"tenant_slug": t["slug"], "email": t["email"], "password": yeni}
    )
    assert giris.status_code == 200, giris.text
    veri = await client.get("/api/hesap/durum", headers={"Authorization": f"Bearer {giris.json()['access_token']}"})
    assert veri.status_code == 200, veri.text


def _kullanici_siniri(monkeypatch, n: int) -> None:
    from dataclasses import replace

    from app.modules.abonelik import planlar

    monkeypatch.setitem(planlar.PLANLAR, planlar.DENEME_PLANI, replace(planlar.PLANLAR[planlar.DENEME_PLANI], kullanici=n))


async def test_kontrol_kullanici_limitinde_davette_402(client: AsyncClient, make_tenant, monkeypatch) -> None:
    t = await make_tenant("surum-limit")
    _kullanici_siniri(monkeypatch, 1)
    r = await client.post(
        "/api/kullanicilar/davet", json={"email": _email("limit"), "rol": "satis"}, headers=t["headers"]
    )
    assert r.status_code == 402, r.text


async def test_kontrol_davet_kabulunde_limit_asilirsa_402(client: AsyncClient, make_tenant, monkeypatch) -> None:
    t = await make_tenant("surum-limit-kabul")
    _kullanici_siniri(monkeypatch, 5)
    davet = await client.post(
        "/api/kullanicilar/davet", json={"email": _email("limit-kabul"), "rol": "satis"}, headers=t["headers"]
    )
    assert davet.status_code == 201, davet.text
    _kullanici_siniri(monkeypatch, 1)
    kabul = await client.post(
        "/api/auth/davet-kabul",
        json={"kod": davet.json()["kod"], "ad": "Fazla", "parola": PAROLA},
    )
    assert kabul.status_code == 402, kabul.text
