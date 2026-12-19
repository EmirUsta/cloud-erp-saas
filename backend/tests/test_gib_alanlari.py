from __future__ import annotations

from datetime import date, time
from decimal import Decimal as D

import pytest
from httpx import AsyncClient
from lxml import etree

from app.domain.invoice import Fatura, Satir
from app.domain.ubl_irsaliye import Irsaliye, IrsaliyeSatir, TeslimatAdresi, build_despatch_xml
from app.domain.ubl_tr import PostaKodluTaraf, build_invoice_xml, tckn_gecerli_mi
from tests.domain.test_ubl_xsd import _schema as _fatura_schema
from tests.domain.test_ubl_schematron import schematron_failures
from tests.test_irsaliye import _islem, _satir, _stok_girisi, _urun
from tests.test_ubl_irsaliye import PLAKA, SOFOR_TCKN, _profil as _irs_profil


TCKN_SATICI = "10000000146"
FIRMA_TCKN = {
    "unvan": "Ali Veli Ticaret",
    "vkn": TCKN_SATICI,
    "ad": "Ali",
    "soyad": "Veli",
    "vergi_dairesi": "Kadikoy",
    "adres": "Cadde 1",
    "il": "Istanbul",
    "ilce": "Kadikoy",
    "posta_kodu": "34700",
}
FIRMA_VKN = {"unvan": "Test AS", "vkn": "1234567890", "il": "Istanbul", "posta_kodu": "34700"}
DESPATCH = "urn:oasis:names:specification:ubl:schema:xsd:DespatchAdvice-2"
INVOICE = "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
NS_CAC = "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
NS_CBC = "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"
NS_D = {"d": DESPATCH, "cac": NS_CAC, "cbc": NS_CBC}
NS_I = {"i": INVOICE, "cac": NS_CAC, "cbc": NS_CBC}


@pytest.mark.parametrize(
    ("deger", "beklenen"),
    [
        ("10000000146", True),
        ("12345678901", False),
        ("00000000000", False),
        ("1000000014", False),
        ("1000000014a", False),
    ],
)
def test_tckn_algoritmasi(deger: str, beklenen: bool) -> None:
    assert tckn_gecerli_mi(deger) is beklenen


def _seller_tckn() -> PostaKodluTaraf:
    return PostaKodluTaraf(
        unvan="Ali Veli Ticaret",
        vergi_no=TCKN_SATICI,
        vergi_dairesi="Kadikoy",
        adres="Cad 1 No 2",
        sehir="Istanbul",
        ilce="Kadikoy",
        email="info@satici.test",
        telefon="02161234567",
        ad="Ali",
        soyad="Veli",
        posta_kodu="34700",
    )


def test_tckn_satici_person_ve_postal_zone_xmlde() -> None:
    fatura = Fatura(
        no="ABC2026000000001",
        tarih=date(2026, 10, 7),
        satici=_seller_tckn(),
        alici=PostaKodluTaraf("Alici AS", "9876543217", sehir="Ankara", posta_kodu="06000"),
        satirlar=[Satir("Urun", D("1"), D("100"))],
        uuid="11111111-2222-3333-4444-555555555555",
    )
    xml = build_invoice_xml(fatura)
    doc = etree.fromstring(xml)
    supplier = "cac:AccountingSupplierParty/cac:Party"
    assert doc.xpath(f"{supplier}/cac:PartyIdentification/cbc:ID", namespaces=NS_I)[0].get("schemeID") == "TCKN"
    assert doc.xpath(f"{supplier}/cac:Person/cbc:FirstName", namespaces=NS_I)[0].text == "Ali"
    assert doc.xpath(f"{supplier}/cac:Person/cbc:FamilyName", namespaces=NS_I)[0].text == "Veli"
    assert doc.xpath(f"{supplier}/cac:PostalAddress/cbc:PostalZone", namespaces=NS_I)[0].text == "34700"
    customer = "cac:AccountingCustomerParty/cac:Party/cac:PostalAddress"
    assert doc.xpath(f"{customer}/cbc:PostalZone", namespaces=NS_I)[0].text == "06000"
    assert _fatura_schema().validate(doc), "XSD"
    assert schematron_failures(xml) == []


