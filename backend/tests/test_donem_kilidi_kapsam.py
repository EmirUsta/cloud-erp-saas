from __future__ import annotations

import uuid

from httpx import AsyncClient, Response

KILIT = "2026-12-31"
GECMIS = "2026-03-10"
GECMIS_TS = "2026-03-10T10:00:00+03:00"
SONRA = "2026-10-05"


async def _baslat(client: AsyncClient, t: dict) -> None:
    r = await client.post("/api/muhasebe/baslat", headers=t["headers"])
    assert r.status_code in (200, 201), r.text


async def _kilitle(client: AsyncClient, t: dict, tarih: str = KILIT) -> None:
    r = await client.put("/api/muhasebe/kilit", json={"tarih": tarih}, headers=t["headers"])
    assert r.status_code == 200, r.text


def _kilitli(r: Response) -> None:
    assert r.status_code == 409, r.text
    assert "Dönem kilitli" in r.json()["detail"], r.text


async def _cari(client: AsyncClient, t: dict, tip: str = "musteri", unvan: str = "Acme") -> str:
    r = await client.post("/api/cari", json={"unvan": unvan, "vergi_no": None, "tip": tip}, headers=t["headers"])
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _urun(client: AsyncClient, t: dict, kod: str = "P1") -> str:
    r = await client.post(
        "/api/stok",
        json={
            "kod": kod,
            "ad": f"Ürün {kod}",
            "birim": "adet",
            "kdv_orani": 20,
            "alis_fiyati": "50",
            "satis_fiyati": "120",
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _stok_gir(client: AsyncClient, t: dict, urun_id: str, miktar: str = "50") -> None:
    r = await client.post(
        "/api/stok/duzeltme", json={"urun_id": urun_id, "miktar": miktar}, headers=t["headers"]
    )
    assert r.status_code == 201, r.text


async def _kasa(client: AsyncClient, t: dict, tip: str = "kasa", ad: str = "Ana Kasa") -> str:
    r = await client.post("/api/kasa/hesaplar", json={"ad": ad, "tip": tip}, headers=t["headers"])
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _fatura(
    client: AsyncClient, t: dict, cari_id: str, satirlar: list[dict], tip: str = "satis", tarih: str = GECMIS
) -> dict:
    r = await client.post(
        "/api/fatura",
        json={"tip": tip, "cari_id": cari_id, "tarih": tarih, "satirlar": satirlar},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _fatura_onayla(client: AsyncClient, t: dict, fatura_id: str) -> None:
    r = await client.post(f"/api/fatura/{fatura_id}/onayla", headers=t["headers"])
    assert r.status_code == 200, r.text


async def _fatura_durum(client: AsyncClient, t: dict, fatura_id: str) -> str:
    r = await client.get(f"/api/fatura/{fatura_id}", headers=t["headers"])
    assert r.status_code == 200, r.text
    return r.json()["durum"]


async def _irsaliye(client: AsyncClient, t: dict, cari_id: str, urun_id: str, tarih: str = GECMIS) -> dict:
    r = await client.post(
        "/api/irsaliye",
        json={
            "tip": "satis",
            "cari_id": cari_id,
            "tarih": tarih,
            "satirlar": [{"urun_id": urun_id, "miktar": "2", "birim": "adet", "birim_fiyat": "100"}],
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _irsaliye_islem(client: AsyncClient, t: dict, irsaliye_id: str, islem: str) -> Response:
    return await client.post(f"/api/irsaliye/{irsaliye_id}/{islem}", headers=t["headers"])


async def _perakende_kurulum(client: AsyncClient, t: dict) -> dict:
    h = t["headers"]
    urun = await _urun(client, t, "PER1")
    await _stok_gir(client, t, urun)
    depolar = (await client.get("/api/stok/depolar", headers=h)).json()
    depo_id = next(d["id"] for d in depolar if d["varsayilan"])
    await _kasa(client, t)
    return {"urun": urun, "depo": depo_id}


def _perakende_govde(k: dict, nakit: str = "120") -> dict:
    return {
        "istemci_id": str(uuid.uuid4()),
        "depo_id": k["depo"],
        "satirlar": [{"urun_id": k["urun"], "miktar": "1"}],
        "odeme": {"nakit": nakit, "kart": "0"},
    }


SATIR = {"miktar": "1", "birim_fiyat": "100", "kdv_orani": 20}
TEVKIFATLI_SATIR = {"miktar": "1", "birim_fiyat": "200", "kdv_orani": 20, "tevkifat_pay": 5, "tevkifat_payda": 10}
STOPAJLI_SATIR = {"miktar": "1", "birim_fiyat": "1000", "kdv_orani": 20, "stopaj_turu": "serbest_meslek"}


async def test_fatura_onayi_kilitli_donemde_409(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dk-fatura-onay")
    await _baslat(client, t)
    cari = await _cari(client, t)
    normal = await _fatura(client, t, cari, [SATIR])
    tevkifatli = await _fatura(client, t, cari, [TEVKIFATLI_SATIR])
    stopajli = await _fatura(client, t, cari, [STOPAJLI_SATIR], tip="alis")
    await _kilitle(client, t)
    for fatura in (normal, tevkifatli, stopajli):
        _kilitli(await client.post(f"/api/fatura/{fatura['id']}/onayla", headers=t["headers"]))
        assert await _fatura_durum(client, t, fatura["id"]) == "taslak"


async def test_fatura_iptali_kilitli_donemde_409(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dk-fatura-iptal")
    await _baslat(client, t)
    cari = await _cari(client, t)
    fatura = await _fatura(client, t, cari, [SATIR])
    await _fatura_onayla(client, t, fatura["id"])
    await _kilitle(client, t)
    r = await client.post(f"/api/fatura/{fatura['id']}/iptal", headers=t["headers"])
    assert r.status_code == 409, r.text
    assert r.json()["detail"] == "Dönem kilitli: bu faturanın dönemi kapatılmış. İptal için önce dönem kilidini açın."
    assert await _fatura_durum(client, t, fatura["id"]) == "onayli"


async def test_fatura_iptali_tevkifatli_kilitli_donemde_409(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dk-fatura-iptal-tev")
    cari = await _cari(client, t)
    fatura = await _fatura(client, t, cari, [TEVKIFATLI_SATIR])
    await _fatura_onayla(client, t, fatura["id"])
    await _kilitle(client, t)
    _kilitli(await client.post(f"/api/fatura/{fatura['id']}/iptal", headers=t["headers"]))
    assert await _fatura_durum(client, t, fatura["id"]) == "onayli"


async def test_kilit_sonrasi_tarih_fatura_onayi_serbest(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dk-fatura-serbest")
    await _baslat(client, t)
    cari = await _cari(client, t)
    await _kilitle(client, t, "2026-09-30")
    fatura = await _fatura(client, t, cari, [SATIR], tarih=SONRA)
    await _fatura_onayla(client, t, fatura["id"])
    assert await _fatura_durum(client, t, fatura["id"]) == "onayli"


async def test_irsaliye_onayi_kilitli_donemde_409(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dk-irs-onay")
    await _baslat(client, t)
    cari = await _cari(client, t)
    urun = await _urun(client, t, "IRS1")
    await _stok_gir(client, t, urun)
    irsaliye = await _irsaliye(client, t, cari, urun)
    await _kilitle(client, t)
    _kilitli(await _irsaliye_islem(client, t, irsaliye["id"], "onayla"))
    r = await client.get(f"/api/irsaliye/{irsaliye['id']}", headers=t["headers"])
    assert r.json()["durum"] == "taslak"


async def test_irsaliye_iptali_kilitli_donemde_409(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dk-irs-iptal")
    await _baslat(client, t)
    cari = await _cari(client, t)
    urun = await _urun(client, t, "IRS2")
    await _stok_gir(client, t, urun)
    irsaliye = await _irsaliye(client, t, cari, urun)
    r = await _irsaliye_islem(client, t, irsaliye["id"], "onayla")
    assert r.status_code == 200, r.text
    await _kilitle(client, t)
    _kilitli(await _irsaliye_islem(client, t, irsaliye["id"], "iptal"))
    r = await client.get(f"/api/irsaliye/{irsaliye['id']}", headers=t["headers"])
    assert r.json()["durum"] == "onayli"


async def test_irsaliye_taslak_iptali_kilitli_donemde_serbest(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dk-irs-taslak")
    cari = await _cari(client, t)
    urun = await _urun(client, t, "IRS3")
    irsaliye = await _irsaliye(client, t, cari, urun)
    await _kilitle(client, t)
    r = await _irsaliye_islem(client, t, irsaliye["id"], "iptal")
    assert r.status_code == 200, r.text


async def test_perakende_satis_kilitli_donemde_409(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dk-perakende-satis")
    await _baslat(client, t)
    k = await _perakende_kurulum(client, t)
    await _kilitle(client, t)
    r = await client.post("/api/perakende/fis", json=_perakende_govde(k), headers=t["headers"])
    _kilitli(r)


async def test_perakende_satis_kilitli_donemde_muhasebe_baslatilmadan_409(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dk-perakende-baslatilmamis")
    k = await _perakende_kurulum(client, t)
    await _kilitle(client, t)
    r = await client.post("/api/perakende/fis", json=_perakende_govde(k), headers=t["headers"])
    _kilitli(r)


async def test_perakende_iade_kilitli_donemde_409(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dk-perakende-iade")
    await _baslat(client, t)
    k = await _perakende_kurulum(client, t)
    r = await client.post("/api/perakende/fis", json=_perakende_govde(k), headers=t["headers"])
    assert r.status_code == 201, r.text
    fis_id = r.json()["id"]
    await _kilitle(client, t)
    _kilitli(await client.post(f"/api/perakende/fis/{fis_id}/iade", headers=t["headers"]))


async def test_kasa_tahsilat_ve_odeme_kilitli_donemde_409(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dk-kasa")
    await _baslat(client, t)
    cari = await _cari(client, t)
    kasa = await _kasa(client, t)
    await _kilitle(client, t)
    govde = {"hesap_id": kasa, "cari_id": cari, "tutar": "150.00", "tarih": GECMIS_TS}
    _kilitli(await client.post("/api/kasa/tahsilat", json=govde, headers=t["headers"]))
    _kilitli(await client.post("/api/kasa/odeme", json=govde, headers=t["headers"]))


async def test_kasa_hareketi_muhasebe_baslatilmadan_kilitli_donemde_409(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dk-kasa-baslatilmamis")
    cari = await _cari(client, t)
    kasa = await _kasa(client, t)
    await _kilitle(client, t)
    govde = {"hesap_id": kasa, "cari_id": cari, "tutar": "150.00", "tarih": GECMIS_TS}
    _kilitli(await client.post("/api/kasa/tahsilat", json=govde, headers=t["headers"]))


async def test_cek_islemleri_kilitli_donemde_409(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dk-cek")
    cari = await _cari(client, t)
    kasa = await _kasa(client, t)
    alinanlar = []
    for no in ("A1", "A2", "A3", "A4"):
        r = await client.post(
            "/api/cek",
            json={"tur": "alinan_cek", "no": no, "banka_adi": "Akbank", "vade": "2030-12-31", "tutar": "1000", "cari_id": cari},
            headers=t["headers"],
        )
        assert r.status_code == 201, r.text
        alinanlar.append(r.json()["id"])
    r = await client.post(
        "/api/cek",
        json={"tur": "verilen_cek", "no": "V1", "banka_adi": "Akbank", "vade": "2030-12-31", "tutar": "1000", "cari_id": cari},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    verilen = r.json()["id"]

    await _kilitle(client, t)
    h = t["headers"]
    _kilitli(
        await client.post(
            "/api/cek",
            json={"tur": "alinan_cek", "no": "YENI", "banka_adi": "Akbank", "vade": "2030-12-31", "tutar": "1000", "cari_id": cari},
            headers=h,
        )
    )
    _kilitli(await client.post(f"/api/cek/{alinanlar[0]}/tahsil", json={"hesap_id": kasa}, headers=h))
    _kilitli(await client.post(f"/api/cek/{alinanlar[1]}/ciro", json={"cari_id": cari}, headers=h))
    _kilitli(await client.post(f"/api/cek/{alinanlar[2]}/karsiliksiz", json={}, headers=h))
    _kilitli(await client.post(f"/api/cek/{verilen}/ode", json={"hesap_id": kasa}, headers=h))
    _kilitli(await client.post(f"/api/cek/{alinanlar[3]}/iptal", json={}, headers=h))
