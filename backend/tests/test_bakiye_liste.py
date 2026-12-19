from __future__ import annotations

import uuid
from decimal import Decimal

from httpx import AsyncClient

from app.modules.cari_hareket.models import CariHareket
from app.modules.rapor.service import _ekstre_aciklama


async def _cari(client: AsyncClient, t: dict, unvan: str, vergi_no: str | None = None) -> str:
    r = await client.post(
        "/api/cari",
        json={"unvan": unvan, "vergi_no": vergi_no, "tip": "musteri"},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _hesap(client: AsyncClient, t: dict, ad: str = "Ana Kasa") -> str:
    r = await client.post("/api/kasa/hesaplar", json={"ad": ad, "tip": "kasa"}, headers=t["headers"])
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _islem(client: AsyncClient, t: dict, yol: str, hesap: str, cari: str, tutar: str, **extra) -> dict:
    r = await client.post(
        f"/api/kasa/{yol}",
        json={"hesap_id": hesap, "cari_id": cari, "tutar": tutar, **extra},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()


async def test_cari_listesi_bakiye_ve_q_araması(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    hesap = await _hesap(client, t)
    alacakli = await _cari(client, t, "Acme Ticaret", vergi_no="1234567890")
    karisik = await _cari(client, t, "Beta Ltd")
    bos = await _cari(client, t, "Gamma Yapı")

    await _islem(client, t, "tahsilat", hesap, alacakli, "100")
    await _islem(client, t, "tahsilat", hesap, karisik, "300")
    await _islem(client, t, "odeme", hesap, karisik, "40")

    r = await client.get("/api/cari", headers=t["headers"])
    assert r.status_code == 200, r.text
    bakiyeler = {x["id"]: x["bakiye"] for x in r.json()}
    assert all(isinstance(v, str) for v in bakiyeler.values())
    assert Decimal(bakiyeler[alacakli]) == Decimal("-100")
    assert Decimal(bakiyeler[karisik]) == Decimal("-260")
    assert Decimal(bakiyeler[bos]) == Decimal("0")

    r = await client.get("/api/cari", params={"q": "acme"}, headers=t["headers"])
    assert [x["id"] for x in r.json()] == [alacakli]
    assert Decimal(r.json()[0]["bakiye"]) == Decimal("-100")

    r = await client.get("/api/cari", params={"q": "123456"}, headers=t["headers"])
    assert [x["id"] for x in r.json()] == [alacakli]

    r = await client.get("/api/cari", params={"q": "%"}, headers=t["headers"])
    assert r.json() == []

    r = await client.get("/api/cari", params={"q": "yok-boyle-bir-unvan"}, headers=t["headers"])
    assert r.json() == []

    r = await client.get("/api/cari", params={"limit": 2, "offset": 0}, headers=t["headers"])
    assert len(r.json()) == 2


async def test_kasa_hesap_listesi_bakiye(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    dolu = await _hesap(client, t, "Dolu Kasa")
    bos = await _hesap(client, t, "Boş Kasa")
    cari = await _cari(client, t, "Acme")
    await _islem(client, t, "tahsilat", dolu, cari, "150.25")
    await _islem(client, t, "odeme", dolu, cari, "50.25")

    r = await client.get("/api/kasa/hesaplar", headers=t["headers"])
    assert r.status_code == 200, r.text
    bakiyeler = {x["id"]: x["bakiye"] for x in r.json()}
    assert isinstance(bakiyeler[dolu], str)
    assert Decimal(bakiyeler[dolu]) == Decimal("100")
    assert Decimal(bakiyeler[bos]) == Decimal("0")


async def test_tahsilat_ve_odeme_aciklamasiz_metin(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    hesap = await _hesap(client, t, "Ana Kasa")
    cari = await _cari(client, t, "Acme")

    tahsilat = await _islem(client, t, "tahsilat", hesap, cari, "100")
    odeme = await _islem(client, t, "odeme", hesap, cari, "20", aciklama="   ")
    assert tahsilat["aciklama"] == "Tahsilat – Ana Kasa"
    assert odeme["aciklama"] == "Ödeme – Ana Kasa"

    cari_hareketler = await client.get("/api/cari-hareket", params={"cari_id": cari}, headers=t["headers"])
    assert sorted(x["aciklama"] for x in cari_hareketler.json()) == sorted(["Ödeme – Ana Kasa", "Tahsilat – Ana Kasa"])

    elle = await _islem(client, t, "tahsilat", hesap, cari, "5", aciklama="Elden teslim")
    assert elle["aciklama"] == "Elden teslim"


def test_ekstre_aciklama_aciklamasiz_hareket() -> None:
    fatura_id = uuid.uuid4()
    nolar = {fatura_id: "FTR2026000001"}

    def hareket(tip: str, kaynak_tip: str | None, aciklama: str | None = None, kaynak_id: uuid.UUID | None = None):
        return CariHareket(tip=tip, kaynak_tip=kaynak_tip, aciklama=aciklama, kaynak_id=kaynak_id)

    assert _ekstre_aciklama(hareket("alacak", "tahsilat"), nolar) == "Tahsilat"
    assert _ekstre_aciklama(hareket("borc", "odeme"), nolar) == "Ödeme"
    assert _ekstre_aciklama(hareket("borc", "fatura", kaynak_id=fatura_id), nolar) == "Fatura FTR2026000001"
    assert _ekstre_aciklama(hareket("alacak", "fatura_iptal", kaynak_id=fatura_id), nolar) == "Fatura iptali FTR2026000001"
    assert _ekstre_aciklama(hareket("borc", "fatura", kaynak_id=uuid.uuid4()), nolar) == "Fatura"
    assert _ekstre_aciklama(hareket("borc", None), nolar) == "Borç"
    assert _ekstre_aciklama(hareket("alacak", "tahsilat", aciklama="Notlu"), nolar) == "Notlu"