def test_postal_zone_yoksa_yazilmaz() -> None:
    fatura = Fatura(
        no="ABC2026000000001",
        tarih=date(2026, 10, 7),
        satici=PostaKodluTaraf("Satici AS", "1234567890", "Kadikoy", "Cad 1", "Istanbul"),
        alici=PostaKodluTaraf("Alici AS", "9876543217"),
        satirlar=[Satir("Urun", D("1"), D("100"))],
        uuid="11111111-2222-3333-4444-555555555555",
    )
    doc = etree.fromstring(build_invoice_xml(fatura))
    assert not doc.xpath("//cbc:PostalZone", namespaces=NS_I)


def _despatch(sofor_tckn: str = SOFOR_TCKN, teslimat: TeslimatAdresi | None = None) -> bytes:
    irs = Irsaliye(
        no="IRS2026000000001",
        tarih=date(2026, 10, 8),
        saat=time(10, 5, 0),
        sevk_tarihi=date(2026, 10, 8),
        gonderen=_seller_tckn(),
        alici=PostaKodluTaraf("Alici AS", "9876543217", "Cankaya", "Adres 5", "Ankara", ilce="Cankaya"),
        satirlar=[IrsaliyeSatir("Urun", D("3"), "C62", "K-1")],
        uuid="11111111-2222-3333-4444-555555555555",
        plaka="34 ABC 123",
        sofor_adi="Ali Veli",
        sofor_tckn=sofor_tckn,
        teslimat=teslimat,
    )
    return build_despatch_xml(irs)


def test_sofor_tckn_ve_nationality_xmlde() -> None:
    doc = etree.fromstring(_despatch())
    person = "/d:DespatchAdvice/cac:Shipment/cac:ShipmentStage/cac:DriverPerson"
    tckn = doc.xpath(f"{person}/cbc:ID", namespaces=NS_D)[0]
    assert tckn.text == SOFOR_TCKN and tckn.get("schemeID") == "TCKN"
    assert doc.xpath(f"{person}/cbc:NationalityID", namespaces=NS_D)[0].text == "TR"
    assert doc.xpath(f"{person}/cbc:FirstName", namespaces=NS_D)[0].text == "Ali"


def test_teslimat_adresi_xmlde_postal_zone_ile() -> None:
    teslimat = TeslimatAdresi(adres="Depo Yolu 9", sehir="Bursa", ilce="Osmangazi", posta_kodu="16010")
    doc = etree.fromstring(_despatch(teslimat=teslimat))
    address = "/d:DespatchAdvice/cac:Shipment/cac:Delivery/cac:DeliveryAddress"
    assert doc.xpath(f"{address}/cbc:StreetName", namespaces=NS_D)[0].text == "Depo Yolu 9"
    assert doc.xpath(f"{address}/cbc:CityName", namespaces=NS_D)[0].text == "Bursa"
    assert doc.xpath(f"{address}/cbc:CitySubdivisionName", namespaces=NS_D)[0].text == "Osmangazi"
    assert doc.xpath(f"{address}/cbc:PostalZone", namespaces=NS_D)[0].text == "16010"


def test_teslimat_yoksa_alici_adresi_kullanilir() -> None:
    doc = etree.fromstring(_despatch())
    address = "/d:DespatchAdvice/cac:Shipment/cac:Delivery/cac:DeliveryAddress"
    assert doc.xpath(f"{address}/cbc:CityName", namespaces=NS_D)[0].text == "Ankara"
    assert not doc.xpath(f"{address}/cbc:PostalZone", namespaces=NS_D)


@pytest.mark.parametrize("tckn", ["", "12345678901"])
def test_sofor_tckn_gecersizse_domain_reddeder(tckn: str) -> None:
    with pytest.raises(ValueError, match="TCKN"):
        _despatch(sofor_tckn=tckn)


async def _firma(client: AsyncClient, t: dict, veri: dict) -> object:
    return await client.put("/api/efatura/firma-profili", json=veri, headers=t["headers"])


@pytest.mark.asyncio
async def test_firma_tckn_kabul_edilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await _firma(client, t, FIRMA_TCKN)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["vkn"] == TCKN_SATICI
    assert body["ad"] == "Ali" and body["soyad"] == "Veli"
    assert body["posta_kodu"] == "34700"


