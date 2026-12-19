from __future__ import annotations

from httpx import AsyncClient
from lxml import etree

PROFIL = {
    "unvan": "Test AS",
    "vkn": "1234567890",
    "vergi_dairesi": "Kadikoy",
    "adres": "Cadde 1",
    "il": "Istanbul",
    "ilce": "Kadikoy",
}

URUN_ADI = "Kablosuz Klavye Pro"


async def _urun_faturasi(client: AsyncClient, t: dict, aciklama: str | None) -> str:
    h = t["headers"]
    r = await client.put("/api/efatura/firma-profili", json=PROFIL, headers=h)
    assert r.status_code == 200, r.text
    r = await client.post("/api/stok", json={"kod": "KLV-01", "ad": URUN_ADI, "birim": "adet", "kdv_orani": 20, "alis_fiyati": "50", "satis_fiyati": "100"}, headers=h)
    assert r.status_code == 201, r.text
    urun_id = r.json()["id"]
    r = await client.post("/api/stok/duzeltme", json={"urun_id": urun_id, "miktar": "10"}, headers=h)
    assert r.status_code == 201, r.text
    r = await client.post(
        "/api/cari",
        json={"unvan": "Acme", "vergi_no": "9876543217", "tip": "musteri"},
        headers=h,
    )
    assert r.status_code == 201, r.text
    satir = {"urun_id": urun_id, "miktar": "2", "birim_fiyat": "100", "kdv_orani": 20, "birim": "adet"}
    if aciklama is not None:
        satir["aciklama"] = aciklama
    r = await client.post("/api/fatura", json={"tip": "satis", "cari_id": r.json()["id"], "satirlar": [satir]}, headers=h)
    assert r.status_code == 201, r.text
    fid = r.json()["id"]
    r = await client.post(f"/api/fatura/{fid}/onayla", headers=h)
    assert r.status_code == 200, r.text
    return fid


async def test_aciklamasiz_urunlu_satirda_urun_adi_xmlde(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    fid = await _urun_faturasi(client, t, aciklama=None)
    r = await client.get(f"/api/efatura/fatura/{fid}/xml", headers=t["headers"])
    assert r.status_code == 200, r.text
    root = etree.fromstring(r.content)
    names = [el.text for el in root.iter("{*}Name")]
    assert URUN_ADI in names
    assert "Kalem" not in names


async def test_aciklamali_satirda_aciklama_kazanir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    fid = await _urun_faturasi(client, t, aciklama="Ozel Aciklama")
    r = await client.get(f"/api/efatura/fatura/{fid}/xml", headers=t["headers"])
    assert r.status_code == 200, r.text
    root = etree.fromstring(r.content)
    names = [el.text for el in root.iter("{*}Name")]
    assert "Ozel Aciklama" in names
    assert URUN_ADI not in names
