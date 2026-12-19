from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

import pytest
from httpx import AsyncClient

from app.modules.doviz.tcmb import TcmbClient
from tests.test_doviz import FakeTcmb

TARIH = "2026-10-08"
USD_ALIS_TCMB = Decimal("49.1267")


@pytest.fixture
def tcmb(monkeypatch: pytest.MonkeyPatch) -> FakeTcmb:
    fake = FakeTcmb(yayinli={date(2026, 10, 8)})
    monkeypatch.setattr(TcmbClient, "from_settings", classmethod(lambda cls: fake.client()))
    return fake


def _d(value: object) -> Decimal:
    return Decimal(str(value))


def _tl(valor: Decimal) -> Decimal:
    return valor.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


async def _cari(client: AsyncClient, t: dict, unvan: str = "Acme") -> str:
    r = await client.post(
        "/api/cari", json={"unvan": unvan, "vergi_no": None, "tip": "musteri"}, headers=t["headers"]
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _hesap(client: AsyncClient, t: dict, ad: str, pb: str | None = None) -> dict:
    body: dict = {"ad": ad, "tip": "banka"}
    if pb is not None:
        body["para_birimi"] = pb
    r = await client.post("/api/kasa/hesaplar", json=body, headers=t["headers"])
    assert r.status_code == 201, r.text
    return r.json()


async def _usd_fatura_onayla(client: AsyncClient, t: dict, cari: str, kur: str) -> dict:
    r = await client.post(
        "/api/fatura",
        json={
            "tip": "satis",
            "cari_id": cari,
            "satirlar": [{"miktar": "2", "birim_fiyat": "100", "kdv_orani": 20}],
            "para_birimi": "USD",
            "kur": kur,
            "tarih": TARIH,
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    onay = await client.post(f"/api/fatura/{r.json()['id']}/onayla", headers=t["headers"])
    assert onay.status_code == 200, onay.text
    return onay.json()


async def _doviz_bakiye(client: AsyncClient, t: dict, cari: str, tarih: str = TARIH) -> dict:
    r = await client.get(f"/api/cari/{cari}/doviz-bakiye", params={"tarih": tarih}, headers=t["headers"])
    assert r.status_code == 200, r.text
    return r.json()


async def _firma_kuru(client: AsyncClient, t: dict, pb: str, kur: str, tarih: str = TARIH) -> None:
    r = await client.post(
        "/api/doviz/firma-kurlari",
        json={"tarih": tarih, "para_birimi": pb, "kur": kur},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text


async def test_usd_fatura_kismi_tahsilat_ve_degerleme(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dvz")
    cari = await _cari(client, t)
    usd = await _hesap(client, t, "USD Banka", "usd")
    assert usd["para_birimi"] == "USD"

    fatura = await _usd_fatura_onayla(client, t, cari, "50")
    assert Decimal(fatura["genel_toplam"]) == Decimal("240")
    assert Decimal(fatura["genel_toplam_tl"]) == Decimal("12000")

    hareketler = (await client.get("/api/cari-hareket", params={"cari_id": cari}, headers=t["headers"])).json()
    assert len(hareketler) == 1
    h = hareketler[0]
    assert (h["para_birimi"], _d(h["doviz_tutar"]), _d(h["kur"]), _d(h["tutar"])) == (
        "USD",
        Decimal("240"),
        Decimal("50"),
        Decimal("12000"),
    )

    tahsilat = await client.post(
        "/api/kasa/tahsilat",
        json={"hesap_id": usd["id"], "cari_id": cari, "tutar": "100", "kur": "48"},
        headers=t["headers"],
    )
    assert tahsilat.status_code == 201, tahsilat.text
    assert _d(tahsilat.json()["tutar_tl"]) == Decimal("4800.00")
    assert _d(tahsilat.json()["kur"]) == Decimal("48")

    bakiye = await client.get(f"/api/cari-hareket/bakiye/{cari}", headers=t["headers"])
    assert _d(bakiye.json()["bakiye"]) == Decimal("7200")

    await _firma_kuru(client, t, "USD", "52")
    db = await _doviz_bakiye(client, t, cari)
    assert _d(db["tl_bakiye"]) == Decimal("7200")
    assert db["eksik_kurlar"] == []
    assert len(db["bakiyeler"]) == 1
    usd_satir = db["bakiyeler"][0]
    assert usd_satir["para_birimi"] == "USD"
    assert _d(usd_satir["doviz_bakiye"]) == Decimal("140")
    assert _d(usd_satir["kayitli_tl"]) == Decimal("7200")
    assert _d(usd_satir["kur"]) == Decimal("52")
    assert _d(usd_satir["guncel_tl"]) == Decimal("7280")
    assert _d(usd_satir["kur_farki"]) == Decimal("80")
    assert _d(db["toplam_kur_farki"]) == Decimal("80")


async def test_try_tahsilat_ayri_doviz_kovasinda(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dvz")
    cari = await _cari(client, t)
    usd = await _hesap(client, t, "USD Banka", "USD")
    tl = await _hesap(client, t, "Ana Kasa", "TRY")
    await _usd_fatura_onayla(client, t, cari, "50")
    await client.post(
        "/api/kasa/tahsilat",
        json={"hesap_id": usd["id"], "cari_id": cari, "tutar": "100", "kur": "48"},
        headers=t["headers"],
    )
    tl_tahsilat = await client.post(
        "/api/kasa/tahsilat",
        json={"hesap_id": tl["id"], "cari_id": cari, "tutar": "500"},
        headers=t["headers"],
    )
    assert tl_tahsilat.status_code == 201, tl_tahsilat.text
    assert _d(tl_tahsilat.json()["kur"]) == Decimal("1")

    await _firma_kuru(client, t, "USD", "52")
    db = await _doviz_bakiye(client, t, cari)
    assert _d(db["tl_bakiye"]) == Decimal("6700")
    por = {s["para_birimi"]: s for s in db["bakiyeler"]}
    assert _d(por["USD"]["doviz_bakiye"]) == Decimal("140")
    assert _d(por["TRY"]["doviz_bakiye"]) == Decimal("-500")
    assert _d(por["TRY"]["kur_farki"]) == Decimal("0")
    assert _d(db["toplam_kur_farki"]) == Decimal("80")


async def test_try_hesapta_kur_ve_tcmb_varsayilan_kur(client: AsyncClient, make_tenant, tcmb: FakeTcmb) -> None:
    t = await make_tenant("dvz")
    cari = await _cari(client, t)
    tl = await _hesap(client, t, "Ana Kasa", "TRY")
    usd = await _hesap(client, t, "USD Kasa", "USD")
    await _usd_fatura_onayla(client, t, cari, "50")

    reddedildi = await client.post(
        "/api/kasa/odeme",
        json={"hesap_id": tl["id"], "cari_id": cari, "tutar": "10", "kur": "2"},
        headers=t["headers"],
    )
    assert reddedildi.status_code == 422, reddedildi.text

    odeme = await client.post(
        "/api/kasa/odeme",
        json={"hesap_id": usd["id"], "cari_id": cari, "tutar": "10", "tarih": f"{TARIH}T10:00:00+03:00"},
        headers=t["headers"],
    )
    assert odeme.status_code == 201, odeme.text
    assert _d(odeme.json()["kur"]) == USD_ALIS_TCMB
    assert _d(odeme.json()["tutar_tl"]) == _tl(Decimal("10") * USD_ALIS_TCMB)


async def test_hareketli_hesabin_para_birimi_degismez(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dvz")
    cari = await _cari(client, t)
    hesap = await _hesap(client, t, "Kasa", "TRY")
    r = await client.post(
        "/api/kasa/tahsilat", json={"hesap_id": hesap["id"], "cari_id": cari, "tutar": "50"}, headers=t["headers"]
    )
    assert r.status_code == 201, r.text
    r = await client.patch(
        f"/api/kasa/hesaplar/{hesap['id']}", json={"para_birimi": "EUR"}, headers=t["headers"]
    )
    assert r.status_code == 409, r.text


async def test_ekstre_doviz_kolonlari_ve_rls(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("dvz")
    b = await make_tenant("dvz")
    cari = await _cari(client, a)
    usd = await _hesap(client, a, "USD Banka", "USD")
    await _usd_fatura_onayla(client, a, cari, "50")
    await client.post(
        "/api/kasa/tahsilat",
        json={"hesap_id": usd["id"], "cari_id": cari, "tutar": "100", "kur": "48"},
        headers=a["headers"],
    )

    ekstre = await client.get(f"/api/rapor/cari-ekstre/{cari}", headers=a["headers"])
    assert ekstre.status_code == 200, ekstre.text
    body = ekstre.json()
    assert body["doviz_kolonlari"] is True
    fatura_satiri, tahsilat_satiri = body["satirlar"]
    assert fatura_satiri["para_birimi"] == "USD"
    assert _d(fatura_satiri["doviz_borc"]) == Decimal("240") and _d(fatura_satiri["doviz_alacak"]) == 0
    assert _d(tahsilat_satiri["doviz_alacak"]) == Decimal("100")
    assert _d(tahsilat_satiri["kur"]) == Decimal("48")
    assert _d(body["kapanis_bakiyesi"]) == Decimal("7200")

    xlsx = await client.get(f"/api/rapor/cari-ekstre/{cari}", params={"format": "xlsx"}, headers=a["headers"])
    assert xlsx.status_code == 200 and xlsx.headers["content-type"].startswith("application/vnd.openxml")
    pdf = await client.get(f"/api/rapor/cari-ekstre/{cari}", params={"format": "pdf"}, headers=a["headers"])
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"

    assert (await client.get(f"/api/cari/{cari}/doviz-bakiye", headers=b["headers"])).status_code == 404
    assert (await client.get("/api/cari-hareket", params={"cari_id": cari}, headers=b["headers"])).json() == []
    assert (await client.get(f"/api/kasa/hesaplar/{usd['id']}", headers=b["headers"])).status_code == 404
    assert (await client.get(f"/api/rapor/cari-ekstre/{cari}", headers=b["headers"])).status_code == 404
