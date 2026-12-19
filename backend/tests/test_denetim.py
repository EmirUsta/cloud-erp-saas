from __future__ import annotations

from tests.conftest import musavir_eposta_dogrula

import uuid

import jwt
import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.config import get_settings
from app.core.db import get_sessionmaker, set_tenant
from app.modules.denetim import service as denetim_service
from tests.test_musavir import _h as musavir_h, musavir_giris

SATIR_ANAHTARLARI = {
    "id",
    "zaman",
    "kullanici_id",
    "musavir_id",
    "kimlik_turu",
    "olay",
    "ip",
    "user_agent",
    "yontem",
    "yol",
    "durum_kodu",
    "sure_ms",
    "istek_id",
    "zaman_metin",
}
CARI = {"unvan": "Denetim Test AS", "vergi_no": None, "tip": "musteri"}


def _email(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"


def _h(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _davet_et(client: AsyncClient, headers: dict, email: str, rol: str) -> str:
    r = await client.post("/api/kullanicilar/davet", json={"email": email, "rol": rol}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["kod"]


async def _kullanici_olustur(client: AsyncClient, tenant: dict, rol: str) -> dict:
    email = _email(rol)
    kod = await _davet_et(client, tenant["headers"], email, rol)
    r = await client.post(
        "/api/auth/davet-kabul", json={"kod": kod, "ad": "Davetli", "parola": "supersecret1"}
    )
    assert r.status_code == 201, r.text
    dogrula = await client.post("/api/dev/eposta-dogrula", json={"email": email})
    assert dogrula.status_code == 204, dogrula.text
    login = await client.post(
        "/api/auth/login",
        json={"tenant_slug": tenant["slug"], "email": email, "password": "supersecret1"},
    )
    assert login.status_code == 200, login.text
    return {"headers": _h(login.json()["access_token"])}


@pytest.fixture
async def roller(client: AsyncClient, make_tenant) -> dict:
    t = await make_tenant("denetim")
    out: dict = {"yonetici": t["headers"], "tenant": t}
    for rol in ("muhasebe", "satis", "salt_okunur"):
        out[rol] = (await _kullanici_olustur(client, t, rol))["headers"]
    return out


@pytest.fixture
def make_musavir(client: AsyncClient):
    async def _make() -> dict:
        email = _email("m")
        r = await client.post(
            "/api/musavir/auth/register",
            json={"email": email, "password": "supersecret1", "ad": "Mali Musavir"},
        )
        assert r.status_code == 201, r.text
        await musavir_eposta_dogrula(email)
        return {"email": email, "tokens": r.json(), "headers": _h(r.json()["access_token"])}

    return _make


async def _me_id(client: AsyncClient, headers: dict) -> str:
    r = await client.get("/api/auth/me", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["id"]


async def _denetim(client: AsyncClient, headers: dict, **params: object) -> dict:
    r = await client.get("/api/denetim", params=params, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


async def _ham_satirlar(tenant_id: str) -> list[str]:
    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, uuid.UUID(tenant_id))
            rows = await s.execute(text("SELECT row_to_json(d)::text FROM denetim_kayitlari d"))
            return list(rows.scalars().all())


def _tenant_id(t: dict) -> str:
    return jwt.decode(
        t["tokens"]["access_token"], get_settings().jwt_secret, algorithms=["HS256"]
    )["tenant_id"]


async def test_yazma_istegi_kaydedilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("yaz")
    uid = await _me_id(client, t["headers"])
    istek = str(uuid.uuid4())
    r = await client.post(
        "/api/cari?gizli=sorgu", json=CARI, headers={**t["headers"], "x-request-id": istek}
    )
    assert r.status_code == 201, r.text
    assert r.headers["x-request-id"] == istek
    body = await _denetim(client, t["headers"], yol="/api/cari", olay="yazma")
    satir = next(s for s in body["items"] if s["istek_id"] == istek)
    assert set(satir) == SATIR_ANAHTARLARI
    assert satir["yontem"] == "POST"
    assert satir["yol"] == "/api/cari"
    assert satir["durum_kodu"] == 201
    assert satir["kimlik_turu"] == "kullanici"
    assert satir["kullanici_id"] == uid
    assert satir["musavir_id"] is None
    assert satir["sure_ms"] >= 0
    assert satir["ip"]


async def test_govde_parola_token_ve_query_kaydedilmez(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("gizli")
    await client.post(
        "/api/cari?sirli=QUERYDEGERI", json={**CARI, "unvan": "GOVDEDEGERI-ABC"}, headers=t["headers"]
    )
    cp = await client.post(
        "/api/auth/change-password",
        json={"old_password": "supersecret1", "new_password": "yeniParola-789"},
        headers=t["headers"],
    )
    assert cp.status_code == 200, cp.text
    satirlar = await _ham_satirlar(_tenant_id(t))
    assert satirlar, "denetim kaydi bos"
    ham = "\n".join(satirlar)
    for gizli in ("GOVDEDEGERI", "QUERYDEGERI", "supersecret1", "yeniParola-789"):
        assert gizli not in ham
    assert cp.json()["access_token"] not in ham
    assert t["refresh"] not in ham
    parola = await _denetim(client, _h(cp.json()["access_token"]), olay="parola_degisimi")
    assert parola["items"] and parola["items"][0]["yol"] == "/api/auth/change-password"
    assert parola["items"][0]["yontem"] == "POST"


async def test_basarisiz_ve_basarili_giris_kaydedilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("giris")
    uid = await _me_id(client, t["headers"])
    bad = await client.post(
        "/api/auth/login",
        json={"tenant_slug": t["slug"], "email": t["email"], "password": "yanlis-parola-123"},
    )
    assert bad.status_code == 401
    ok = await client.post(
        "/api/auth/login",
        json={"tenant_slug": t["slug"], "email": t["email"], "password": t["password"]},
    )
    assert ok.status_code == 200
    hatalar = await _denetim(client, t["headers"], olay="giris", yalnizca_hatalar=True)
    assert len(hatalar["items"]) == 1
    hata = hatalar["items"][0]
    assert hata["durum_kodu"] == 401
    assert hata["kimlik_turu"] == "anonim"
    assert hata["kullanici_id"] is None
    tum = await _denetim(client, t["headers"], olay="giris")
    basarili = [s for s in tum["items"] if s["durum_kodu"] == 200]
    assert basarili and basarili[0]["kullanici_id"] == uid
    ham = "\n".join(await _ham_satirlar(_tenant_id(t)))
    assert "yanlis-parola-123" not in ham
    assert ok.json()["access_token"] not in ham


async def test_musavir_firma_token_kaydi(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("firma")
    email = _email("m")
    r = await client.post(
        "/api/musavir/auth/register",
        json={"email": email, "password": "supersecret1", "ad": "Mali Musavir"},
    )
    assert r.status_code == 201, r.text
    await musavir_eposta_dogrula(email)
    giris = await musavir_giris(client, email)
    m = {"email": email, "headers": musavir_h(giris["access_token"])}
    tid = _tenant_id(t)
    link = await client.post("/api/musavir-davet", json={"email": m["email"]}, headers=t["headers"])
    assert link.status_code == 201, link.text
    kabul = await client.post(
        "/api/musavir/davetler/kabul", json={"kod": link.json()["kod"]}, headers=m["headers"]
    )
    assert kabul.status_code == 204, kabul.text
    ok = await client.post(f"/api/musavir/firmalar/{tid}/token", headers=m["headers"])
    assert ok.status_code == 200, ok.text
    musavir_id = jwt.decode(
        giris["access_token"], get_settings().jwt_secret, algorithms=["HS256"]
    )["musavir_id"]
    kayitlar = await _denetim(client, t["headers"], olay="firma_token")
    satir = kayitlar["items"][0]
    assert satir["musavir_id"] == musavir_id
    assert satir["kimlik_turu"] == "musavir"
    assert satir["durum_kodu"] == 200

    yabanci = await make_tenant("firma-yabanci")
    bad = await client.post(f"/api/musavir/firmalar/{_tenant_id(yabanci)}/token", headers=m["headers"])
    assert bad.status_code >= 400
    kayit_yabanci = await _denetim(client, yabanci["headers"], olay="firma_token")
    assert kayit_yabanci["items"][0]["durum_kodu"] == bad.status_code
    assert kayit_yabanci["items"][0]["musavir_id"] == musavir_id


async def test_yalniz_yonetici_gorur(client: AsyncClient, roller: dict) -> None:
    r = await client.get("/api/denetim", headers=roller["yonetici"])
    assert r.status_code == 200
    r = await client.get("/api/denetim/xlsx", headers=roller["yonetici"])
    assert r.status_code == 200
    for rol in ("muhasebe", "satis", "salt_okunur"):
        r = await client.get("/api/denetim", headers=roller[rol])
        assert r.status_code == 403, f"{rol} -> {r.status_code}"
        r = await client.get("/api/denetim/xlsx", headers=roller[rol])
        assert r.status_code == 403, f"{rol} xlsx -> {r.status_code}"


async def test_tam_disa_aktarim_kaydedilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("disa")
    r = await client.get("/api/disa-aktar/tam", headers=t["headers"])
    assert r.status_code == 200
    kayitlar = await _denetim(client, t["headers"], olay="veri_disa_aktar")
    assert len(kayitlar["items"]) == 1
    assert kayitlar["items"][0]["yol"] == "/api/disa-aktar/tam"
    assert kayitlar["items"][0]["yontem"] == "GET"


async def test_xlsx_indirme(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("xlsx")
    await client.post("/api/cari", json=CARI, headers=t["headers"])
    r = await client.get("/api/denetim/xlsx", params={"yol": "/api/cari"}, headers=t["headers"])
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert r.content[:2] == b"PK"


async def test_sayfalama_ve_filtre(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("sayfa")
    for i in range(3):
        await client.post("/api/cari", json={**CARI, "unvan": f"Sayfa {i}"}, headers=t["headers"])
    sayfa1 = await _denetim(client, t["headers"], yol="/api/cari", boyut=2, sayfa=1)
    sayfa2 = await _denetim(client, t["headers"], yol="/api/cari", boyut=2, sayfa=2)
    assert sayfa1["toplam"] == 3
    assert len(sayfa1["items"]) == 2 and len(sayfa2["items"]) == 1
    assert {s["id"] for s in sayfa1["items"]}.isdisjoint({s["id"] for s in sayfa2["items"]})
    bugun_disi = await _denetim(client, t["headers"], bitis="2000-01-01")
    assert bugun_disi["toplam"] == 0


async def test_append_only(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("apponly")
    await client.post("/api/cari", json=CARI, headers=t["headers"])
    tid = uuid.UUID(_tenant_id(t))
    with pytest.raises(DBAPIError):
        async with get_sessionmaker()() as s:
            async with s.begin():
                await set_tenant(s, tid)
                await s.execute(text("UPDATE denetim_kayitlari SET yontem = 'GET'"))
    with pytest.raises(DBAPIError):
        async with get_sessionmaker()() as s:
            async with s.begin():
                await set_tenant(s, tid)
                await s.execute(text("DELETE FROM denetim_kayitlari"))
    assert (await _denetim(client, t["headers"]))["toplam"] >= 1


async def test_rls_baska_tenant_gormez(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("rls-a")
    b = await make_tenant("rls-b")
    istek_a = str(uuid.uuid4())
    await client.post("/api/cari", json=CARI, headers={**a["headers"], "x-request-id": istek_a})
    await client.post("/api/cari", json=CARI, headers=b["headers"])
    b_liste = await _denetim(client, b["headers"], yol="/api/cari")
    assert istek_a not in {s["istek_id"] for s in b_liste["items"]}
    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, uuid.UUID(_tenant_id(b)))
            gorunen = await s.scalar(
                text("SELECT count(*) FROM denetim_kayitlari WHERE istek_id = :i"), {"i": istek_a}
            )
    assert gorunen == 0


async def test_yazim_hatasi_istegi_bozmaz(
    client: AsyncClient, make_tenant, monkeypatch: pytest.MonkeyPatch
) -> None:
    t = await make_tenant("hata")

    async def patlar(_: object) -> None:
        raise RuntimeError("denetim veritabani yok")

    monkeypatch.setattr(denetim_service, "kaydet", patlar)
    r = await client.post("/api/cari", json=CARI, headers=t["headers"])
    assert r.status_code == 201, r.text
    assert r.json()["unvan"] == CARI["unvan"]


async def test_kimliksiz_istek_kaydedilmez(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("anon")
    r = await client.post("/api/cari", json=CARI)
    assert r.status_code == 401
    assert (await _denetim(client, t["headers"], yol="/api/cari"))["toplam"] == 0
