from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient

from app.core.hatalar import FIRMA_PROFILI_EKSIK_KODU, FIRMA_PROFILI_EKSIK_MESAJI, HATA_KODU_BASLIGI

SATIRLAR = [
    {"aciklama": "Danışmanlık", "miktar": "3", "birim_fiyat": "100", "kdv_orani": 20},
]


async def _cari(client: AsyncClient, t: dict) -> str:
    r = await client.post(
        "/api/cari",
        json={"unvan": "Profilsiz Müşteri Ltd.", "vergi_no": "9876543217", "tip": "musteri"},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _onayli_fatura(client: AsyncClient, t: dict, cari_id: str) -> str:
    r = await client.post(
        "/api/fatura",
        json={"tip": "satis", "cari_id": cari_id, "satirlar": SATIRLAR},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    fid = r.json()["id"]
    r = await client.post(f"/api/fatura/{fid}/onayla", headers=t["headers"])
    assert r.status_code == 200, r.text
    return fid


def _firma_profili_eksik_mi(r) -> None:
    assert r.status_code == 422, r.text
    assert r.json() == {"detail": FIRMA_PROFILI_EKSIK_MESAJI}
    assert r.headers[HATA_KODU_BASLIGI] == FIRMA_PROFILI_EKSIK_KODU


async def test_fatura_pdf_firma_profili_yoksa_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("fpe-fatura")
    fid = await _onayli_fatura(client, t, await _cari(client, t))
    r = await client.get(f"/api/fatura/{fid}/pdf", headers=t["headers"])
    _firma_profili_eksik_mi(r)


async def test_teklif_pdf_firma_profili_yoksa_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("fpe-teklif")
    cari = await _cari(client, t)
    r = await client.post(
        "/api/teklif", json={"cari_id": cari, "satirlar": SATIRLAR}, headers=t["headers"]
    )
    assert r.status_code == 201, r.text
    teklif_id = r.json()["id"]
    r = await client.get(f"/api/teklif/{teklif_id}/pdf", headers=t["headers"])
    _firma_profili_eksik_mi(r)


async def test_firma_profili_get_eksikken_404_kalir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("fpe-get")
    r = await client.get("/api/efatura/firma-profili", headers=t["headers"])
    assert r.status_code == 404
