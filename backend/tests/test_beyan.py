from __future__ import annotations

from tests.test_musavir import make_musavir

import io
from decimal import Decimal

import jwt
from httpx import AsyncClient
from openpyxl import load_workbook
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import get_sessionmaker


def _h(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _cari(client: AsyncClient, t: dict) -> str:
    r = await client.post("/api/cari", json={"unvan": "Acme", "tip": "musteri"}, headers=t["headers"])
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _s(birim_fiyat: str, kdv: int, **kw) -> dict:
    base = {"miktar": "1", "birim_fiyat": birim_fiyat, "kdv_orani": kdv}
    base.update(kw)
    return base


async def _fatura(client, t, cari, satirlar, tip="satis", tarih=None, onayla=True, iptal=False) -> str:
    body = {"tip": tip, "cari_id": cari, "satirlar": satirlar}
    if tarih:
        body["tarih"] = tarih
    r = await client.post("/api/fatura", json=body, headers=t["headers"])
    assert r.status_code == 201, r.text
    fid = r.json()["id"]
    if onayla:
        r = await client.post(f"/api/fatura/{fid}/onayla", headers=t["headers"])
        assert r.status_code == 200, r.text
    if iptal:
        r = await client.post(f"/api/fatura/{fid}/iptal", headers=t["headers"])
        assert r.status_code == 200, r.text
    return fid


async def _senaryo(client: AsyncClient, t: dict) -> None:
    cari = await _cari(client, t)
    await _fatura(
        client, t, cari,
        [_s("1000", 20), _s("500", 10), _s("300", 1)],
        tarih="2026-09-15",
    )
    await _fatura(
        client, t, cari,
        [_s("1000", 20, tevkifat_kodu="624", tevkifat_pay=2, tevkifat_payda=10)],
        tarih="2026-09-20",
    )
    await _fatura(
        client, t, cari,
        [_s("200", 0, istisna_kodu="301"), _s("100", 0)],
        tarih="2026-09-21",
    )
    await _fatura(client, t, cari, [_s("100", 20)], tarih="2026-09-30")
    await _fatura(client, t, cari, [_s("5000", 20)], tarih="2026-09-05", iptal=True)
    await _fatura(client, t, cari, [_s("7000", 20)], tarih="2026-09-06", onayla=False)
    await _fatura(client, t, cari, [_s("9999", 20)], tarih="2026-08-31")
    await _fatura(client, t, cari, [_s("8888", 20)], tarih="2026-10-01")
    await _fatura(client, t, cari, [_s("1000", 1)], tip="alis", tarih="2026-09-10")
    await _fatura(client, t, cari, [_s("500", 20)], tip="alis", tarih="2026-09-10")
    await _fatura(
        client, t, cari,
        [_s("1000", 20, tevkifat_kodu="624", tevkifat_pay=2, tevkifat_payda=10)],
        tip="alis",
        tarih="2026-09-11",
    )


async def _kdv(client: AsyncClient, t: dict, **params) -> dict:
    q = {"yil": 2026, "ay": 9, **params}
    r = await client.get("/api/beyan/kdv", params=q, headers=t["headers"])
    assert r.status_code == 200, r.text
    return r.json()


async def test_oran_bazinda_toplamlar(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _senaryo(client, t)
    d = await _kdv(client, t)
    satis = {o["kdv_orani"]: (Decimal(o["matrah"]), Decimal(o["kdv"])) for o in d["satis"]["oranlar"]}
    assert satis == {
        0: (Decimal("300"), Decimal("0")),
        1: (Decimal("300"), Decimal("3")),
        10: (Decimal("500"), Decimal("50")),
        20: (Decimal("2100"), Decimal("420")),
    }
    alis = {o["kdv_orani"]: (Decimal(o["matrah"]), Decimal(o["kdv"])) for o in d["alis"]["oranlar"]}
    assert alis == {
        0: (Decimal("0"), Decimal("0")),
        1: (Decimal("1000"), Decimal("10")),
        10: (Decimal("0"), Decimal("0")),
        20: (Decimal("500"), Decimal("100")),
    }
    assert d["donem_baslangic"] == "2026-09-01" and d["donem_bitis"] == "2026-09-30"


async def test_tevkifat_satis_ve_alis(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _senaryo(client, t)
    d = await _kdv(client, t)
    assert len(d["satis"]["tevkifatlar"]) == 1
    st = d["satis"]["tevkifatlar"][0]
    assert st["tevkifat_kodu"] == "624" and st["pay"] == 2 and st["payda"] == 10
    assert Decimal(st["matrah"]) == Decimal("1000")
    assert Decimal(st["hesaplanan_kdv"]) == Decimal("200")
    assert Decimal(st["tevkif_edilen_kdv"]) == Decimal("40")
    assert Decimal(st["beyan_edilecek_kdv"]) == Decimal("160")
    assert len(d["alis"]["tevkifatlar"]) == 1
    at = d["alis"]["tevkifatlar"][0]
    assert at["tevkifat_kodu"] == "624" and Decimal(at["matrah"]) == Decimal("1000")
    assert Decimal(at["kdv"]) == Decimal("200")
    assert Decimal(at["tevkif_edilen_kdv"]) == Decimal("40")
    assert Decimal(at["indirilecek_kdv"]) == Decimal("200")
    assert Decimal(d["ozet"]["sorumlu_tevkif_kdv2_bilgi"]) == Decimal("40")


async def test_istisna_ve_eksik_kod_uyarisi(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _senaryo(client, t)
    d = await _kdv(client, t)
    ist = {i["istisna_kodu"]: i for i in d["satis"]["istisnalar"]}
    assert Decimal(ist["301"]["matrah"]) == Decimal("200") and ist["301"]["satir_adedi"] == 1
    assert Decimal(ist[None]["matrah"]) == Decimal("100") and ist[None]["satir_adedi"] == 1
    uy = {u["kod"]: u for u in d["uyarilar"]}
    assert uy["istisna_kodu_eksik"]["adet"] == 1
    assert uy["taslak_fatura"]["adet"] == 1
    assert "tevkifat_kodu_eksik" not in uy


async def test_iptal_ve_taslak_hesaba_girmez(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _senaryo(client, t)
    d = await _kdv(client, t)
    assert Decimal(d["satis"]["oranlar"][3]["matrah"]) == Decimal("2100")
    assert Decimal(d["satis"]["oranlar"][3]["kdv"]) == Decimal("420")
    assert {u["kod"] for u in d["uyarilar"]} == {"istisna_kodu_eksik", "taslak_fatura"}
    assert d["bilgi"].startswith("Bu rapor bilgi amaçlıdır")


async def test_odenecek_ve_devreden(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _senaryo(client, t)
    d = await _kdv(client, t)
    o = d["ozet"]
    assert Decimal(o["satis_kdv_toplam"]) == Decimal("473")
    assert Decimal(o["satis_tevkif_toplam"]) == Decimal("40")
    assert Decimal(o["hesaplanan_kdv"]) == Decimal("433")
    assert Decimal(o["indirilecek_kdv"]) == Decimal("310")
    assert Decimal(o["fark"]) == Decimal("123")
    assert Decimal(o["odenecek_kdv"]) == Decimal("123")
    assert Decimal(o["sonraki_doneme_devreden_kdv"]) == Decimal("0")
    d = await _kdv(client, t, onceki_devreden="100")
    assert Decimal(d["ozet"]["onceki_devreden_kdv"]) == Decimal("100")
    assert Decimal(d["ozet"]["odenecek_kdv"]) == Decimal("23")
    assert Decimal(d["ozet"]["sonraki_doneme_devreden_kdv"]) == Decimal("0")
    d = await _kdv(client, t, onceki_devreden="500")
    assert Decimal(d["ozet"]["odenecek_kdv"]) == Decimal("0")
    assert Decimal(d["ozet"]["sonraki_doneme_devreden_kdv"]) == Decimal("377")


async def test_alis_fazla_ise_devreden(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    await _fatura(client, t, cari, [_s("1000", 20)], tip="alis", tarih="2026-11-03")
    d = await _kdv(client, t, yil=2026, ay=11)
    assert Decimal(d["ozet"]["hesaplanan_kdv"]) == Decimal("0")
    assert Decimal(d["ozet"]["sonraki_doneme_devreden_kdv"]) == Decimal("200")
    assert Decimal(d["ozet"]["odenecek_kdv"]) == Decimal("0")


async def test_ay_siniri(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    await _fatura(client, t, cari, [_s("1000", 20)], tarih="2026-08-31")
    await _fatura(client, t, cari, [_s("200", 20)], tarih="2026-09-01")
    await _fatura(client, t, cari, [_s("300", 20)], tarih="2026-09-30")
    await _fatura(client, t, cari, [_s("400", 20)], tarih="2026-10-01")
    d = await _kdv(client, t)
    assert Decimal(d["satis"]["oranlar"][3]["matrah"]) == Decimal("500")
    dec = await _kdv(client, t, yil=2026, ay=12)
    assert Decimal(dec["satis"]["oranlar"][3]["matrah"]) == 0
    assert dec["donem_bitis"] == "2026-12-31"


async def test_gecersiz_ay_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await client.get("/api/beyan/kdv", params={"yil": 2026, "ay": 13}, headers=t["headers"])
    assert r.status_code == 422


async def test_xlsx_geri_okunur(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _senaryo(client, t)
    r = await client.get("/api/beyan/kdv", params={"yil": 2026, "ay": 9, "format": "xlsx"}, headers=t["headers"])
    assert r.status_code == 200, r.text
    assert "spreadsheetml" in r.headers["content-type"]
    ws = load_workbook(io.BytesIO(r.content)).active
    rows = [[c.value for c in row] for row in ws.iter_rows()]
    ozet = {row[1]: row[5] for row in rows if row[0] == "Özet"}
    assert Decimal(str(ozet["Hesaplanan KDV"])) == Decimal("433")
    assert Decimal(str(ozet["Ödenecek KDV"])) == Decimal("123")
    tev = next(row for row in rows if row[0] == "Satış - Tevkifat")
    assert Decimal(str(tev[4])) == Decimal("40") and Decimal(str(tev[5])) == Decimal("160")


async def test_pdf(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _senaryo(client, t)
    r = await client.get("/api/beyan/kdv", params={"yil": 2026, "ay": 9, "format": "pdf"}, headers=t["headers"])
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/pdf")
    assert r.content.startswith(b"%PDF")


async def test_tenant_izolasyonu(client: AsyncClient, make_tenant) -> None:
    t1 = await make_tenant()
    t2 = await make_tenant()
    await _senaryo(client, t1)
    d = await _kdv(client, t2)
    assert all(Decimal(o["matrah"]) == 0 for o in d["satis"]["oranlar"])
    assert d["satis"]["tevkifatlar"] == [] and d["satis"]["istisnalar"] == []
    assert d["uyarilar"] == []
    assert Decimal(d["ozet"]["odenecek_kdv"]) == 0


async def test_musavir_token_ile_okuma(client: AsyncClient, make_tenant, make_musavir) -> None:
    t = await make_tenant()
    await _senaryo(client, t)
    m = await make_musavir()
    r = await client.post("/api/musavir-davet", json={"email": m["email"]}, headers=t["headers"])
    assert r.status_code == 201, r.text
    kod = r.json()["kod"]
    r = await client.post("/api/musavir/davetler/kabul", json={"kod": kod}, headers=m["headers"])
    assert r.status_code == 204, r.text
    tid = jwt.decode(t["tokens"]["access_token"], get_settings().jwt_secret, algorithms=["HS256"])["tenant_id"]
    r = await client.post(f"/api/musavir/firmalar/{tid}/token", headers=m["headers"])
    assert r.status_code == 200, r.text
    mh = _h(r.json()["access_token"])
    r = await client.get("/api/beyan/kdv", params={"yil": 2026, "ay": 9}, headers=mh)
    assert r.status_code == 200, r.text
    assert Decimal(r.json()["ozet"]["odenecek_kdv"]) == Decimal("123")
    r = await client.get("/api/beyan/kdv", params={"yil": 2026, "ay": 9, "format": "xlsx"}, headers=mh)
    assert r.status_code == 200
