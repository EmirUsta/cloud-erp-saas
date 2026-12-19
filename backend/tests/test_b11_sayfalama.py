from __future__ import annotations

from decimal import Decimal

import pytest
from httpx import AsyncClient
from openpyxl import load_workbook
import io

from tests.test_cek import _cari as _cek_cari, _cek
from tests.test_kullanici_yetki import _kullanici_olustur
from tests.test_rapor import _cari, _hesap, _onayli_fatura, _tahsilat


async def test_cari_bakiyeler_sayfalama(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("b11cb")
    for ad in ("A", "B", "C"):
        await _cari(client, t, ad)
    tam = (await client.get("/api/rapor/cari-bakiyeler", headers=t["headers"])).json()
    assert len(tam) == 3
    sayfa1 = (await client.get("/api/rapor/cari-bakiyeler", params={"limit": 2}, headers=t["headers"])).json()
    sayfa2 = (
        await client.get("/api/rapor/cari-bakiyeler", params={"limit": 2, "offset": 2}, headers=t["headers"])
    ).json()
    assert len(sayfa1) == 2 and len(sayfa2) == 1
    assert sayfa1 + sayfa2 == tam
    bos = (await client.get("/api/rapor/cari-bakiyeler", params={"offset": 10}, headers=t["headers"])).json()
    assert bos == []


async def test_cari_bakiyeler_export_sayfalanmaz(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("b11ex")
    for ad in ("A", "B", "C"):
        await _cari(client, t, ad)
    r = await client.get(
        "/api/rapor/cari-bakiyeler", params={"format": "xlsx", "limit": 1}, headers=t["headers"]
    )
    assert r.status_code == 200
    assert load_workbook(io.BytesIO(r.content)).active.max_row == 4


@pytest.mark.parametrize("ad,params", [
    ("cari-bakiyeler", {"limit": 0}),
    ("cari-bakiyeler", {"limit": 501}),
    ("cari-bakiyeler", {"offset": -1}),
])
async def test_sayfalama_sinirlari_dogrulanir(client: AsyncClient, make_tenant, ad: str, params: dict) -> None:
    t = await make_tenant("b11sn")
    r = await client.get(f"/api/rapor/{ad}", params=params, headers=t["headers"])
    assert r.status_code == 422


async def test_ekstre_bakiye_satir_toplamina_esit(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("b11ek")
    cari = await _cari(client, t)
    hesap = await _hesap(client, t)
    await _onayli_fatura(client, t, cari, None)
    await _tahsilat(client, t, hesap, cari, "100", "2020-01-15T10:00:00Z")
    await _tahsilat(client, t, hesap, cari, "40", "2020-01-15T10:00:00Z")
    await _tahsilat(client, t, hesap, cari, "25.5", "2020-03-10T10:00:00Z")
    await _onayli_fatura(client, t, cari, None)
    for params in ({}, {"baslangic": "2020-01-15", "bitis": "2030-12-31"}, {"bitis": "2020-02-01"}):
        r = await client.get(f"/api/rapor/cari-ekstre/{cari}", params=params, headers=t["headers"])
        assert r.status_code == 200, r.text
        e = r.json()
        calisan = Decimal(e["acilis_bakiyesi"])
        for s in e["satirlar"]:
            calisan += Decimal(s["borc"]) - Decimal(s["alacak"])
            assert Decimal(s["bakiye"]) == calisan
        assert Decimal(e["kapanis_bakiyesi"]) == calisan
        assert Decimal(e["toplam_borc"]) - Decimal(e["toplam_alacak"]) == calisan - Decimal(e["acilis_bakiyesi"])


async def test_ekstre_bos_aralik_kapanis_acilis(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("b11eb")
    cari = await _cari(client, t)
    hesap = await _hesap(client, t)
    await _tahsilat(client, t, hesap, cari, "100", "2020-01-15T10:00:00Z")
    r = await client.get(
        f"/api/rapor/cari-ekstre/{cari}",
        params={"baslangic": "2021-01-01", "bitis": "2021-12-31"},
        headers=t["headers"],
    )
    e = r.json()
    assert e["satirlar"] == []
    assert Decimal(e["acilis_bakiyesi"]) == Decimal("-100")
    assert Decimal(e["kapanis_bakiyesi"]) == Decimal("-100")


async def test_firma_kurlari_sayfalama(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("b11dv")
    kayitlar = [
        ("2026-01-05", "EUR"),
        ("2026-01-05", "USD"),
        ("2026-01-06", "EUR"),
        ("2026-01-07", "USD"),
    ]
    for tarih, pb in kayitlar:
        r = await client.post(
            "/api/doviz/firma-kurlari",
            json={"tarih": tarih, "para_birimi": pb, "kur": "50.000000", "aciklama": "t"},
            headers=t["headers"],
        )
        assert r.status_code == 201, r.text
    tam = (await client.get("/api/doviz/firma-kurlari", headers=t["headers"])).json()
    assert len(tam) == 4
    anahtar = [(k["tarih"], k["para_birimi"]) for k in tam]
    assert anahtar == [
        ("2026-01-07", "USD"),
        ("2026-01-06", "EUR"),
        ("2026-01-05", "EUR"),
        ("2026-01-05", "USD"),
    ]
    birlesik: list[dict] = []
    for offset in (0, 2):
        birlesik += (
            await client.get(
                "/api/doviz/firma-kurlari", params={"limit": 2, "offset": offset}, headers=t["headers"]
            )
        ).json()
    assert birlesik == tam
    assert (await client.get("/api/doviz/firma-kurlari", params={"limit": 501}, headers=t["headers"])).status_code == 422


async def test_cek_vade_raporu_sayfalama(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("b11cek")
    cari = await _cek_cari(client, t)
    for i in range(3):
        await _cek(client, t, "alinan_cek", cari, f"C{i}", vade="2030-01-0" + str(i + 1))
    tam = (
        await client.get("/api/cek/vade-raporu", params={"gun": 3650}, headers=t["headers"])
    ).json()["kalemler"]
    assert len(tam) == 3
    sayfa = (
        await client.get(
            "/api/cek/vade-raporu", params={"gun": 3650, "limit": 2, "offset": 1}, headers=t["headers"]
        )
    ).json()
    assert sayfa["kalemler"] == tam[1:3]
    assert sum(x["adet"] for x in sayfa["toplamlar"]) == 3


async def test_kullanici_listesi_sayfalama(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("b11ku")
    await _kullanici_olustur(client, t, "satis")
    await _kullanici_olustur(client, t, "muhasebe")
    tam = (await client.get("/api/kullanicilar", headers=t["headers"])).json()
    assert len(tam) == 3
    birlesik: list[dict] = []
    for offset in (0, 2):
        birlesik += (
            await client.get("/api/kullanicilar", params={"limit": 2, "offset": offset}, headers=t["headers"])
        ).json()
    assert birlesik == tam
    assert (await client.get("/api/kullanicilar", params={"limit": 0}, headers=t["headers"])).status_code == 422