@pytest.mark.asyncio
async def test_firma_tckn_ad_soyad_zorunlu(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await _firma(client, t, {**FIRMA_TCKN, "soyad": "  "})
    assert r.status_code == 422
    r = await _firma(client, t, {k: v for k, v in FIRMA_TCKN.items() if k != "ad"})
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_firma_gecersiz_tckn_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await _firma(client, t, {**FIRMA_TCKN, "vkn": "12345678901"})
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_firma_vkn_12_hane_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await _firma(client, t, {**FIRMA_TCKN, "vkn": "123456789012"})
    assert r.status_code == 422


@pytest.mark.parametrize("kod", ["3470", "347000", "34a00"])
@pytest.mark.asyncio
async def test_firma_posta_kodu_bes_hane(client: AsyncClient, make_tenant, kod: str) -> None:
    t = await make_tenant()
    r = await _firma(client, t, {**FIRMA_VKN, "posta_kodu": kod})
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_tckn_firma_efatura_xmlinde_person(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    h = t["headers"]
    assert (await _firma(client, t, FIRMA_TCKN)).status_code == 200
    r = await client.post("/api/cari", json={"unvan": "Acme Ltd", "vergi_no": "9876543217", "tip": "musteri", "posta_kodu": "06000"}, headers=h)
    assert r.status_code == 201, r.text
    r = await client.post(
        "/api/fatura",
        json={"tip": "satis", "cari_id": r.json()["id"], "satirlar": [{"miktar": "2", "birim_fiyat": "100", "kdv_orani": 20, "birim": "adet", "aciklama": "Mal"}]},
        headers=h,
    )
    assert r.status_code == 201, r.text
    fid = r.json()["id"]
    assert (await client.post(f"/api/fatura/{fid}/onayla", headers=h)).status_code == 200
    r = await client.get(f"/api/efatura/fatura/{fid}/xml", headers=h)
    assert r.status_code == 200, r.text
    assert _fatura_schema().validate(etree.fromstring(r.content))
    assert schematron_failures(r.content) == []
    doc = etree.fromstring(r.content)
    supplier = "cac:AccountingSupplierParty/cac:Party"
    assert doc.xpath(f"{supplier}/cac:Person/cbc:FirstName", namespaces=NS_I)[0].text == "Ali"
    assert doc.xpath(f"{supplier}/cac:PostalAddress/cbc:PostalZone", namespaces=NS_I)[0].text == "34700"
    assert doc.xpath("cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cbc:PostalZone", namespaces=NS_I)[0].text == "06000"


@pytest.mark.asyncio
async def test_cari_posta_kodu(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    h = t["headers"]
    r = await client.post("/api/cari", json={"unvan": "X", "tip": "musteri", "posta_kodu": "3470"}, headers=h)
    assert r.status_code == 422
    r = await client.post("/api/cari", json={"unvan": "X", "tip": "musteri", "posta_kodu": "06000"}, headers=h)
    assert r.status_code == 201, r.text
    assert r.json()["posta_kodu"] == "06000"
    cari_id = r.json()["id"]
    r = await client.patch(f"/api/cari/{cari_id}", json={"posta_kodu": "0600a"}, headers=h)
    assert r.status_code == 422
    r = await client.patch(f"/api/cari/{cari_id}", json={"posta_kodu": None}, headers=h)
    assert r.status_code == 200 and r.json()["posta_kodu"] is None


async def _cari_adresli(client: AsyncClient, t: dict) -> str:
    r = await client.post(
        "/api/cari",
        json={
            "unvan": "Acme", "vergi_no": "9876543217", "tip": "musteri",
            "adres": "Cadde 5", "il": "Ankara", "ilce": "Cankaya", "posta_kodu": "06680",
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _irsaliye_onayli(client: AsyncClient, t: dict, cari: str, **over: object) -> dict:
    urun = await _urun(client, t)
    await _stok_girisi(client, t, urun, "10")
    body: dict[str, object] = {"arac_plaka": PLAKA, "sofor_adi": "Ali Veli", "sofor_tckn": SOFOR_TCKN}
    body.update(over)
    r = await client.post(
        "/api/irsaliye",
        json={"tip": "satis", "cari_id": cari, "satirlar": [_satir(urun, miktar="3")], **body},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    r = await _islem(client, t, r.json()["id"], "onayla")
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.asyncio
async def test_sofor_verildiyse_tckn_zorunlu(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari_adresli(client, t)
    urun = await _urun(client, t)
    base = {"tip": "satis", "cari_id": cari, "satirlar": [_satir(urun)], "arac_plaka": PLAKA}
    r = await client.post("/api/irsaliye", json={**base, "sofor_adi": "Ali Veli"}, headers=t["headers"])
    assert r.status_code == 422
    r = await client.post("/api/irsaliye", json={**base, "sofor_adi": "Ali Veli", "sofor_tckn": "12345678901"}, headers=t["headers"])
    assert r.status_code == 422
    r = await client.post("/api/irsaliye", json={**base, "sofor_tckn": SOFOR_TCKN}, headers=t["headers"])
    assert r.status_code == 422
    r = await client.post("/api/irsaliye", json={**base, "sofor_tckn": "1234"}, headers=t["headers"])
    assert r.status_code == 422
    r = await client.post("/api/irsaliye", json=base, headers=t["headers"])
    assert r.status_code == 201, r.text


@pytest.mark.asyncio
async def test_teslimat_cariden_varsayilan_ve_xmlde(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _irs_profil(client, t)
    cari = await _cari_adresli(client, t)
    irs = await _irsaliye_onayli(client, t, cari)
    assert irs["teslimat_adres"] == "Cadde 5"
    assert irs["teslimat_il"] == "Ankara"
    assert irs["teslimat_ilce"] == "Cankaya"
    assert irs["teslimat_posta_kodu"] == "06680"
    assert irs["sofor_tckn"] == SOFOR_TCKN
    r = await client.get(f"/api/irsaliye/{irs['id']}/xml", headers=t["headers"])
    assert r.status_code == 200, r.text
    doc = etree.fromstring(r.content)
    address = "/d:DespatchAdvice/cac:Shipment/cac:Delivery/cac:DeliveryAddress"
    assert doc.xpath(f"{address}/cbc:PostalZone", namespaces=NS_D)[0].text == "06680"
    assert doc.xpath(f"{address}/cbc:CityName", namespaces=NS_D)[0].text == "Ankara"


@pytest.mark.asyncio
async def test_teslimat_irsaliyede_degistirilebilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _irs_profil(client, t)
    cari = await _cari_adresli(client, t)
    irs = await _irsaliye_onayli(
        client, t, cari, teslimat_adres="Depo 1", teslimat_il="Bursa", teslimat_posta_kodu="16010"
    )
    assert irs["teslimat_adres"] == "Depo 1"
    assert irs["teslimat_il"] == "Bursa"
    assert irs["teslimat_ilce"] == "Cankaya"
    r = await client.get(f"/api/irsaliye/{irs['id']}/xml", headers=t["headers"])
    doc = etree.fromstring(r.content)
    address = "/d:DespatchAdvice/cac:Shipment/cac:Delivery/cac:DeliveryAddress"
    assert doc.xpath(f"{address}/cbc:CityName", namespaces=NS_D)[0].text == "Bursa"
    assert doc.xpath(f"{address}/cbc:PostalZone", namespaces=NS_D)[0].text == "16010"
    assert doc.xpath(f"{address}/cbc:StreetName", namespaces=NS_D)[0].text == "Depo 1"


@pytest.mark.asyncio
async def test_teslimat_cari_degisince_varsayilana_doner(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    h = t["headers"]
    cari_a = await _cari_adresli(client, t)
    r = await client.post("/api/cari", json={"unvan": "Baska", "tip": "musteri", "il": "Izmir", "posta_kodu": "35000"}, headers=h)
    assert r.status_code == 201, r.text
    cari_b = r.json()["id"]
    urun = await _urun(client, t)
    r = await client.post(
        "/api/irsaliye",
        json={"tip": "satis", "cari_id": cari_a, "satirlar": [_satir(urun)], "teslimat_il": "Antalya"},
        headers=h,
    )
    assert r.status_code == 201, r.text
    irs_id = r.json()["id"]
    assert r.json()["teslimat_il"] == "Antalya"
    r = await client.patch(f"/api/irsaliye/{irs_id}", json={"cari_id": cari_b}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["teslimat_il"] == "Izmir"
    assert r.json()["teslimat_posta_kodu"] == "35000"
    assert r.json()["teslimat_adres"] is None


@pytest.mark.asyncio
async def test_taslak_patch_sofor_tckn_dogrulanir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari_adresli(client, t)
    urun = await _urun(client, t)
    r = await client.post(
        "/api/irsaliye",
        json={"tip": "satis", "cari_id": cari, "satirlar": [_satir(urun)], "arac_plaka": PLAKA},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    irs_id = r.json()["id"]
    r = await client.patch(f"/api/irsaliye/{irs_id}", json={"sofor_adi": "Ali Veli"}, headers=t["headers"])
    assert r.status_code == 422
    r = await client.patch(f"/api/irsaliye/{irs_id}", json={"sofor_adi": "Ali Veli", "sofor_tckn": SOFOR_TCKN}, headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.json()["sofor_tckn"] == SOFOR_TCKN
