from __future__ import annotations

from decimal import Decimal

from httpx import AsyncClient


async def _cari(client: AsyncClient, t: dict) -> str:
    r = await client.post(
        "/api/cari", json={"unvan": "Acme", "vergi_no": None, "tip": "musteri"}, headers=t["headers"]
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _urun(client: AsyncClient, t: dict, ad: str, kdv_orani: int, kod: str) -> str:
    r = await client.post(
        "/api/stok",
        json={
            "kod": kod,
            "ad": ad,
            "birim": "adet",
            "kdv_orani": kdv_orani,
            "alis_fiyati": "5",
            "satis_fiyati": "10",
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _fatura_ham(client: AsyncClient, t: dict, cari_id: str, satirlar: list[dict]):
    return await client.post(
        "/api/fatura",
        json={"tip": "satis", "cari_id": cari_id, "satirlar": satirlar},
        headers=t["headers"],
    )


async def test_aciklamasiz_urunlu_satir_urun_adini_alir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    urun = await _urun(client, t, "Termos Şişe", 20, "TRM1")
    r = await _fatura_ham(
        client,
        t,
        cari,
        [
            {"urun_id": urun, "miktar": "2", "birim_fiyat": "100", "kdv_orani": 20},
            {"urun_id": urun, "miktar": "1", "birim_fiyat": "50", "kdv_orani": 20, "aciklama": "Özel not"},
        ],
    )
    assert r.status_code == 201, r.text
    satirlar = r.json()["satirlar"]
    assert satirlar[0]["aciklama"] == "Termos Şişe"
    assert satirlar[1]["aciklama"] == "Özel not"


async def test_aciklamasiz_urunsuz_satir_aciklama_bos_kalir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    r = await _fatura_ham(
        client,
        t,
        cari,
        [{"miktar": "1", "birim_fiyat": "100", "kdv_orani": 20}],
    )
    assert r.status_code == 201, r.text
    assert r.json()["satirlar"][0]["aciklama"] is None


async def test_kdvsiz_urunlu_satir_urun_kdvsini_kullanir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    urun = await _urun(client, t, "Gıda", 10, "GIDA1")
    r = await _fatura_ham(
        client,
        t,
        cari,
        [{"urun_id": urun, "miktar": "3", "birim_fiyat": "100"}],
    )
    assert r.status_code == 201, r.text
    satir = r.json()["satirlar"][0]
    assert satir["kdv_orani"] == 10
    assert Decimal(satir["kdv_tutar"]) == Decimal("30")


async def test_acik_kdv_urun_kdvsinin_ustune_gecer(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    urun = await _urun(client, t, "Kitap", 1, "KTP1")
    r = await _fatura_ham(
        client,
        t,
        cari,
        [{"urun_id": urun, "miktar": "1", "birim_fiyat": "100", "kdv_orani": 20}],
    )
    assert r.status_code == 201, r.text
    assert r.json()["satirlar"][0]["kdv_orani"] == 20


async def test_urunsuz_kdvsiz_satir_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    r = await _fatura_ham(client, t, cari, [{"miktar": "1", "birim_fiyat": "100"}])
    assert r.status_code == 422, r.text


async def test_istisna_kodu_kdvsiz_urunde_yuksek_kdvli_urunle_reddedilir(
    client: AsyncClient, make_tenant
) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    urun = await _urun(client, t, "Hizmet", 20, "HZM1")
    r = await _fatura_ham(
        client,
        t,
        cari,
        [{"urun_id": urun, "miktar": "1", "birim_fiyat": "100", "istisna_kodu": "301"}],
    )
    assert r.status_code == 422, r.text
