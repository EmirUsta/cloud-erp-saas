from __future__ import annotations

import io
import uuid

import pytest
from httpx import AsyncClient
from openpyxl import Workbook
from pydantic import ValidationError
from sqlalchemy import func, select

from app.core.db import get_sessionmaker, set_tenant
from app.modules.muhasebe.models import StokMaliyetHareketi
from app.modules.stok.models import StokHareket
from app.modules.stok.schemas import UrunCreate, barkod_normalize

XLSX = ("a.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
GECERLI_EAN13 = "4006381333931"


def _urun(kod: str = "P-001", **over) -> dict:
    body = {
        "kod": kod,
        "ad": "Urun",
        "birim": "adet",
        "kdv_orani": 20,
        "alis_fiyati": "10",
        "satis_fiyati": "15",
    }
    body.update(over)
    return body


async def _urun_ekle(client: AsyncClient, t: dict, kod: str, **over) -> dict:
    r = await client.post("/api/stok", json=_urun(kod, **over), headers=t["headers"])
    assert r.status_code == 201, r.text
    return r.json()


async def _cari(client: AsyncClient, t: dict) -> str:
    r = await client.post(
        "/api/cari", json={"unvan": "Acme", "vergi_no": None, "tip": "musteri"}, headers=t["headers"]
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _say(tenant_id: str, urun_id: str, model) -> int:
    async with get_sessionmaker()() as session:
        async with session.begin():
            await set_tenant(session, uuid.UUID(tenant_id))
            return await session.scalar(
                select(func.count()).select_from(model).where(model.urun_id == uuid.UUID(urun_id))
            )


def _xlsx(rows: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    for satir in rows:
        ws.append(satir)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@pytest.mark.parametrize("barkod", ["96385074", GECERLI_EAN13])
def test_gecerli_barkod_kabul_edilir(barkod: str) -> None:
    assert barkod_normalize(barkod) == barkod


@pytest.mark.parametrize("barkod", ["4006381333932", "1234567", "123456789", "12345678901A", "1234567890123"])
def test_gecersiz_barkod_reddedilir(barkod: str) -> None:
    with pytest.raises(ValueError, match="Barkod geçersiz"):
        barkod_normalize(barkod)


def test_bos_barkod_none_olur() -> None:
    assert barkod_normalize("   ") is None
    assert barkod_normalize(None) is None


def test_urun_create_varsayilan_tip_stoklu() -> None:
    urun = UrunCreate(**_urun())
    assert urun.tip.value == "stoklu"
    assert urun.barkod is None
    with pytest.raises(ValidationError):
        UrunCreate(**_urun(barkod="4006381333932"))


async def test_gecersiz_barkod_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await client.post("/api/stok", json=_urun(barkod="4006381333932"), headers=t["headers"])
    assert r.status_code == 422
    assert "Barkod geçersiz" in r.text


async def test_hizmet_barkodsuz_olusur(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    urun = await _urun_ekle(client, t, "H-1", tip="hizmet")
    assert urun["tip"] == "hizmet"
    assert urun["barkod"] is None


async def test_ayni_barkod_ayni_tenantta_409(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _urun_ekle(client, t, "B-1", barkod=GECERLI_EAN13)
    r = await client.post("/api/stok", json=_urun("B-2", barkod=GECERLI_EAN13), headers=t["headers"])
    assert r.status_code == 409
    assert "barkod" in r.json()["detail"]


async def test_ayni_barkod_farkli_tenantta_serbest(client: AsyncClient, make_tenant) -> None:
    t1 = await make_tenant()
    t2 = await make_tenant()
    await _urun_ekle(client, t1, "B-1", barkod=GECERLI_EAN13)
    await _urun_ekle(client, t2, "B-1", barkod=GECERLI_EAN13)


async def test_barkod_guncelleme_cakisma_409(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _urun_ekle(client, t, "B-1", barkod=GECERLI_EAN13)
    diger = await _urun_ekle(client, t, "B-2")
    r = await client.patch(f"/api/stok/{diger['id']}", json={"barkod": GECERLI_EAN13}, headers=t["headers"])
    assert r.status_code == 409


async def test_barkod_aramasi_tenant_izoleli(client: AsyncClient, make_tenant) -> None:
    t1 = await make_tenant()
    t2 = await make_tenant()
    urun = await _urun_ekle(client, t1, "B-1", barkod=GECERLI_EAN13)
    bulunan = await client.get(f"/api/stok/barkod/{GECERLI_EAN13}", headers=t1["headers"])
    assert bulunan.status_code == 200
    assert bulunan.json()["id"] == urun["id"]
    capraz = await client.get(f"/api/stok/barkod/{GECERLI_EAN13}", headers=t2["headers"])
    assert capraz.status_code == 404
    assert capraz.json()["detail"] == "Bu barkodla ürün bulunamadı"


async def test_pasif_urun_barkodla_bulunmaz(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    urun = await _urun_ekle(client, t, "B-1", barkod=GECERLI_EAN13)
    await client.patch(f"/api/stok/{urun['id']}", json={"aktif": False}, headers=t["headers"])
    r = await client.get(f"/api/stok/barkod/{GECERLI_EAN13}", headers=t["headers"])
    assert r.status_code == 404


async def test_liste_arama_ve_tip_filtresi(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    kalem = await _urun_ekle(client, t, "KLM-1", ad="Mavi Kalem", barkod=GECERLI_EAN13)
    await _urun_ekle(client, t, "HZM-1", ad="Danışmanlık", tip="hizmet")
    ad_ile = await client.get("/api/stok", params={"q": "kalem"}, headers=t["headers"])
    assert [u["id"] for u in ad_ile.json()] == [kalem["id"]]
    kod_ile = await client.get("/api/stok", params={"q": "klm-"}, headers=t["headers"])
    assert [u["id"] for u in kod_ile.json()] == [kalem["id"]]
    barkod_ile = await client.get("/api/stok", params={"q": GECERLI_EAN13[:6]}, headers=t["headers"])
    assert [u["id"] for u in barkod_ile.json()] == [kalem["id"]]
    kacis = await client.get("/api/stok", params={"q": "%"}, headers=t["headers"])
    assert kacis.json() == []
    hizmetler = await client.get("/api/stok", params={"tip": "hizmet"}, headers=t["headers"])
    assert [u["kod"] for u in hizmetler.json()] == ["HZM-1"]


async def test_hizmet_fatura_onay_iptal_stok_hareketi_uretmez(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    hizmet = await _urun_ekle(client, t, "H-1", tip="hizmet")
    f = await client.post(
        "/api/fatura",
        json={
            "tip": "satis",
            "cari_id": cari,
            "satirlar": [{"urun_id": hizmet["id"], "miktar": "2", "birim_fiyat": "100", "kdv_orani": 20}],
        },
        headers=t["headers"],
    )
    assert f.status_code == 201, f.text
    fatura_id = f.json()["id"]
    onay = await client.post(f"/api/fatura/{fatura_id}/onayla", headers=t["headers"])
    assert onay.status_code == 200, onay.text
    assert await _say(hizmet["tenant_id"], hizmet["id"], StokHareket) == 0
    iptal = await client.post(f"/api/fatura/{fatura_id}/iptal", headers=t["headers"])
    assert iptal.status_code == 200, iptal.text
    assert await _say(hizmet["tenant_id"], hizmet["id"], StokHareket) == 0


async def test_hizmet_satisinda_smm_uretilmez(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    hizmet = await _urun_ekle(client, t, "H-1", tip="hizmet")
    f = await client.post(
        "/api/fatura",
        json={
            "tip": "satis",
            "cari_id": cari,
            "satirlar": [{"urun_id": hizmet["id"], "miktar": "2", "birim_fiyat": "100", "kdv_orani": 20}],
        },
        headers=t["headers"],
    )
    onay = await client.post(f"/api/fatura/{f.json()['id']}/onayla", headers=t["headers"])
    assert onay.status_code == 200, onay.text
    assert await _say(hizmet["tenant_id"], hizmet["id"], StokMaliyetHareketi) == 0


async def test_stoklu_fatura_onay_iptal_hareket_uretir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    stoklu = await _urun_ekle(client, t, "S-1")
    f = await client.post(
        "/api/fatura",
        json={
            "tip": "alis",
            "cari_id": cari,
            "satirlar": [{"urun_id": stoklu["id"], "miktar": "5", "birim_fiyat": "10", "kdv_orani": 20}],
        },
        headers=t["headers"],
    )
    fatura_id = f.json()["id"]
    assert (await client.post(f"/api/fatura/{fatura_id}/onayla", headers=t["headers"])).status_code == 200
    assert await _say(stoklu["tenant_id"], stoklu["id"], StokHareket) == 1
    assert (await client.post(f"/api/fatura/{fatura_id}/iptal", headers=t["headers"])).status_code == 200
    assert await _say(stoklu["tenant_id"], stoklu["id"], StokHareket) == 2


async def test_hizmette_duzeltme_ve_transfer_reddedilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    hizmet = await _urun_ekle(client, t, "H-1", tip="hizmet")
    duz = await client.post(
        "/api/stok/duzeltme",
        json={"urun_id": hizmet["id"], "miktar": "3"},
        headers=t["headers"],
    )
    assert duz.status_code == 422
    assert duz.json()["detail"] == "Hizmet ürünlerinde stok tutulmaz"
    depolar = []
    for kod in ("D1", "D2"):
        r = await client.post("/api/stok/depolar", json={"kod": kod, "ad": kod}, headers=t["headers"])
        assert r.status_code == 201, r.text
        depolar.append(r.json()["id"])
    tr = await client.post(
        "/api/stok/transfer",
        json={"urun_id": hizmet["id"], "kaynak_depo_id": depolar[0], "hedef_depo_id": depolar[1], "miktar": "1"},
        headers=t["headers"],
    )
    assert tr.status_code == 422
    assert tr.json()["detail"] == "Hizmet ürünlerinde stok tutulmaz"


async def test_hizmet_irsaliyeye_eklenemez(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    hizmet = await _urun_ekle(client, t, "H-1", tip="hizmet")
    r = await client.post(
        "/api/irsaliye",
        json={
            "tip": "satis",
            "cari_id": cari,
            "satirlar": [{"urun_id": hizmet["id"], "miktar": "1", "birim": "adet", "birim_fiyat": "100"}],
        },
        headers=t["headers"],
    )
    assert r.status_code == 422, r.text


async def test_hizmet_bakiye_raporunda_gorunmez(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    hizmet = await _urun_ekle(client, t, "H-1", tip="hizmet")
    stoklu = await _urun_ekle(client, t, "S-1")
    r = await client.get("/api/stok/bakiyeler", headers=t["headers"])
    ids = [satir["urun_id"] for satir in r.json()]
    assert stoklu["id"] in ids
    assert hizmet["id"] not in ids


async def test_tip_hareketli_urunde_degistirilemez(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    urun = await _urun_ekle(client, t, "S-1")
    duz = await client.post("/api/stok/duzeltme", json={"urun_id": urun["id"], "miktar": "2"}, headers=t["headers"])
    assert duz.status_code == 201, duz.text
    r = await client.patch(f"/api/stok/{urun['id']}", json={"tip": "hizmet"}, headers=t["headers"])
    assert r.status_code == 422
    bos = await _urun_ekle(client, t, "S-2")
    ok = await client.patch(f"/api/stok/{bos['id']}", json={"tip": "hizmet"}, headers=t["headers"])
    assert ok.status_code == 200, ok.text
    assert ok.json()["tip"] == "hizmet"


async def test_goc_tip_ve_barkod_ice_aktarilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    veri = _xlsx(
        [
            ["Kod", "Ad", "Birim", "KDV Oranı", "Tip", "Barkod"],
            ["H-1", "Danışmanlık", "adet", "20", "hizmet", ""],
            ["S-1", "Kalem", "adet", "20", "stoklu", GECERLI_EAN13],
        ]
    )
    r = await client.post(
        "/api/goc/uygula/stok",
        files={"dosya": ("a.xlsx", veri, XLSX[1])},
        headers=t["headers"],
    )
    assert r.status_code == 200, r.text
    assert r.json()["olusturulan"] == 2
    bulunan = await client.get(f"/api/stok/barkod/{GECERLI_EAN13}", headers=t["headers"])
    assert bulunan.status_code == 200
    assert bulunan.json()["kod"] == "S-1"
    hizmetler = await client.get("/api/stok", params={"tip": "hizmet"}, headers=t["headers"])
    assert [u["kod"] for u in hizmetler.json()] == ["H-1"]


async def test_goc_gecersiz_barkod_ve_hizmet_acilisi_reddedilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    veri = _xlsx(
        [
            ["Kod", "Ad", "Birim", "KDV Oranı", "Tip", "Barkod", "Açılış Miktarı"],
            ["S-1", "Kalem", "adet", "20", "stoklu", "4006381333932", "5"],
            ["H-1", "Danışmanlık", "adet", "20", "hizmet", "", "3"],
        ]
    )
    r = await client.post(
        "/api/goc/uygula/stok",
        files={"dosya": ("a.xlsx", veri, XLSX[1])},
        headers=t["headers"],
    )
    assert r.status_code == 422, r.text
    assert "Barkod geçersiz" in r.text
    assert "Hizmet ürününde açılış miktarı" in r.text
    assert (await client.get("/api/stok", headers=t["headers"])).json() == []


async def test_goc_dosya_ici_barkod_cakismasi(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    veri = _xlsx(
        [
            ["Kod", "Ad", "Birim", "KDV Oranı", "Barkod"],
            ["S-1", "Kalem", "adet", "20", GECERLI_EAN13],
            ["S-2", "Kalem 2", "adet", "20", GECERLI_EAN13],
        ]
    )
    r = await client.post(
        "/api/goc/uygula/stok",
        files={"dosya": ("a.xlsx", veri, XLSX[1])},
        headers=t["headers"],
    )
    assert r.status_code == 422, r.text
    assert "Barkod dosyada başka bir ürün için tekrar ediyor" in r.text
