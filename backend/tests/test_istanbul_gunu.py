from __future__ import annotations

from datetime import date, datetime, timezone

import pytest
from httpx import AsyncClient

from app.core import zaman

GECE_YARISI_SONRASI_UTC = datetime(2026, 10, 31, 21, 30, tzinfo=timezone.utc)
ISTANBUL_KASIM = date(2026, 11, 1)


@pytest.fixture
def istanbul_1_kasim(monkeypatch: pytest.MonkeyPatch) -> date:
    an = GECE_YARISI_SONRASI_UTC.astimezone(zaman.ISTANBUL)
    monkeypatch.setattr(zaman, "simdi_istanbul", lambda: an)
    assert zaman.bugun_istanbul() == ISTANBUL_KASIM
    return ISTANBUL_KASIM


async def _cari(client: AsyncClient, t: dict) -> str:
    r = await client.post(
        "/api/cari", json={"unvan": "Gece Müşteri Ltd.", "vergi_no": None, "tip": "musteri"}, headers=t["headers"]
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _urun(client: AsyncClient, t: dict) -> str:
    r = await client.post(
        "/api/stok",
        json={"kod": "GECE1", "ad": "Gece Ürün", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "5", "satis_fiyati": "10"},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def test_teklif_faturaya_donusumu_istanbul_gununu_kullanir(
    client: AsyncClient, make_tenant, istanbul_1_kasim: date
) -> None:
    t = await make_tenant("gece")
    r = await client.put(
        "/api/efatura/firma-profili",
        json={
            "unvan": "Gece Ölçü Ticaret A.Ş.",
            "vkn": "1234567890",
            "vergi_dairesi": "Kadıköy",
            "adres": "Bağdat Caddesi No: 12",
            "il": "İstanbul",
            "ilce": "Kadıköy",
            "posta_kodu": "34700",
            "email": "muhasebe@gece-olcu.example.com",
        },
        headers=t["headers"],
    )
    assert r.status_code == 200, r.text
    cari = await _cari(client, t)
    r = await client.post(
        "/api/teklif",
        json={
            "cari_id": cari,
            "satirlar": [{"aciklama": "Danışmanlık", "miktar": "1", "birim_fiyat": "100", "kdv_orani": 20}],
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    teklif = r.json()
    assert teklif["tarih"] == "2026-11-01"

    for adim in ("gonder", "kabul"):
        r = await client.post(f"/api/teklif/{teklif['id']}/{adim}", headers=t["headers"])
        assert r.status_code == 200, r.text
    r = await client.post(f"/api/teklif/{teklif['id']}/faturala", headers=t["headers"])
    assert r.status_code == 200, r.text
    fatura_id = (await client.get(f"/api/teklif/{teklif['id']}", headers=t["headers"])).json()["fatura_id"]
    fatura = (await client.get(f"/api/fatura/{fatura_id}", headers=t["headers"])).json()
    assert fatura["tarih"] == "2026-11-01"


async def test_irsaliyeden_faturaya_donusum_istanbul_gununu_kullanir(
    client: AsyncClient, make_tenant, istanbul_1_kasim: date
) -> None:
    t = await make_tenant("gece")
    cari = await _cari(client, t)
    urun = await _urun(client, t)
    r = await client.post(
        "/api/stok/duzeltme", json={"urun_id": urun, "miktar": "10"}, headers=t["headers"]
    )
    assert r.status_code == 201, r.text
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
    assert irs["tarih"] == "2026-11-01"
    assert (await client.post(f"/api/irsaliye/{irs['id']}/onayla", headers=t["headers"])).status_code == 200
    r = await client.post(f"/api/irsaliye/{irs['id']}/fatura", headers=t["headers"])
    assert r.status_code == 201, r.text
    assert r.json()["tarih"] == "2026-11-01"


async def test_cek_islem_gunu_istanbul_gunudur(client: AsyncClient, make_tenant, istanbul_1_kasim: date) -> None:
    t = await make_tenant("gece")
    cari = await _cari(client, t)
    r = await client.post(
        "/api/cek",
        json={
            "tur": "alinan_cek",
            "no": "GECE-1",
            "banka_adi": "Akbank",
            "vade": "2030-12-31",
            "tutar": "1000",
            "cari_id": cari,
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    r = await client.get(f"/api/cek/{r.json()['id']}", headers=t["headers"])
    assert r.status_code == 200, r.text
    ilk = r.json()["hareketler"][0]
    assert ilk["tarih"].startswith("2026-11-01T00:00:00")


async def test_fatura_tarihi_bos_iken_istanbul_gunu(client: AsyncClient, make_tenant, istanbul_1_kasim: date) -> None:
    t = await make_tenant("gece")
    cari = await _cari(client, t)
    r = await client.post(
        "/api/fatura",
        json={
            "tip": "satis",
            "cari_id": cari,
            "satirlar": [{"miktar": "1", "birim_fiyat": "100", "kdv_orani": 20, "aciklama": "Hizmet"}],
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    assert r.json()["tarih"] == "2026-11-01"
