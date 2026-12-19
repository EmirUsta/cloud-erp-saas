from __future__ import annotations

import asyncio
from decimal import Decimal

from httpx import AsyncClient

from app.modules.stok.schemas import UrunTip

PROFIL = {"unvan": "Negatif Stok Ltd", "vkn": "1234567890"}


async def _cari(client: AsyncClient, t: dict) -> str:
    r = await client.post(
        "/api/cari", json={"unvan": "Acme", "vergi_no": None, "tip": "musteri"}, headers=t["headers"]
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _urun(client: AsyncClient, t: dict, kod: str = "NS1", ad: str = "Vida", tip: str = "stoklu") -> str:
    r = await client.post(
        "/api/stok",
        json={
            "kod": kod,
            "ad": ad,
            "birim": "adet",
            "kdv_orani": 20,
            "alis_fiyati": "5",
            "satis_fiyati": "10",
            "tip": tip,
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _stok_girisi(client: AsyncClient, t: dict, urun: str, miktar: str) -> None:
    r = await client.post("/api/stok/duzeltme", json={"urun_id": urun, "miktar": miktar}, headers=t["headers"])
    assert r.status_code == 201, r.text


async def _stok(client: AsyncClient, t: dict, urun: str) -> Decimal:
    r = await client.get(f"/api/stok/{urun}/bakiye", headers=t["headers"])
    assert r.status_code == 200, r.text
    return Decimal(r.json()["bakiye"])


async def _cari_bakiye(client: AsyncClient, t: dict, cari: str) -> Decimal:
    r = await client.get(f"/api/cari-hareket/bakiye/{cari}", headers=t["headers"])
    assert r.status_code == 200, r.text
    return Decimal(r.json()["bakiye"])


async def _satis_taslak(client: AsyncClient, t: dict, cari: str, urun: str, miktar: str) -> dict:
    r = await client.post(
        "/api/fatura",
        json={
            "tip": "satis",
            "cari_id": cari,
            "satirlar": [{"urun_id": urun, "miktar": miktar, "birim_fiyat": "100", "kdv_orani": 20}],
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _firma_negatif_stok(client: AsyncClient, t: dict, izin: bool) -> None:
    r = await client.put(
        "/api/efatura/firma-profili",
        json={**PROFIL, "negatif_stok_izni": izin},
        headers=t["headers"],
    )
    assert r.status_code == 200, r.text


async def test_firma_ayari_varsayilan_false_ve_okunur_yazilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("ns-ayar")
    r = await client.put("/api/efatura/firma-profili", json=PROFIL, headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.json()["negatif_stok_izni"] is False
    await _firma_negatif_stok(client, t, True)
    r = await client.get("/api/efatura/firma-profili", headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.json()["negatif_stok_izni"] is True


async def test_stoksuz_satis_varsayilanda_409_ve_taslak_kalir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("ns-stoksuz")
    cari = await _cari(client, t)
    urun = await _urun(client, t, ad="Civata")
    f = await _satis_taslak(client, t, cari, urun, "5")

    r = await client.post(f"/api/fatura/{f['id']}/onayla", headers=t["headers"])
    assert r.status_code == 409, r.text
    assert r.json()["detail"] == "Stok yetersiz: Civata (mevcut 0, istenen 5)"

    assert await _stok(client, t, urun) == Decimal("0")
    assert await _cari_bakiye(client, t, cari) == Decimal("0")
    got = (await client.get(f"/api/fatura/{f['id']}", headers=t["headers"])).json()
    assert got["durum"] == "taslak" and got["no"] is None


async def test_kismi_stok_yetersizligi_mevcut_ve_istenen_bildirir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("ns-kismi")
    cari = await _cari(client, t)
    urun = await _urun(client, t, ad="Somun")
    await _stok_girisi(client, t, urun, "2")
    f = await _satis_taslak(client, t, cari, urun, "5")

    r = await client.post(f"/api/fatura/{f['id']}/onayla", headers=t["headers"])
    assert r.status_code == 409, r.text
    assert r.json()["detail"] == "Stok yetersiz: Somun (mevcut 2, istenen 5)"
    assert await _stok(client, t, urun) == Decimal("2")


async def test_ayar_acikken_eski_davranis_stok_eksiye_duser(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("ns-acik")
    await _firma_negatif_stok(client, t, True)
    cari = await _cari(client, t)
    urun = await _urun(client, t)
    f = await _satis_taslak(client, t, cari, urun, "5")

    r = await client.post(f"/api/fatura/{f['id']}/onayla", headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.json()["durum"] == "onayli"
    assert await _stok(client, t, urun) == Decimal("-5")


async def test_hizmet_urunu_stok_kontrolunden_muaf(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("ns-hizmet")
    cari = await _cari(client, t)
    urun = await _urun(client, t, kod="HZM1", ad="Montaj hizmeti", tip=UrunTip.hizmet.value)
    f = await _satis_taslak(client, t, cari, urun, "5")

    r = await client.post(f"/api/fatura/{f['id']}/onayla", headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.json()["durum"] == "onayli"
    assert await _cari_bakiye(client, t, cari) == Decimal("600")


async def test_irsaliye_satis_stoksuz_409_ve_taslak_kalir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("ns-irs")
    cari = await _cari(client, t)
    urun = await _urun(client, t)
    await _stok_girisi(client, t, urun, "1")
    r = await client.post(
        "/api/irsaliye",
        json={
            "tip": "satis",
            "cari_id": cari,
            "satirlar": [{"urun_id": urun, "miktar": "3", "birim": "adet", "birim_fiyat": "100"}],
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    irs = r.json()

    r = await client.post(f"/api/irsaliye/{irs['id']}/onayla", headers=t["headers"])
    assert r.status_code == 409, r.text
    assert r.json()["detail"] == "Stok yetersiz: Vida (mevcut 1, istenen 3)"
    assert await _stok(client, t, urun) == Decimal("1")
    got = (await client.get(f"/api/irsaliye/{irs['id']}", headers=t["headers"])).json()
    assert got["durum"] == "taslak"


async def test_irsaliyeden_faturalanan_satir_stogu_ikinci_kez_kontrol_etmez(
    client: AsyncClient, make_tenant
) -> None:
    t = await make_tenant("ns-irs-fat")
    cari = await _cari(client, t)
    urun = await _urun(client, t)
    await _stok_girisi(client, t, urun, "3")
    r = await client.post(
        "/api/irsaliye",
        json={
            "tip": "satis",
            "cari_id": cari,
            "satirlar": [{"urun_id": urun, "miktar": "3", "birim": "adet", "birim_fiyat": "100"}],
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    irs = r.json()
    assert (await client.post(f"/api/irsaliye/{irs['id']}/onayla", headers=t["headers"])).status_code == 200
    assert await _stok(client, t, urun) == Decimal("0")

    r = await client.post(f"/api/irsaliye/{irs['id']}/fatura", headers=t["headers"])
    assert r.status_code == 201, r.text
    onay = await client.post(f"/api/fatura/{r.json()['id']}/onayla", headers=t["headers"])
    assert onay.status_code == 200, onay.text
    assert await _stok(client, t, urun) == Decimal("0")


async def test_eszamanli_iki_onay_stogu_asamaz(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("ns-esz")
    cari = await _cari(client, t)
    urun = await _urun(client, t)
    await _stok_girisi(client, t, urun, "4")
    f1 = await _satis_taslak(client, t, cari, urun, "3")
    f2 = await _satis_taslak(client, t, cari, urun, "3")

    sonuclar = await asyncio.gather(
        client.post(f"/api/fatura/{f1['id']}/onayla", headers=t["headers"]),
        client.post(f"/api/fatura/{f2['id']}/onayla", headers=t["headers"]),
    )

    assert sorted(r.status_code for r in sonuclar) == [200, 409], [r.text for r in sonuclar]
    assert await _stok(client, t, urun) == Decimal("1")
