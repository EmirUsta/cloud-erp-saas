from __future__ import annotations

from decimal import Decimal

from httpx import AsyncClient


async def _cari(client: AsyncClient, t: dict) -> str:
    r = await client.post(
        "/api/cari", json={"unvan": "Acme", "vergi_no": None, "tip": "musteri"}, headers=t["headers"]
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _urun(client: AsyncClient, t: dict, ad: str) -> str:
    r = await client.post(
        "/api/stok",
        json={
            "kod": "AC1",
            "ad": ad,
            "birim": "adet",
            "kdv_orani": 20,
            "alis_fiyati": "5",
            "satis_fiyati": "10",
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _stok_girisi(client: AsyncClient, t: dict, urun: str, miktar: str) -> None:
    r = await client.post(
        "/api/stok/duzeltme", json={"urun_id": urun, "miktar": miktar}, headers=t["headers"]
    )
    assert r.status_code == 201, r.text


async def test_aciklamasiz_irsaliye_satiri_urun_adi_ile_faturalanir(
    client: AsyncClient, make_tenant
) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    urun = await _urun(client, t, "Ozel Urun Adi")
    await _stok_girisi(client, t, urun, "10")

    r = await client.post(
        "/api/irsaliye",
        json={
            "tip": "satis",
            "cari_id": cari,
            "satirlar": [
                {"urun_id": urun, "miktar": "3", "birim": "adet", "birim_fiyat": "100", "aciklama": None}
            ],
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    irs_id = r.json()["id"]

    onay = await client.post(f"/api/irsaliye/{irs_id}/onayla", headers=t["headers"])
    assert onay.status_code == 200, onay.text

    fatura_r = await client.post(f"/api/irsaliye/{irs_id}/fatura", headers=t["headers"])
    assert fatura_r.status_code == 201, fatura_r.text
    satir = fatura_r.json()["satirlar"][0]
    assert satir["aciklama"] == "Ozel Urun Adi"
    assert Decimal(satir["miktar"]) == Decimal("3")
