from __future__ import annotations

import re
import uuid
from datetime import date
from decimal import Decimal

from httpx import AsyncClient
from sqlalchemy import text

from app.core.db import get_sessionmaker, set_tenant


async def _cari(client: AsyncClient, t: dict, unvan: str = "Acme") -> str:
    r = await client.post(
        "/api/cari", json={"unvan": unvan, "vergi_no": None, "tip": "musteri"}, headers=t["headers"]
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _urun(client: AsyncClient, t: dict, kod: str = "P1") -> str:
    r = await client.post(
        "/api/stok",
        json={
            "kod": kod,
            "ad": "Urun",
            "birim": "adet",
            "kdv_orani": 20,
            "alis_fiyati": "5",
            "satis_fiyati": "10",
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _depo(client: AsyncClient, t: dict, kod: str) -> str:
    r = await client.post("/api/stok/depolar", json={"kod": kod, "ad": f"Depo {kod}"}, headers=t["headers"])
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _stok_girisi(client: AsyncClient, t: dict, urun: str, miktar: str, depo: str | None = None) -> None:
    body: dict = {"urun_id": urun, "miktar": miktar}
    if depo is not None:
        body["depo_id"] = depo
    r = await client.post("/api/stok/duzeltme", json=body, headers=t["headers"])
    assert r.status_code == 201, r.text


async def _bakiye(client: AsyncClient, t: dict, urun: str, depo: str | None = None) -> Decimal:
    params = {"depo_id": depo} if depo is not None else None
    r = await client.get(f"/api/stok/{urun}/bakiye", params=params, headers=t["headers"])
    assert r.status_code == 200, r.text
    return Decimal(r.json()["bakiye"])


async def _cari_bakiye(client: AsyncClient, t: dict, cari: str) -> Decimal:
    r = await client.get(f"/api/cari-hareket/bakiye/{cari}", headers=t["headers"])
    assert r.status_code == 200, r.text
    return Decimal(r.json()["bakiye"])


def _satir(urun: str, miktar: str = "3", birim_fiyat: str | None = "100", **over) -> dict:
    body = {"urun_id": urun, "miktar": miktar, "birim": "adet", "birim_fiyat": birim_fiyat}
    body.update(over)
    return body


async def _irsaliye(client: AsyncClient, t: dict, tip: str, cari: str, satirlar: list[dict], **over) -> dict:
    body = {"tip": tip, "cari_id": cari, "satirlar": satirlar}
    body.update(over)
    r = await client.post("/api/irsaliye", json=body, headers=t["headers"])
    assert r.status_code == 201, r.text
    return r.json()


async def _islem(client: AsyncClient, t: dict, irsaliye_id: str, islem: str):
    return await client.post(f"/api/irsaliye/{irsaliye_id}/{islem}", headers=t["headers"])


async def _onayli_satis(client: AsyncClient, t: dict, cari: str, urun: str, depo: str | None = None, miktar: str = "3") -> dict:
    extra = {"depo_id": depo} if depo is not None else {}
    irs = await _irsaliye(client, t, "satis", cari, [_satir(urun, miktar=miktar)], **extra)
    r = await _islem(client, t, irs["id"], "onayla")
    assert r.status_code == 200, r.text
    return r.json()


async def test_satis_onay_depo_bazinda_stok_dusurur(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    urun = await _urun(client, t)
    await _stok_girisi(client, t, urun, "10")
    merkez = next(d["id"] for d in (await client.get("/api/stok/depolar", headers=t["headers"])).json() if d["varsayilan"])
    d2 = await _depo(client, t, "D2")
    await _stok_girisi(client, t, urun, "5", d2)

    irs = await _irsaliye(client, t, "satis", cari, [_satir(urun)], depo_id=d2)
    assert irs["durum"] == "taslak"
    assert irs["no"] is None
    assert await _bakiye(client, t, urun, d2) == Decimal("5")

    onayli = (await _islem(client, t, irs["id"], "onayla")).json()
    assert onayli["durum"] == "onayli"
    assert re.fullmatch(rf"IRS{date.today().year}\d{{9}}", onayli["no"])
    assert await _bakiye(client, t, urun, d2) == Decimal("2")
    assert await _bakiye(client, t, urun, merkez) == Decimal("10")
    assert await _cari_bakiye(client, t, cari) == Decimal("0")


async def test_alis_onay_giris_ve_no_kurali(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    urun = await _urun(client, t)
    sonuc = await client.post(
        "/api/irsaliye",
        json={"tip": "alis", "cari_id": cari, "satirlar": [_satir(urun)]},
        headers=t["headers"],
    )
    assert sonuc.status_code == 422
    sonuc = await client.post(
        "/api/irsaliye",
        json={"tip": "satis", "cari_id": cari, "no": "X1", "satirlar": [_satir(urun)]},
        headers=t["headers"],
    )
    assert sonuc.status_code == 422

    irs = await _irsaliye(client, t, "alis", cari, [_satir(urun, miktar="4", birim_fiyat=None)], no="TDF-77")
    assert irs["no"] == "TDF-77"
    assert irs["satirlar"][0]["birim_fiyat"] is None
    onayli = (await _islem(client, t, irs["id"], "onayla")).json()
    assert onayli["durum"] == "onayli"
    assert onayli["no"] == "TDF-77"
    assert await _bakiye(client, t, urun) == Decimal("4")
    assert await _cari_bakiye(client, t, cari) == Decimal("0")


async def test_iptal_ters_stok_hareketi_ve_tekrar_iptal(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    urun = await _urun(client, t)
    await _stok_girisi(client, t, urun, "10")
    irs = await _onayli_satis(client, t, cari, urun)
    assert await _bakiye(client, t, urun) == Decimal("7")

    iptal = await _islem(client, t, irs["id"], "iptal")
    assert iptal.status_code == 200, iptal.text
    assert iptal.json()["durum"] == "iptal"
    assert await _bakiye(client, t, urun) == Decimal("10")
    assert (await _islem(client, t, irs["id"], "iptal")).status_code == 409


async def test_taslak_iptal_stok_etkilemez(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    urun = await _urun(client, t)
    await _stok_girisi(client, t, urun, "10")
    irs = await _irsaliye(client, t, "satis", cari, [_satir(urun)])
    iptal = await _islem(client, t, irs["id"], "iptal")
    assert iptal.status_code == 200
    assert iptal.json()["durum"] == "iptal"
    assert await _bakiye(client, t, urun) == Decimal("10")
    assert (await _islem(client, t, irs["id"], "onayla")).status_code == 409


async def test_faturaya_donusturme_stok_cift_dusmez(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    urun = await _urun(client, t)
    await _stok_girisi(client, t, urun, "10")
    irs = await _onayli_satis(client, t, cari, urun)
    assert await _bakiye(client, t, urun) == Decimal("7")

    r = await _islem(client, t, irs["id"], "fatura")
    assert r.status_code == 201, r.text
    fatura = r.json()
    assert fatura["durum"] == "taslak"
    assert fatura["satirlar"][0]["irsaliye_satir_id"] is not None
    assert fatura["genel_toplam"] == "360.0000"

    onay = await client.post(f"/api/fatura/{fatura['id']}/onayla", headers=t["headers"])
    assert onay.status_code == 200, onay.text
    assert await _bakiye(client, t, urun) == Decimal("7")
    assert await _cari_bakiye(client, t, cari) == Decimal("360")

    irs_son = (await client.get(f"/api/irsaliye/{irs['id']}", headers=t["headers"])).json()
    assert irs_son["durum"] == "faturalandi"
    assert irs_son["fatura_id"] == fatura["id"]


async def test_faturali_irsaliye_iptal_409(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    urun = await _urun(client, t)
    await _stok_girisi(client, t, urun, "10")
    irs = await _onayli_satis(client, t, cari, urun)
    assert (await _islem(client, t, irs["id"], "fatura")).status_code == 201

    iptal = await _islem(client, t, irs["id"], "iptal")
    assert iptal.status_code == 409
    assert await _bakiye(client, t, urun) == Decimal("7")


async def test_fatura_iptali_irsaliyeyi_onayliya_dondurur(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    urun = await _urun(client, t)
    await _stok_girisi(client, t, urun, "10")
    irs = await _onayli_satis(client, t, cari, urun)
    fatura = (await _islem(client, t, irs["id"], "fatura")).json()
    assert (await client.post(f"/api/fatura/{fatura['id']}/onayla", headers=t["headers"])).status_code == 200

    iptal = await client.post(f"/api/fatura/{fatura['id']}/iptal", headers=t["headers"])
    assert iptal.status_code == 200, iptal.text
    assert await _bakiye(client, t, urun) == Decimal("7")
    assert await _cari_bakiye(client, t, cari) == Decimal("0")

    irs_son = (await client.get(f"/api/irsaliye/{irs['id']}", headers=t["headers"])).json()
    assert irs_son["durum"] == "onayli"
    assert irs_son["fatura_id"] is None

    yeniden = await _islem(client, t, irs["id"], "fatura")
    assert yeniden.status_code == 201, yeniden.text
    assert (await _islem(client, t, irs["id"], "iptal")).status_code == 409


async def test_taslak_fatura_silinince_irsaliye_serbest_kalir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    urun = await _urun(client, t)
    await _stok_girisi(client, t, urun, "10")
    irs = await _onayli_satis(client, t, cari, urun)
    fatura = (await _islem(client, t, irs["id"], "fatura")).json()

    sil = await client.delete(f"/api/fatura/{fatura['id']}", headers=t["headers"])
    assert sil.status_code == 204
    irs_son = (await client.get(f"/api/irsaliye/{irs['id']}", headers=t["headers"])).json()
    assert irs_son["durum"] == "onayli"
    assert irs_son["fatura_id"] is None


async def test_faturalanmis_satir_fatura_duzenlemesi_409(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    urun = await _urun(client, t)
    await _stok_girisi(client, t, urun, "10")
    irs = await _onayli_satis(client, t, cari, urun)
    fatura = (await _islem(client, t, irs["id"], "fatura")).json()

    yeni_satir = [{"urun_id": urun, "miktar": "1", "birim_fiyat": "50", "kdv_orani": 20}]
    r = await client.patch(f"/api/fatura/{fatura['id']}", json={"satirlar": yeni_satir}, headers=t["headers"])
    assert r.status_code == 409
    r = await client.patch(
        f"/api/fatura/{fatura['id']}", json={"aciklama": "not"}, headers=t["headers"]
    )
    assert r.status_code == 200


async def test_birlestirip_tek_faturaya(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    diger_cari = await _cari(client, t, "Baska")
    urun = await _urun(client, t)
    await _stok_girisi(client, t, urun, "20")
    a = await _onayli_satis(client, t, cari, urun, miktar="2")
    b = await _onayli_satis(client, t, cari, urun, miktar="3")
    c = await _onayli_satis(client, t, diger_cari, urun, miktar="1")

    karisik = await client.post(
        "/api/irsaliye/fatura", json={"irsaliye_ids": [a["id"], c["id"]]}, headers=t["headers"]
    )
    assert karisik.status_code == 422

    tekrar = await client.post(
        "/api/irsaliye/fatura", json={"irsaliye_ids": [a["id"], a["id"]]}, headers=t["headers"]
    )
    assert tekrar.status_code == 422

    r = await client.post(
        "/api/irsaliye/fatura", json={"irsaliye_ids": [a["id"], b["id"]]}, headers=t["headers"]
    )
    assert r.status_code == 201, r.text
    fatura = r.json()
    assert len(fatura["satirlar"]) == 2
    assert fatura["cari_id"] == cari

    for irs_id in (a["id"], b["id"]):
        irs_son = (await client.get(f"/api/irsaliye/{irs_id}", headers=t["headers"])).json()
        assert irs_son["durum"] == "faturalandi"
        assert irs_son["fatura_id"] == fatura["id"]

    ayni_tekrar = await client.post(
        "/api/irsaliye/fatura", json={"irsaliye_ids": [b["id"]]}, headers=t["headers"]
    )
    assert ayni_tekrar.status_code == 409


async def test_rapor_faturalanmamis_filtresi(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    urun = await _urun(client, t)
    await _stok_girisi(client, t, urun, "20")
    bekleyen = await _onayli_satis(client, t, cari, urun)
    faturali = await _onayli_satis(client, t, cari, urun)
    await _irsaliye(client, t, "satis", cari, [_satir(urun)])
    assert (await _islem(client, t, faturali["id"], "fatura")).status_code == 201

    liste = (await client.get("/api/irsaliye", params={"faturalanmamis": "true"}, headers=t["headers"])).json()
    assert [x["id"] for x in liste] == [bekleyen["id"]]
    tumu = (await client.get("/api/irsaliye", headers=t["headers"])).json()
    assert len(tumu) == 3


async def test_irsaliye_tenant_izolasyonu_ve_rls(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("a")
    b = await make_tenant("b")
    cari_a = await _cari(client, a)
    urun_a = await _urun(client, a)
    await _stok_girisi(client, a, urun_a, "10")
    irs = await _onayli_satis(client, a, cari_a, urun_a)

    assert (await client.get(f"/api/irsaliye/{irs['id']}", headers=b["headers"])).status_code == 404
    assert (await _islem(client, b, irs["id"], "iptal")).status_code == 404
    assert (await client.get("/api/irsaliye", headers=b["headers"])).json() == []

    tid_a = uuid.UUID((await client.get("/api/auth/me", headers=a["headers"])).json()["tenant_id"])
    tid_b = uuid.UUID((await client.get("/api/auth/me", headers=b["headers"])).json()["tenant_id"])
    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, tid_b)
            assert (await s.execute(text("SELECT count(*) FROM irsaliyeler"))).scalar_one() == 0
            assert (await s.execute(text("SELECT count(*) FROM irsaliye_satirlari"))).scalar_one() == 0
    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, tid_a)
            assert (await s.execute(text("SELECT count(*) FROM irsaliyeler"))).scalar_one() == 1
