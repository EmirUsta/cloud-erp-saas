from __future__ import annotations

from pathlib import Path

from httpx import AsyncClient

from tests.test_fatura_belge import (
    ALICI_EMAIL,
    FakeSender,
    _cari,
    _fatura,
    _isleri_bosalt,
    _pdftotext,
    _profil,
    needs_pdftotext,
    sender,
)

URUN_AD = "Hidrolik Pompa Seti"


async def _urun(client: AsyncClient, t: dict, kod: str) -> str:
    r = await client.post(
        "/api/stok",
        json={
            "kod": kod,
            "ad": URUN_AD,
            "birim": "adet",
            "kdv_orani": 20,
            "alis_fiyati": "5",
            "satis_fiyati": "10",
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _aciklamasiz_urunlu_fatura(client: AsyncClient, t: dict) -> str:
    urun_id = await _urun(client, t, "B6-PMP")
    r = await client.post("/api/stok/duzeltme", json={"urun_id": urun_id, "miktar": "10"}, headers=t["headers"])
    assert r.status_code == 201, r.text
    satirlar = [{"urun_id": urun_id, "miktar": "2", "birim_fiyat": "100", "kdv_orani": 20, "birim": "adet"}]
    return await _fatura(client, t, await _cari(client, t), satirlar=satirlar)


@needs_pdftotext
async def test_aciklamasiz_satir_pdfte_urun_adi_gorunur(
    client: AsyncClient, make_tenant, tmp_path: Path
) -> None:
    t = await make_tenant("fb-b6-pdf")
    await _profil(client, t)
    fid = await _aciklamasiz_urunlu_fatura(client, t)

    r = await client.get(f"/api/fatura/{fid}/pdf", headers=t["headers"])
    assert r.status_code == 200, r.text
    assert URUN_AD in _pdftotext(r.content, tmp_path)


async def test_gonder_aciklamasiz_urunlu_satir_2xx_ve_kayit(
    client: AsyncClient, make_tenant, sender: FakeSender
) -> None:
    t = await make_tenant("fb-b6-gonder")
    await _profil(client, t)
    fid = await _aciklamasiz_urunlu_fatura(client, t)

    r = await client.post(f"/api/fatura/{fid}/gonder", json={}, headers=t["headers"])
    assert r.status_code == 201, r.text
    kayit = r.json()
    assert kayit["durum"] == "kuyrukta"
    assert kayit["alici"] == ALICI_EMAIL

    await _isleri_bosalt()
    assert len(sender.calls) == 1
    assert sender.calls[0][3][0].icerik.startswith(b"%PDF")

    liste = await client.get(f"/api/fatura/{fid}/gonderimler", headers=t["headers"])
    assert liste.status_code == 200, liste.text
    assert [k["id"] for k in liste.json()] == [kayit["id"]]


async def test_urunsuz_aciklamasiz_satir_pdf_200(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("fb-b6-urunsuz")
    await _profil(client, t)
    satirlar = [{"miktar": "1", "birim_fiyat": "50", "kdv_orani": 20, "birim": "adet"}]
    fid = await _fatura(client, t, await _cari(client, t), satirlar=satirlar)

    r = await client.get(f"/api/fatura/{fid}/pdf", headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.content.startswith(b"%PDF")
