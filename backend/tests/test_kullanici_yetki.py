from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import text

from app.core.authz import YETKI_YOK
from app.core.config import get_settings
from app.core.db import get_sessionmaker, set_tenant
from app.modules.identity.email_tokens import hash_token

TUMU = {"yonetici", "muhasebe", "satis", "salt_okunur"}
TICARI = {"yonetici", "muhasebe", "satis"}
MUHASEBE_VE_USTU = {"yonetici", "muhasebe"}
YONETICI_ROL = {"yonetici"}

CARI = {"unvan": "Yetki Test AS", "vergi_no": None, "tip": "musteri", "telefon": "555", "email": "a@b.co"}

YAZMA_MATRISI: list[tuple[str, str, object, set[str]]] = [
    ("POST", "/api/cari", CARI, TICARI),
    ("POST", "/api/fatura", {}, TICARI),
    ("POST", "/api/kasa/tahsilat", {}, TICARI),
    ("POST", "/api/kasa/odeme", {}, MUHASEBE_VE_USTU),
    ("POST", "/api/kasa/hesaplar", {}, MUHASEBE_VE_USTU),
    ("POST", "/api/stok/duzeltme", {}, MUHASEBE_VE_USTU),
    ("POST", "/api/banka/satirlar/toplu-onayla", {}, MUHASEBE_VE_USTU),
    ("POST", "/api/cek", {}, MUHASEBE_VE_USTU),
    ("POST", "/api/doviz/firma-kurlari", {}, MUHASEBE_VE_USTU),
    ("PUT", "/api/efatura/firma-profili", {}, MUHASEBE_VE_USTU),
    ("POST", "/api/efatura/fatura/00000000-0000-0000-0000-000000000000/gonder", {}, TICARI),
    ("POST", "/api/muhasebe/hesaplar", {}, MUHASEBE_VE_USTU),
    ("PUT", "/api/muhasebe/kilit", {}, MUHASEBE_VE_USTU),
    ("POST", "/api/muhasebe/fisler", {}, MUHASEBE_VE_USTU),
    ("POST", "/api/musavir-davet", {}, MUHASEBE_VE_USTU),
    ("POST", "/api/kullanicilar/davet", {}, YONETICI_ROL),
]

OKUMA_MATRISI: list[tuple[str, str, set[str]]] = [
    ("GET", "/api/cari", TUMU),
    ("GET", "/api/muhasebe/fisler", TUMU),
    ("GET", "/api/rapor/satis-ozeti", TUMU),
    ("GET", "/api/kullanicilar", YONETICI_ROL),
    ("GET", "/api/musavir-davet", MUHASEBE_VE_USTU),
]


