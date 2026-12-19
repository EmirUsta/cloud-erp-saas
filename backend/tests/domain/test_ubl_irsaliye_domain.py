from __future__ import annotations

import os
from datetime import date, time
from decimal import Decimal as D
from pathlib import Path

import pytest
from lxml import etree

from app.domain.invoice import Taraf
from app.domain.ubl_irsaliye import Irsaliye, IrsaliyeSatir, build_despatch_xml

NS = {
    "d": "urn:oasis:names:specification:ubl:schema:xsd:DespatchAdvice-2",
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
}


def _schema() -> etree.XMLSchema:
    base = os.environ.get("UBL_XSD_DIR")
    if not base:
        pytest.skip("UBL_XSD_DIR not set")
    main = Path(base) / "maindoc" / "UBL-DespatchAdvice-2.1.xsd"
    if not main.is_file():
        pytest.skip(f"{main} not found")
    return etree.XMLSchema(etree.parse(str(main)))


def _irsaliye(**over: object) -> Irsaliye:
    base: dict[str, object] = {
        "no": "IRS2026000000001",
        "tarih": date(2026, 10, 8),
        "saat": time(10, 5, 0),
        "sevk_tarihi": date(2026, 10, 8),
        "gonderen": Taraf(
            "Satici AS", "1234567890", "Kadikoy", "Cad 1", "Istanbul", ilce="Kadikoy",
            email="info@satici.test", telefon="02161234567",
        ),
        "alici": Taraf("Alici AS", "9876543217", "Cankaya", "Adres 5", "Ankara", ilce="Cankaya"),
        "satirlar": [IrsaliyeSatir("Urun", D("3"), "C62", "K-1")],
        "uuid": "11111111-2222-3333-4444-555555555555",
        "plaka": "34 ABC 123",
        "sofor_adi": "Ali Veli",
        "sofor_tckn": "10000000146",
    }
    base.update(over)
    return Irsaliye(**base)  # type: ignore[arg-type]


CASES = {
    "basic": lambda: _irsaliye(),
    "tckn_buyer": lambda: _irsaliye(alici=Taraf("Ali Veli", "10000000146")),
    "multi_line_no_driver": lambda: _irsaliye(
        satirlar=[
            IrsaliyeSatir("A", D("2.5"), "KGM", "K-A"),
            IrsaliyeSatir("B", D("10"), "C62"),
            IrsaliyeSatir("C", D("0.75"), "LTR", "K-C"),
        ],
        sofor_adi="",
        sevk_tarihi=date(2026, 10, 9),
        notlar=["Kapida imza"],
        plaka="06A1234",
    ),
    "no_postal_no_subdivision": lambda: _irsaliye(
        alici=Taraf("Alici AS", "9876543217"),
        gonderen=Taraf("Satici AS", "1234567890"),
    ),
}


@pytest.mark.parametrize("name", sorted(CASES))
def test_xml_validates_against_despatch_advice_xsd(name: str) -> None:
    schema = _schema()
    doc = etree.fromstring(build_despatch_xml(CASES[name]()))
    assert schema.validate(doc), [f"{e.line}: {e.message}" for e in schema.error_log]


def _find(doc: etree._Element, path: str) -> etree._Element:
    found = doc.xpath(path, namespaces=NS)
    assert len(found) == 1, f"{path} -> {len(found)} elements"
    return found[0]


def test_root_alanlari() -> None:
    doc = etree.fromstring(build_despatch_xml(_irsaliye()))
    assert doc.tag == f"{{{NS['d']}}}DespatchAdvice"
    assert _find(doc, "/d:DespatchAdvice/cbc:UBLVersionID").text == "2.1"
    assert _find(doc, "/d:DespatchAdvice/cbc:CustomizationID").text == "TR1.2.1"
    assert _find(doc, "/d:DespatchAdvice/cbc:ProfileID").text == "TEMELIRSALIYE"
    assert _find(doc, "/d:DespatchAdvice/cbc:ID").text == "IRS2026000000001"
    assert _find(doc, "/d:DespatchAdvice/cbc:UUID").text == "11111111-2222-3333-4444-555555555555"
    assert _find(doc, "/d:DespatchAdvice/cbc:IssueDate").text == "2026-10-08"
    assert _find(doc, "/d:DespatchAdvice/cbc:IssueTime").text == "10:05:00"
    assert _find(doc, "/d:DespatchAdvice/cbc:DespatchAdviceTypeCode").text == "SEVK"
    assert _find(doc, "/d:DespatchAdvice/cbc:LineCountNumeric").text == "1"


def test_taraflar_ve_vkn_scheme() -> None:
    doc = etree.fromstring(build_despatch_xml(_irsaliye()))
    supplier = _find(doc, "/d:DespatchAdvice/cac:DespatchSupplierParty/cac:Party/cac:PartyIdentification/cbc:ID")
    assert supplier.text == "1234567890"
    assert supplier.get("schemeID") == "VKN"
    customer = _find(doc, "/d:DespatchAdvice/cac:DeliveryCustomerParty/cac:Party/cac:PartyIdentification/cbc:ID")
    assert customer.text == "9876543217"
    assert customer.get("schemeID") == "VKN"


def test_tckn_alici_person_olarak_yazilir() -> None:
    doc = etree.fromstring(build_despatch_xml(CASES["tckn_buyer"]()))
    customer = _find(doc, "/d:DespatchAdvice/cac:DeliveryCustomerParty/cac:Party/cac:PartyIdentification/cbc:ID")
    assert customer.get("schemeID") == "TCKN"
    assert _find(doc, "/d:DespatchAdvice/cac:DeliveryCustomerParty/cac:Party/cac:Person/cbc:FirstName").text == "Ali"
    assert _find(doc, "/d:DespatchAdvice/cac:DeliveryCustomerParty/cac:Party/cac:Person/cbc:FamilyName").text == "Veli"
    assert not doc.xpath("/d:DespatchAdvice/cac:DespatchSupplierParty/cac:Party/cac:Person", namespaces=NS)


