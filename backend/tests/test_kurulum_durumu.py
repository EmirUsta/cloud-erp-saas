from __future__ import annotations

import uuid

from httpx import AsyncClient

KURULUM_URL = "/api/panel/kurulum"
ADIM_KODLARI = [
    "firma_profili",
    "kasa_hesabi",
    "ilk_cari",
    "ilk_urun",
    "muhasebe_baslatildi",
    "musavir_davet",
    "ilk_fatura",
]
PROFIL = {
    "unvan": "Kurulum Test AS",
    "vkn": "1234567890",
    "vergi_dairesi": "Kadikoy",
    "adres": "Cadde 1",
    "il": "Istanbul",
    "ilce": "Kadikoy",
}


def _h(t: dict) -> dict:
    return t["headers"]


def _durum(d: dict) -> dict[str, bool]:
    return {a["kod"]: a["tamam"] for a in d["adimlar"]}


async def test_yeni_firma_hepsi_eksik(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await client.get(KURULUM_URL, headers=_h(t))
    assert r.status_code == 200, r.text
    d = r.json()
    assert [a["kod"] for a in d["adimlar"]] == ADIM_KODLARI
    assert all(a["tamam"] is False for a in d["adimlar"])
    assert d["tamamlanan"] == 0
    assert d["toplam"] == len(ADIM_KODLARI)


async def test_adimlar_sirayla_tamamlanir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    h = _h(t)

    r = await client.put("/api/efatura/firma-profili", json=PROFIL, headers=h)
    assert r.status_code == 200, r.text
    d = (await client.get(KURULUM_URL, headers=h)).json()
    assert _durum(d)["firma_profili"] is True
    assert d["tamamlanan"] == 1

    r = await client.post("/api/kasa/hesaplar", json={"ad": "Ana Kasa", "tip": "kasa"}, headers=h)
    assert r.status_code == 201, r.text
    d = (await client.get(KURULUM_URL, headers=h)).json()
    assert _durum(d)["kasa_hesabi"] is True

    r = await client.post("/api/cari", json={"unvan": "Müşteri A", "tip": "musteri"}, headers=h)
    assert r.status_code == 201, r.text
    d = (await client.get(KURULUM_URL, headers=h)).json()
    assert _durum(d)["ilk_cari"] is True

    r = await client.post(
        "/api/stok",
        json={"kod": "K1", "ad": "Ürün", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "5", "satis_fiyati": "10"},
        headers=h,
    )
    assert r.status_code == 201, r.text
    d = (await client.get(KURULUM_URL, headers=h)).json()
    assert _durum(d)["ilk_urun"] is True

    r = await client.post("/api/muhasebe/baslat", headers=h)
    assert r.status_code == 200, r.text
    d = (await client.get(KURULUM_URL, headers=h)).json()
    assert _durum(d)["muhasebe_baslatildi"] is True

    r = await client.post("/api/musavir-davet", json={"email": f"m-{uuid.uuid4().hex[:8]}@example.com"}, headers=h)
    assert r.status_code == 201, r.text
    d = (await client.get(KURULUM_URL, headers=h)).json()
    assert _durum(d)["musavir_davet"] is True
    assert _durum(d)["ilk_fatura"] is False

    r = await client.post(
        "/api/fatura",
        json={"tip": "satis", "cari_id": (await client.get("/api/cari", headers=h)).json()[0]["id"],
              "satirlar": [{"miktar": "1", "birim_fiyat": "100", "kdv_orani": 20}]},
        headers=h,
    )
    assert r.status_code == 201, r.text
    fid = r.json()["id"]
    d = (await client.get(KURULUM_URL, headers=h)).json()
    assert _durum(d)["ilk_fatura"] is False

    r = await client.post(f"/api/fatura/{fid}/onayla", headers=h)
    assert r.status_code == 200, r.text
    d = (await client.get(KURULUM_URL, headers=h)).json()
    assert _durum(d)["ilk_fatura"] is True
    assert d["tamamlanan"] == d["toplam"] == len(ADIM_KODLARI)


async def test_kurulum_tenant_izole(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant()
    b = await make_tenant()
    r = await client.put("/api/efatura/firma-profili", json=PROFIL, headers=_h(a))
    assert r.status_code == 200, r.text
    await client.post("/api/kasa/hesaplar", json={"ad": "A Kasa", "tip": "kasa"}, headers=_h(a))
    d = (await client.get(KURULUM_URL, headers=_h(b))).json()
    assert d["tamamlanan"] == 0


async def test_kurulum_yetkisiz_401(client: AsyncClient) -> None:
    r = await client.get(KURULUM_URL)
    assert r.status_code in (401, 403)
