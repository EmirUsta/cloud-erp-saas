from __future__ import annotations

from tests.test_musavir import make_musavir

from collections import defaultdict
from decimal import Decimal

import jwt
import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.db import get_sessionmaker
from app.modules.muhasebe.sablon import SABLON


def _h(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _tenant_id(t: dict) -> str:
    return jwt.decode(
        t["tokens"]["access_token"], get_settings().jwt_secret, algorithms=["HS256"]
    )["tenant_id"]


async def _connect(client: AsyncClient, t: dict, m: dict) -> None:
    r = await client.post("/api/musavir-davet", json={"email": m["email"]}, headers=t["headers"])
    assert r.status_code == 201, r.text
    kod = r.json()["kod"]
    r = await client.post("/api/musavir/davetler/kabul", json={"kod": kod}, headers=m["headers"])
    assert r.status_code == 204, r.text


async def _tenant_token(client: AsyncClient, m: dict, t: dict) -> dict:
    tid = await _tenant_id(t)
    r = await client.post(f"/api/musavir/firmalar/{tid}/token", headers=m["headers"])
    assert r.status_code == 200, r.text
    return _h(r.json()["access_token"])


async def _kur(client: AsyncClient, make_tenant, prefix: str = "mh") -> dict:
    t = await make_tenant(prefix)
    r = await client.post("/api/muhasebe/baslat", headers=t["headers"])
    assert r.status_code == 200, r.text
    return t


def _kalem(kod: str, borc: str = "0", alacak: str = "0", aciklama: str | None = None) -> dict:
    return {"hesap_kod": kod, "borc": borc, "alacak": alacak, "aciklama": aciklama}


def _dengeli(tutar: str = "100.00") -> list[dict]:
    return [_kalem("102", borc=tutar), _kalem("600", alacak=tutar)]


def _fis(tarih: str = "2026-03-10", kalemler: list[dict] | None = None, aciklama: str = "test") -> dict:
    return {"tarih": tarih, "aciklama": aciklama, "kalemler": kalemler if kalemler is not None else _dengeli()}


async def _fis_ekle(client: AsyncClient, t: dict, body: dict | None = None) -> dict:
    r = await client.post("/api/muhasebe/fisler", json=body or _fis(), headers=t["headers"])
    assert r.status_code == 201, r.text
    return r.json()


async def test_baslat_idempotent(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("mh")
    r1 = await client.post("/api/muhasebe/baslat", headers=t["headers"])
    assert r1.status_code == 200, r1.text
    assert r1.json() == {"hesap_sayisi": len(SABLON), "ayar_olusturuldu": True}
    r2 = await client.post("/api/muhasebe/baslat", headers=t["headers"])
    assert r2.status_code == 200, r2.text
    assert r2.json() == {"hesap_sayisi": len(SABLON), "ayar_olusturuldu": False}
    hesaplar = (await client.get("/api/muhasebe/hesaplar", headers=t["headers"])).json()
    assert len(hesaplar) == len(SABLON)
    assert all(h["sistem"] for h in hesaplar)
    ayar = (await client.get("/api/muhasebe/ayarlar", headers=t["headers"])).json()
    assert ayar["satis_hesabi"] == "600" and ayar["kilit_tarihi"] is None


async def test_ayar_yoksa_404(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("mh")
    assert (await client.get("/api/muhasebe/ayarlar", headers=t["headers"])).status_code == 404


async def test_dengesiz_fis_422(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant)
    body = _fis(kalemler=[_kalem("102", borc="100"), _kalem("600", alacak="90")])
    r = await client.post("/api/muhasebe/fisler", json=body, headers=t["headers"])
    assert r.status_code == 422, r.text


async def test_float_tutar_ve_tek_yonlu_kalem_422(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant)
    float_body = _fis(kalemler=[_kalem("102", borc="100"), _kalem("600", alacak="100")])
    float_body["kalemler"][0]["borc"] = 100.0
    r =await client.post("/api/muhasebe/fisler", json=float_body, headers=t["headers"])
    assert r.status_code == 422, r.text
    cift_tarafli = _fis(
        kalemler=[{"hesap_kod": "102", "borc": "10", "alacak": "10"}, _kalem("600", alacak="10")]
    )
    r = await client.post("/api/muhasebe/fisler", json=cift_tarafli, headers=t["headers"])
    assert r.status_code == 422, r.text


async def test_dengeli_fis_ardisik_numara_ve_filtre(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant)
    f1 = await _fis_ekle(client, t, _fis("2026-03-10", aciklama="ilk"))
    f2 = await _fis_ekle(client, t, _fis("2026-03-11", _dengeli("250.5"), aciklama="ikinci"))
    assert f1["yil"] == 2026 and f2["yil"] == 2026
    assert f2["fis_no"] == f1["fis_no"] + 1
    assert f1["kaynak_tip"] == "manuel" and f1["durum"] == "kesin"
    kalem = f2["kalemler"][0]
    assert kalem["hesap_kod"] == "102" and Decimal(kalem["borc"]) == Decimal("250.5000")
    assert kalem["hesap_ad"] == "Bankalar"

    got = await client.get(f"/api/muhasebe/fisler/{f1['id']}", headers=t["headers"])
    assert got.status_code == 200 and got.json()["aciklama"] == "ilk"

    lst = await client.get(
        "/api/muhasebe/fisler",
        params={"tarih_bas": "2026-03-11", "tarih_bit": "2026-03-31", "kaynak_tip": "manuel"},
        headers=t["headers"],
    )
    assert [f["id"] for f in lst.json()] == [f2["id"]]
    bad = await client.get("/api/muhasebe/fisler", params={"kaynak_tip": "yok"}, headers=t["headers"])
    assert bad.status_code == 422


async def test_pasif_ve_olmayan_hesap_reddi(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant)
    yeni = await client.post(
        "/api/muhasebe/hesaplar",
        json={"kod": "120.01", "ad": "Musteri A", "tip": "varlik", "ust_kod": "120"},
        headers=t["headers"],
    )
    assert yeni.status_code == 201, yeni.text
    body = _fis(kalemler=[_kalem("120.01", borc="50"), _kalem("600", alacak="50")])
    assert (await client.post("/api/muhasebe/fisler", json=body, headers=t["headers"])).status_code == 201

    pasif = await client.patch("/api/muhasebe/hesaplar/120.01", json={"aktif": False}, headers=t["headers"])
    assert pasif.status_code == 200 and pasif.json()["aktif"] is False
    r = await client.post("/api/muhasebe/fisler", json=body, headers=t["headers"])
    assert r.status_code == 422, r.text

    olmayan = _fis(kalemler=[_kalem("999", borc="50"), _kalem("600", alacak="50")])
    r = await client.post("/api/muhasebe/fisler", json=olmayan, headers=t["headers"])
    assert r.status_code == 422, r.text


async def test_ters_fis_net_sifir(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant)
    orijinal = await _fis_ekle(client, t, _fis("2026-04-01", _dengeli("300")))
    r = await client.post(f"/api/muhasebe/fisler/{orijinal['id']}/ters", headers=t["headers"])
    assert r.status_code == 201, r.text
    ters = r.json()
    assert ters["kaynak_tip"] == "iptal" and ters["ters_fis_id"] == orijinal["id"]
    assert (await client.post(f"/api/muhasebe/fisler/{orijinal['id']}/ters", headers=t["headers"])).status_code == 409
    assert (await client.post(f"/api/muhasebe/fisler/{ters['id']}/ters", headers=t["headers"])).status_code == 422

    net: dict[str, Decimal] = defaultdict(Decimal)
    for fis in (orijinal, ters):
        for kalem in fis["kalemler"]:
            net[kalem["hesap_kod"]] += Decimal(kalem["borc"]) - Decimal(kalem["alacak"])
    assert all(v == 0 for v in net.values())


async def test_donem_kilidi_409(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant)
    r = await client.put("/api/muhasebe/kilit", json={"tarih": "2026-02-28"}, headers=t["headers"])
    assert r.status_code == 200 and r.json()["kilit_tarihi"] == "2026-02-28"
    assert (await client.post("/api/muhasebe/fisler", json=_fis("2026-02-15"), headers=t["headers"])).status_code == 409
    assert (await client.post("/api/muhasebe/fisler", json=_fis("2026-02-28"), headers=t["headers"])).status_code == 409
    assert (await client.post("/api/muhasebe/fisler", json=_fis("2026-03-01"), headers=t["headers"])).status_code == 201


async def test_ayar_guncelle_ve_dogrulama(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant)
    r = await client.put("/api/muhasebe/ayarlar", json={"satis_hesabi": "601"}, headers=t["headers"])
    assert r.status_code == 200 and r.json()["satis_hesabi"] == "601"
    r = await client.put("/api/muhasebe/ayarlar", json={"satis_hesabi": "999"}, headers=t["headers"])
    assert r.status_code == 422
    r = await client.put(
        "/api/muhasebe/ayarlar", json={"kasa_banka_hesap_esleme": {"kasa-1": "100"}}, headers=t["headers"]
    )
    assert r.status_code == 200 and r.json()["kasa_banka_hesap_esleme"] == {"kasa-1": "100"}


async def test_sistem_hesabi_degistirilemez(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant)
    assert (
        await client.patch("/api/muhasebe/hesaplar/102", json={"ad": "Degisti"}, headers=t["headers"])
    ).status_code == 409
    assert (
        await client.patch("/api/muhasebe/hesaplar/102", json={"aktif": False}, headers=t["headers"])
    ).status_code == 409
    assert (
        await client.patch("/api/muhasebe/hesaplar/102", json={"kod": "103"}, headers=t["headers"])
    ).status_code == 422
    dup = await client.post(
        "/api/muhasebe/hesaplar", json={"kod": "102", "ad": "Yeni", "tip": "varlik"}, headers=t["headers"]
    )
    assert dup.status_code == 409


async def test_append_only_app_rw(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant)
    fis = await _fis_ekle(client, t)
    engine = create_async_engine(get_settings().database_url_app, poolclass=NullPool)
    try:
        for sql in (
            "UPDATE yevmiye_fisleri SET aciklama = 'degisti' WHERE id = :id",
            "DELETE FROM yevmiye_fisleri WHERE id = :id",
            "UPDATE yevmiye_kalemleri SET borc = 1 WHERE fis_id = :id",
            "DELETE FROM yevmiye_kalemleri WHERE fis_id = :id",
        ):
            async with engine.connect() as conn:
                async with conn.begin():
                    await conn.execute(
                        text("SELECT set_config('app.tenant_id', :tid, true)"),
                        {"tid": await _tenant_id(t)},
                    )
                    with pytest.raises(DBAPIError) as exc:
                        await conn.execute(text(sql), {"id": fis["id"]})
                    assert "permission denied" in str(exc.value)
    finally:
        await engine.dispose()


async def test_tenant_izolasyonu(client: AsyncClient, make_tenant) -> None:
    a = await _kur(client, make_tenant, "a")
    b = await _kur(client, make_tenant, "b")
    fa = await _fis_ekle(client, a)
    fb = await _fis_ekle(client, b)
    assert (await client.get(f"/api/muhasebe/fisler/{fa['id']}", headers=b["headers"])).status_code == 404
    assert (await client.post(f"/api/muhasebe/fisler/{fa['id']}/ters", headers=b["headers"])).status_code == 404
    liste_b = (await client.get("/api/muhasebe/fisler", headers=b["headers"])).json()
    assert [f["id"] for f in liste_b] == [fb["id"]]
    liste_a = (await client.get("/api/muhasebe/fisler", headers=a["headers"])).json()
    assert [f["id"] for f in liste_a] == [fa["id"]]


async def test_musavir_salt_okunur(client: AsyncClient, make_tenant, make_musavir) -> None:
    t = await _kur(client, make_tenant)
    fis = await _fis_ekle(client, t)
    m = await make_musavir()
    await _connect(client, t, m)
    mt = await _tenant_token(client, m, t)

    assert (await client.get(f"/api/muhasebe/fisler/{fis['id']}", headers=mt)).status_code == 200
    assert (await client.get("/api/muhasebe/fisler", headers=mt)).status_code == 200
    assert (await client.get("/api/muhasebe/hesaplar", headers=mt)).status_code == 200
    assert (await client.post("/api/muhasebe/fisler", json=_fis(), headers=mt)).status_code == 403
    assert (await client.post(f"/api/muhasebe/fisler/{fis['id']}/ters", headers=mt)).status_code == 403
    assert (await client.post("/api/muhasebe/baslat", headers=mt)).status_code == 403
    assert (await client.put("/api/muhasebe/kilit", json={"tarih": "2026-01-01"}, headers=mt)).status_code == 403