def _email(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"


async def _davet_et(client: AsyncClient, headers: dict, email: str, rol: str) -> str:
    r = await client.post("/api/kullanicilar/davet", json={"email": email, "rol": rol}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["kod"]


async def _kabul_ve_giris(client: AsyncClient, tenant: dict, kod: str, email: str) -> tuple[dict, str]:
    parola = "supersecret1"
    r = await client.post(
        "/api/auth/davet-kabul", json={"kod": kod, "ad": "Davetli", "parola": parola}
    )
    assert r.status_code == 201, r.text
    assert (await client.post("/api/dev/eposta-dogrula", json={"email": email})).status_code == 204
    login = await client.post(
        "/api/auth/login",
        json={"tenant_slug": tenant["slug"], "email": email, "password": parola},
    )
    assert login.status_code == 200, login.text
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    me = await client.get("/api/auth/me", headers=headers)
    return headers, me.json()["id"]


async def _kullanici_olustur(client: AsyncClient, tenant: dict, rol: str) -> tuple[dict, str, str]:
    email = _email(rol.replace("_", "-"))
    kod = await _davet_et(client, tenant["headers"], email, rol)
    headers, uid = await _kabul_ve_giris(client, tenant, kod, email)
    return headers, uid, email


@pytest.fixture
async def roller(client: AsyncClient, make_tenant) -> dict:
    t = await make_tenant("rol")
    out = {"yonetici": t["headers"]}
    for rol in ("muhasebe", "satis", "salt_okunur"):
        out[rol], _, _ = await _kullanici_olustur(client, t, rol)
    out["tenant"] = t
    return out


@pytest.mark.parametrize("metot,yol,govde,izinli", YAZMA_MATRISI, ids=lambda v: v if isinstance(v, str) else None)
async def test_yazma_matrisi(client: AsyncClient, roller: dict, metot, yol, govde, izinli) -> None:
    for rol, headers in roller.items():
        if rol == "tenant":
            continue
        r = await client.request(metot, yol, json=govde, headers=headers)
        if rol in izinli:
            assert r.status_code != 403, f"{rol} {metot} {yol} -> {r.status_code} {r.text}"
        else:
            assert r.status_code == 403, f"{rol} {metot} {yol} -> {r.status_code} {r.text}"
            assert r.json()["detail"] == YETKI_YOK


@pytest.mark.parametrize("metot,yol,izinli", OKUMA_MATRISI)
async def test_okuma_serbest_ama_kisitli_modul_listesi(client: AsyncClient, roller: dict, metot, yol, izinli) -> None:
    for rol, headers in roller.items():
        if rol == "tenant":
            continue
        r = await client.request(metot, yol, headers=headers)
        if rol in izinli:
            assert r.status_code == 200, f"{rol} {yol} -> {r.status_code} {r.text}"
        else:
            assert r.status_code in (403, 200), f"{rol} {yol} -> {r.status_code}"
            if yol == "/api/kullanicilar":
                assert r.status_code == 403


async def test_salt_okunur_yalniz_get_yapabilir(client: AsyncClient, roller: dict) -> None:
    h = roller["salt_okunur"]
    assert (await client.get("/api/cari", headers=h)).status_code == 200
    assert (await client.post("/api/cari", json=CARI, headers=h)).status_code == 403
    assert (await client.get("/api/kullanicilar", headers=h)).status_code == 403
    assert (await client.post("/api/kullanicilar/davet", json={"email": _email("x"), "rol": "satis"}, headers=h)).status_code == 403


async def test_satis_kullanici_yonetimi_goremez(client: AsyncClient, roller: dict) -> None:
    h = roller["satis"]
    assert (await client.get("/api/kullanicilar", headers=h)).status_code == 403
    r = await client.patch(f"/api/kullanicilar/{uuid.uuid4()}", json={"is_active": False}, headers=h)
    assert r.status_code == 403


async def test_yonetici_kullanici_listesini_ve_rolleri_gorur(client: AsyncClient, roller: dict) -> None:
    r = await client.get("/api/kullanicilar", headers=roller["yonetici"])
    assert r.status_code == 200
    roles = {u["email"]: u["rol"] for u in r.json()}
    assert "salt_okunur" in roles.values() and "satis" in roles.values()
    assert "yonetici" in roles.values()


async def test_pasif_kullanicinin_tokeni_aninda_gecersiz(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("pasif")
    headers, uid, email = await _kullanici_olustur(client, t, "satis")
    assert (await client.get("/api/auth/me", headers=headers)).status_code == 200
    r = await client.patch(f"/api/kullanicilar/{uid}", json={"is_active": False}, headers=t["headers"])
    assert r.status_code == 200 and r.json()["is_active"] is False
    assert (await client.get("/api/auth/me", headers=headers)).status_code == 401
    assert (await client.post("/api/cari", json=CARI, headers=headers)).status_code == 401
    login = await client.post(
        "/api/auth/login", json={"tenant_slug": t["slug"], "email": email, "password": "supersecret1"}
    )
    assert login.status_code == 401


async def test_rol_dusurme_token_yenilemeden_etkili(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("roldusur")
    headers, uid, _ = await _kullanici_olustur(client, t, "satis")
    assert (await client.post("/api/cari", json=CARI, headers=headers)).status_code == 201
    r = await client.patch(f"/api/kullanicilar/{uid}", json={"rol": "salt_okunur"}, headers=t["headers"])
    assert r.status_code == 200 and r.json()["rol"] == "salt_okunur"
    assert (await client.post("/api/cari", json=CARI, headers=headers)).status_code == 403
    assert (await client.get("/api/cari", headers=headers)).status_code == 200


async def test_son_yonetici_korunur(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("sonyon")
    me = (await client.get("/api/auth/me", headers=t["headers"])).json()
    r = await client.patch(f"/api/kullanicilar/{me['id']}", json={"rol": "muhasebe"}, headers=t["headers"])
    assert r.status_code == 409
    r = await client.patch(f"/api/kullanicilar/{me['id']}", json={"is_active": False}, headers=t["headers"])
    assert r.status_code == 409
    assert (await client.get("/api/auth/me", headers=t["headers"])).status_code == 200

    h2, uid2, _ = await _kullanici_olustur(client, t, "yonetici")
    r = await client.patch(f"/api/kullanicilar/{me['id']}", json={"rol": "muhasebe"}, headers=h2)
    assert r.status_code == 200
    r = await client.patch(f"/api/kullanicilar/{uid2}", json={"rol": "satis"}, headers=h2)
    assert r.status_code == 409
    r = await client.patch(f"/api/kullanicilar/{uid2}", json={"is_active": False}, headers=h2)
    assert r.status_code == 409


async def test_davet_kodu_tek_kullanimlik(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("tek")
    email = _email("tek")
    kod = await _davet_et(client, t["headers"], email, "satis")
    body = {"kod": kod, "ad": "Bir", "parola": "supersecret1"}
    assert (await client.post("/api/auth/davet-kabul", json=body)).status_code == 201
    assert (await client.post("/api/auth/davet-kabul", json=body)).status_code == 400


async def test_davet_kodu_suresi_dolunca_gecersiz(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("sure")
    email = _email("sure")
    kod = await _davet_et(client, t["headers"], email, "muhasebe")
    tid = uuid.UUID((await client.get("/api/auth/me", headers=t["headers"])).json()["tenant_id"])
    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, tid)
            await s.execute(
                text("UPDATE kullanici_davetleri SET son_kullanma = now() - interval '1 minute' WHERE email = :e"),
                {"e": email},
            )
    r = await client.post("/api/auth/davet-kabul", json={"kod": kod, "ad": "Gec", "parola": "supersecret1"})
    assert r.status_code == 400


async def test_yeni_davet_eskisini_gecersiz_kilar(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("yeni")
    email = _email("yeni")
    eski = await _davet_et(client, t["headers"], email, "satis")
    yeni = await _davet_et(client, t["headers"], email, "satis")
    assert (await client.post("/api/auth/davet-kabul", json={"kod": eski, "ad": "E", "parola": "supersecret1"})).status_code == 400
    assert (await client.post("/api/auth/davet-kabul", json={"kod": yeni, "ad": "Y", "parola": "supersecret1"})).status_code == 201


async def test_davet_kabulde_eposta_dogrulanmis_sayilmaz(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dogr")
    email = _email("dv")
    kod = await _davet_et(client, t["headers"], email, "satis")
    kabul = await client.post(
        "/api/auth/davet-kabul", json={"kod": kod, "ad": "Davetli", "parola": "supersecret1"}
    )
    assert kabul.status_code == 201, kabul.text
    giris = await client.post(
        "/api/auth/login", json={"tenant_slug": t["slug"], "email": email, "password": "supersecret1"}
    )
    assert giris.status_code == 403
    assert giris.json()["kod"] == "eposta_dogrulanmadi"


async def test_mevcut_eposta_ile_davet_reddedilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("mevcut")
    r = await client.post("/api/kullanicilar/davet", json={"email": t["email"], "rol": "satis"}, headers=t["headers"])
    assert r.status_code == 409


async def test_gecersiz_rol_reddedilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("gecersiz")
    r = await client.post("/api/kullanicilar/davet", json={"email": _email("g"), "rol": "admin"}, headers=t["headers"])
    assert r.status_code == 422


async def test_firma_sinirinda_kullanici_yonetimi(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("firmaa")
    b = await make_tenant("firmab")
    h_b, uid_b, _ = await _kullanici_olustur(client, b, "satis")
    r = await client.patch(f"/api/kullanicilar/{uid_b}", json={"is_active": False}, headers=a["headers"])
    assert r.status_code == 404
    r = await client.patch(f"/api/kullanicilar/{uid_b}", json={"rol": "satis"}, headers=a["headers"])
    assert r.status_code == 404
    listed_a = (await client.get("/api/kullanicilar", headers=a["headers"])).json()
    assert uid_b not in {u["id"] for u in listed_a}
    assert (await client.get("/api/auth/me", headers=h_b)).status_code == 200


async def test_rls_davetleri_firmalar_arasi_gormez(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("rlsa")
    b = await make_tenant("rlsb")
    email_b = _email("rlsb-davet")
    kod_b = await _davet_et(client, b["headers"], email_b, "satis")
    tid_a = uuid.UUID((await client.get("/api/auth/me", headers=a["headers"])).json()["tenant_id"])
    tid_b = uuid.UUID((await client.get("/api/auth/me", headers=b["headers"])).json()["tenant_id"])
    kod_hash = hash_token(kod_b)

    async with get_sessionmaker()() as s:
        async with s.begin():
            assert (await s.execute(text("SELECT count(*) FROM kullanici_davetleri"))).scalar_one() == 0
    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, tid_a)
            assert (await s.execute(text("SELECT count(*) FROM kullanici_davetleri WHERE email = :e"), {"e": email_b})).scalar_one() == 0
    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, tid_a)
            assert (await s.execute(text("SELECT count(*) FROM kullanici_davetleri WHERE kod_hash = :h"), {"h": kod_hash})).scalar_one() == 0
    async with get_sessionmaker()() as s:
        async with s.begin():
            await s.execute(text("SELECT set_config('app.davet_kod_hash', :h, true)"), {"h": kod_hash})
            await set_tenant(s, tid_a)
            assert (await s.execute(text("SELECT count(*) FROM kullanici_davetleri WHERE kod_hash = :h"), {"h": kod_hash})).scalar_one() == 1
    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, tid_b)
            assert (await s.execute(text("SELECT count(*) FROM kullanici_davetleri WHERE email = :e"), {"e": email_b})).scalar_one() == 1


async def test_davet_kabul_rate_limit(client: AsyncClient, monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_davet_per_min", 2)
    body = {"kod": "gecersiz-kod-0123456789", "ad": "Rl", "parola": "supersecret1"}
    codes = [(await client.post("/api/auth/davet-kabul", json=body)).status_code for _ in range(3)]
    assert codes[:2] == [400, 400] and codes[2] == 429
