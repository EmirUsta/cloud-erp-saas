from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from httpx import AsyncClient

from app.modules.doviz.tcmb import TcmbClient
from app.modules.muhasebe.kur_farki import _avg_kur, _fis_kalemleri, _tl
from tests.test_doviz import FakeTcmb

DEGERLEME_1 = "2026-12-31"
DEGERLEME_2 = "2027-01-31"
ARALIK_BAS = "2000-01-01"
ARALIK_BIT = "2030-12-31"


@pytest.fixture
def tcmb_yok(monkeypatch: pytest.MonkeyPatch) -> FakeTcmb:
    fake = FakeTcmb()
    monkeypatch.setattr(TcmbClient, "from_settings", classmethod(lambda cls: fake.client()))
    return fake


def _d(value: object) -> Decimal:
    return Decimal(str(value))


async def _kur_kurulum(client: AsyncClient, make_tenant, prefix: str = "kf") -> dict:
    t = await make_tenant(prefix)
    r = await client.post("/api/muhasebe/baslat", headers=t["headers"])
    assert r.status_code == 200, r.text
    return t


async def _cari(client: AsyncClient, t: dict, tip: str = "musteri") -> str:
    r = await client.post(
        "/api/cari", json={"unvan": f"Cari {tip}", "vergi_no": None, "tip": tip}, headers=t["headers"]
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _firma_kuru(client: AsyncClient, t: dict, tarih: str, kur: str, pb: str = "USD") -> None:
    r = await client.post(
        "/api/doviz/firma-kurlari",
        json={"tarih": tarih, "para_birimi": pb, "kur": kur},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text


async def _usd_fatura(client: AsyncClient, t: dict, cari: str, tip: str, kur: str, miktar: str = "1") -> None:
    r = await client.post(
        "/api/fatura",
        json={
            "tip": tip,
            "cari_id": cari,
            "satirlar": [{"miktar": miktar, "birim_fiyat": "100", "kdv_orani": 0}],
            "para_birimi": "USD",
            "kur": kur,
            "tarih": "2026-10-08",
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    onay = await client.post(f"/api/fatura/{r.json()['id']}/onayla", headers=t["headers"])
    assert onay.status_code == 200, onay.text


async def _usd_tahsilat(client: AsyncClient, t: dict, cari: str, tutar: str, kur: str) -> None:
    hesap = await client.post(
        "/api/kasa/hesaplar", json={"ad": "USD Banka", "tip": "banka", "para_birimi": "USD"}, headers=t["headers"]
    )
    assert hesap.status_code == 201, hesap.text
    r = await client.post(
        "/api/kasa/tahsilat",
        json={"hesap_id": hesap.json()["id"], "cari_id": cari, "tutar": tutar, "kur": kur},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text


async def _fisler(client: AsyncClient, t: dict) -> list[dict]:
    r = await client.get("/api/muhasebe/fisler", params={"limit": 500}, headers=t["headers"])
    assert r.status_code == 200, r.text
    return r.json()


def _net(fisler: list[dict], kod: str) -> Decimal:
    toplam = Decimal("0")
    for fis in fisler:
        for k in fis["kalemler"]:
            if k["hesap_kod"] == kod:
                toplam += _d(k["borc"]) - _d(k["alacak"])
    return toplam


def _kalem(fis: dict, kod: str) -> tuple[Decimal, Decimal]:
    for k in fis["kalemler"]:
        if k["hesap_kod"] == kod:
            return _d(k["borc"]), _d(k["alacak"])
    raise AssertionError(f"{kod} kalemi yok")


async def _degerleme(client: AsyncClient, t: dict, tarih: str) -> dict:
    r = await client.post("/api/muhasebe/kur-farki/degerleme", json={"tarih": tarih}, headers=t["headers"])
    assert r.status_code == 201, r.text
    return r.json()


async def _gerceklesen(client: AsyncClient, t: dict) -> dict:
    r = await client.get(
        "/api/muhasebe/kur-farki/gerceklesen",
        params={"baslangic": ARALIK_BAS, "bitis": ARALIK_BIT},
        headers=t["headers"],
    )
    assert r.status_code == 200, r.text
    return r.json()


def test_avg_kur_ve_tl_yuvarlama() -> None:
    assert _avg_kur(Decimal("100"), Decimal("3")) == Decimal("33.333333")
    assert _tl(Decimal("0.125")) == Decimal("0.13")
    assert _tl(Decimal("-0.125")) == Decimal("-0.13")


def test_fis_kalemleri_denge_ve_taraf() -> None:
    kalemler = _fis_kalemleri([("120", Decimal("200")), ("120", Decimal("-100")), ("320", Decimal("-50"))])
    borc = sum(_d(k["borc"]) for k in kalemler)
    alacak = sum(_d(k["alacak"]) for k in kalemler)
    assert borc == alacak == Decimal("350")
    by = {(k["hesap_kod"], k["borc"] > 0): k for k in kalemler}
    assert by[("120", True)]["borc"] == Decimal("200")
    assert by[("656", True)]["borc"] == Decimal("150")
    assert by[("646", False)]["alacak"] == Decimal("200")
    assert by[("320", False)]["alacak"] == Decimal("50")


async def test_usd_alacak_artis_ve_azalis_fisleri(client: AsyncClient, make_tenant, tcmb_yok: FakeTcmb) -> None:
    t = await _kur_kurulum(client, make_tenant)
    cari = await _cari(client, t)
    await _usd_fatura(client, t, cari, "satis", "30")
    await _firma_kuru(client, t, DEGERLEME_1, "32")

    onizle = await client.get(
        "/api/muhasebe/kur-farki/degerleme", params={"tarih": DEGERLEME_1}, headers=t["headers"]
    )
    assert onizle.status_code == 200, onizle.text
    assert onizle.json()["fis"] is None
    assert _d(onizle.json()["toplam_fark"]) == Decimal("200")
    assert all(f["kaynak_tip"] != "kur_farki" for f in await _fisler(client, t))

    artis = await _degerleme(client, t, DEGERLEME_1)
    assert _d(artis["toplam_fark"]) == Decimal("200")
    assert artis["satirlar"][0]["hesap_kodu"] == "120"
    fis = artis["fis"]
    assert fis["kaynak_tip"] == "kur_farki"
    assert _kalem(fis, "120") == (Decimal("200"), Decimal("0"))
    assert _kalem(fis, "646") == (Decimal("0"), Decimal("200"))
    assert _net(await _fisler(client, t), "120") == Decimal("3200")

    await _firma_kuru(client, t, DEGERLEME_2, "31")
    azalis = await _degerleme(client, t, DEGERLEME_2)
    assert _d(azalis["toplam_fark"]) == Decimal("-100")
    fis2 = azalis["fis"]
    assert _kalem(fis2, "656") == (Decimal("100"), Decimal("0"))
    assert _kalem(fis2, "120") == (Decimal("0"), Decimal("100"))
    assert _net(await _fisler(client, t), "120") == Decimal("3100")

    tekrar = await client.post(
        "/api/muhasebe/kur-farki/degerleme", json={"tarih": DEGERLEME_2}, headers=t["headers"]
    )
    assert tekrar.status_code == 409, tekrar.text
    geriye = await client.post(
        "/api/muhasebe/kur-farki/degerleme", json={"tarih": "2026-12-15"}, headers=t["headers"]
    )
    assert geriye.status_code == 409, geriye.text
    onizle_yapildi = await client.get(
        "/api/muhasebe/kur-farki/degerleme", params={"tarih": DEGERLEME_2}, headers=t["headers"]
    )
    assert onizle_yapildi.status_code == 409, onizle_yapildi.text


async def test_tedarikci_borc_tarafi(client: AsyncClient, make_tenant, tcmb_yok: FakeTcmb) -> None:
    t = await _kur_kurulum(client, make_tenant, "kf-borc")
    cari = await _cari(client, t, "tedarikci")
    await _usd_fatura(client, t, cari, "alis", "30", miktar="0.5")
    await _firma_kuru(client, t, DEGERLEME_1, "32")

    sonuc = await _degerleme(client, t, DEGERLEME_1)
    assert sonuc["satirlar"][0]["hesap_kodu"] == "320"
    assert _d(sonuc["toplam_fark"]) == Decimal("-100")
    assert _kalem(sonuc["fis"], "656") == (Decimal("100"), Decimal("0"))
    assert _kalem(sonuc["fis"], "320") == (Decimal("0"), Decimal("100"))
    assert _net(await _fisler(client, t), "320") == Decimal("-1600")


async def test_gerceklesen_kur_farki_kesimi_ve_rapor(
    client: AsyncClient, make_tenant, tcmb_yok: FakeTcmb
) -> None:
    t = await _kur_kurulum(client, make_tenant, "kf-ger")
    cari = await _cari(client, t)
    await _usd_fatura(client, t, cari, "satis", "30")
    await _usd_tahsilat(client, t, cari, "100", "32")

    rapor = await _gerceklesen(client, t)
    assert len(rapor["satirlar"]) == 1
    satir = rapor["satirlar"][0]
    assert _d(satir["kapanan_doviz"]) == Decimal("100")
    assert _d(satir["fatura_tl"]) == Decimal("3000")
    assert _d(satir["tahsilat_tl"]) == Decimal("3200")
    assert _d(satir["fark"]) == Decimal("200")
    assert rapor["notlar"]

    onizle = await client.get(
        "/api/muhasebe/kur-farki/gerceklesen/kesim", params={"bitis": DEGERLEME_1}, headers=t["headers"]
    )
    assert onizle.status_code == 200, onizle.text
    assert _d(onizle.json()["satirlar"][0]["tutar"]) == Decimal("200")

    kesim = await client.post(
        "/api/muhasebe/kur-farki/gerceklesen/kesim", json={"bitis": DEGERLEME_1}, headers=t["headers"]
    )
    assert kesim.status_code == 201, kesim.text
    fis = kesim.json()["fis"]
    assert fis["kaynak_tip"] == "kur_farki"
    assert _kalem(fis, "120") == (Decimal("200"), Decimal("0"))
    assert _kalem(fis, "646") == (Decimal("0"), Decimal("200"))
    assert _net(await _fisler(client, t), "120") == Decimal("0")

    tekrar = await client.post(
        "/api/muhasebe/kur-farki/gerceklesen/kesim", json={"bitis": DEGERLEME_1}, headers=t["headers"]
    )
    assert tekrar.status_code == 409, tekrar.text
    geriye = await client.post(
        "/api/muhasebe/kur-farki/gerceklesen/kesim", json={"bitis": "2026-12-01"}, headers=t["headers"]
    )
    assert geriye.status_code == 409, geriye.text

    sonra = await _gerceklesen(client, t)
    assert sonra["satirlar"] and all(_d(s["fark"]) == Decimal("200") for s in sonra["satirlar"])


async def test_kismi_tahsilat_ve_degerleme_birlikte_dengeli(
    client: AsyncClient, make_tenant, tcmb_yok: FakeTcmb
) -> None:
    t = await _kur_kurulum(client, make_tenant, "kf-kismi")
    cari = await _cari(client, t)
    await _usd_fatura(client, t, cari, "satis", "30", miktar="1")
    await _usd_tahsilat(client, t, cari, "50", "32")
    await _firma_kuru(client, t, DEGERLEME_1, "33")

    degerleme = await _degerleme(client, t, DEGERLEME_1)
    assert _d(degerleme["toplam_fark"]) == Decimal("150")

    kesim = await client.post(
        "/api/muhasebe/kur-farki/gerceklesen/kesim", json={"bitis": DEGERLEME_1}, headers=t["headers"]
    )
    assert kesim.status_code == 201, kesim.text
    assert _d(kesim.json()["satirlar"][0]["tutar"]) == Decimal("100")
    assert _net(await _fisler(client, t), "120") == Decimal("1650")


async def test_donem_kilidi_fis_ve_satir_yazmaz(client: AsyncClient, make_tenant, tcmb_yok: FakeTcmb) -> None:
    t = await _kur_kurulum(client, make_tenant, "kf-kilit")
    cari = await _cari(client, t)
    await _usd_fatura(client, t, cari, "satis", "30")
    await _usd_tahsilat(client, t, cari, "40", "32")
    await _firma_kuru(client, t, DEGERLEME_1, "33")
    kilit = await client.put("/api/muhasebe/kilit", json={"tarih": DEGERLEME_1}, headers=t["headers"])
    assert kilit.status_code == 200, kilit.text

    degerleme = await client.post(
        "/api/muhasebe/kur-farki/degerleme", json={"tarih": DEGERLEME_1}, headers=t["headers"]
    )
    assert degerleme.status_code == 409, degerleme.text
    kesim = await client.post(
        "/api/muhasebe/kur-farki/gerceklesen/kesim", json={"bitis": DEGERLEME_1}, headers=t["headers"]
    )
    assert kesim.status_code == 409, kesim.text

    onizle = await client.get(
        "/api/muhasebe/kur-farki/degerleme", params={"tarih": DEGERLEME_1}, headers=t["headers"]
    )
    assert onizle.status_code == 200, onizle.text
    assert onizle.json()["satirlar"]


async def test_kur_yoksa_degerleme_reddedilir(client: AsyncClient, make_tenant, tcmb_yok: FakeTcmb) -> None:
    t = await _kur_kurulum(client, make_tenant, "kf-kur")
    cari = await _cari(client, t)
    await _usd_fatura(client, t, cari, "satis", "30")

    onizle = await client.get(
        "/api/muhasebe/kur-farki/degerleme", params={"tarih": DEGERLEME_1}, headers=t["headers"]
    )
    assert onizle.status_code == 200, onizle.text
    assert onizle.json()["eksik_kurlar"] == ["USD"]
    assert onizle.json()["satirlar"] == []

    r = await client.post("/api/muhasebe/kur-farki/degerleme", json={"tarih": DEGERLEME_1}, headers=t["headers"])
    assert r.status_code == 422, r.text
    assert [f for f in await _fisler(client, t) if f["kaynak_tip"] == "kur_farki"] == []


async def test_kur_farki_tenant_izolasyonu(client: AsyncClient, make_tenant, tcmb_yok: FakeTcmb) -> None:
    a = await _kur_kurulum(client, make_tenant, "kf-a")
    b = await _kur_kurulum(client, make_tenant, "kf-b")
    cari = await _cari(client, a)
    await _usd_fatura(client, a, cari, "satis", "30")
    await _usd_tahsilat(client, a, cari, "40", "32")
    await _firma_kuru(client, a, DEGERLEME_1, "33")
    assert (await _degerleme(client, a, DEGERLEME_1))["fis"] is not None

    rapor_b = await _gerceklesen(client, b)
    assert rapor_b["satirlar"] == []
    onizle_b = await client.get(
        "/api/muhasebe/kur-farki/degerleme", params={"tarih": DEGERLEME_1}, headers=b["headers"]
    )
    assert onizle_b.status_code == 200, onizle_b.text
    assert onizle_b.json()["satirlar"] == []
    assert await _fisler(client, b) == []
    kesim_b = await client.post(
        "/api/muhasebe/kur-farki/gerceklesen/kesim", json={"bitis": DEGERLEME_2}, headers=b["headers"]
    )
    assert kesim_b.status_code == 201, kesim_b.text
    assert kesim_b.json()["satirlar"] == [] and kesim_b.json()["fis"] is None