def test_plaka_ve_sofor_sevkiyat_stage_altinda() -> None:
    doc = etree.fromstring(build_despatch_xml(_irsaliye()))
    plate = _find(
        doc,
        "/d:DespatchAdvice/cac:Shipment/cac:ShipmentStage/cac:TransportMeans/cac:RoadTransport/cbc:LicensePlateID",
    )
    assert plate.text == "34ABC123"
    assert plate.get("schemeID") == "PLAKA"
    assert _find(doc, "/d:DespatchAdvice/cac:Shipment/cac:ShipmentStage/cac:DriverPerson/cbc:FirstName").text == "Ali"
    assert _find(doc, "/d:DespatchAdvice/cac:Shipment/cac:ShipmentStage/cac:DriverPerson/cbc:FamilyName").text == "Veli"
    assert not doc.xpath("/d:DespatchAdvice/cac:Shipment/cac:DriverPerson", namespaces=NS)


def test_sofor_adi_bos_ise_driver_yazilmaz_ama_plaka_kalir() -> None:
    doc = etree.fromstring(build_despatch_xml(_irsaliye(sofor_adi="")))
    assert not doc.xpath("//cac:DriverPerson", namespaces=NS)
    assert _find(
        doc,
        "/d:DespatchAdvice/cac:Shipment/cac:ShipmentStage/cac:TransportMeans/cac:RoadTransport/cbc:LicensePlateID",
    ).text == "34ABC123"


def test_sevk_tarihi_ve_saati_delivery_despatch_altinda() -> None:
    doc = etree.fromstring(build_despatch_xml(_irsaliye(sevk_tarihi=date(2026, 10, 9))))
    despatch = "/d:DespatchAdvice/cac:Shipment/cac:Delivery/cac:Despatch"
    assert _find(doc, f"{despatch}/cbc:ActualDespatchDate").text == "2026-10-09"
    assert _find(doc, f"{despatch}/cbc:ActualDespatchTime").text == "10:05:00"
    address = "/d:DespatchAdvice/cac:Shipment/cac:Delivery/cac:DeliveryAddress"
    assert _find(doc, f"{address}/cbc:CityName").text == "Ankara"
    assert _find(doc, f"{address}/cbc:CitySubdivisionName").text == "Cankaya"
    assert _find(doc, f"{address}/cac:Country/cbc:Name").text == "Türkiye"


def test_satir_miktar_birim_ve_urun_kodu() -> None:
    doc = etree.fromstring(build_despatch_xml(CASES["multi_line_no_driver"]()))
    lines = doc.xpath("/d:DespatchAdvice/cac:DespatchLine", namespaces=NS)
    assert len(lines) == 3
    assert _find(doc, "/d:DespatchAdvice/cbc:LineCountNumeric").text == "3"
    first = lines[0]
    assert first.xpath("cbc:ID", namespaces=NS)[0].text == "1"
    quantity = first.xpath("cbc:DeliveredQuantity", namespaces=NS)[0]
    assert quantity.text == "2.5"
    assert quantity.get("unitCode") == "KGM"
    assert first.xpath("cac:OrderLineReference/cbc:LineID", namespaces=NS)[0].text == "1"
    assert first.xpath("cac:Item/cbc:Name", namespaces=NS)[0].text == "A"
    assert first.xpath("cac:Item/cac:SellersItemIdentification/cbc:ID", namespaces=NS)[0].text == "K-A"
    second = lines[1]
    assert not second.xpath("cac:Item/cac:SellersItemIdentification", namespaces=NS)
    assert second.xpath("cbc:DeliveredQuantity", namespaces=NS)[0].text == "10"


def test_plaka_normalize_edilir() -> None:
    doc = etree.fromstring(build_despatch_xml(_irsaliye(plaka=" 06 a 1234 ")))
    plate = _find(
        doc,
        "/d:DespatchAdvice/cac:Shipment/cac:ShipmentStage/cac:TransportMeans/cac:RoadTransport/cbc:LicensePlateID",
    )
    assert plate.text == "06A1234"


@pytest.mark.parametrize("plaka", ["", "XX", "99ABC123", "34 123"])
def test_gecersiz_plaka_reddedilir(plaka: str) -> None:
    with pytest.raises(ValueError, match="plaka"):
        build_despatch_xml(_irsaliye(plaka=plaka))


def test_tek_kelimelik_sofor_adi_reddedilir() -> None:
    with pytest.raises(ValueError, match="soyad"):
        build_despatch_xml(_irsaliye(sofor_adi="Ali"))


def test_cok_kelimeli_sofor_adinda_son_kelime_soyad() -> None:
    doc = etree.fromstring(build_despatch_xml(_irsaliye(sofor_adi="Ali Veli Ersoy")))
    person = "/d:DespatchAdvice/cac:Shipment/cac:ShipmentStage/cac:DriverPerson"
    assert _find(doc, f"{person}/cbc:FirstName").text == "Ali Veli"
    assert _find(doc, f"{person}/cbc:FamilyName").text == "Ersoy"


def test_satir_yok_reddedilir() -> None:
    with pytest.raises(ValueError, match="satır"):
        build_despatch_xml(_irsaliye(satirlar=[]))


@pytest.mark.parametrize("miktar", [D("0"), D("-1")])
def test_miktar_sifir_veya_negatif_reddedilir(miktar: D) -> None:
    with pytest.raises(ValueError):
        IrsaliyeSatir("Urun", miktar, "C62")
