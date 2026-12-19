from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, time
from decimal import Decimal

from lxml import etree

from app.domain.invoice import Taraf
from app.domain.kimlik_no import tckn_gecerli_mi
from app.domain.ubl_tr import (
    NS_CAC,
    NS_CBC,
    PostaKodluTaraf,
    _cac,
    _cbc,
    _party,
    adres_alanlari,
)

NS_DESPATCH = "urn:oasis:names:specification:ubl:schema:xsd:DespatchAdvice-2"
NSMAP = {None: NS_DESPATCH, "cac": NS_CAC, "cbc": NS_CBC}
UBL_VERSION_ID = "2.1"
CUSTOMIZATION_ID = "TR1.2.1"
PROFILE_ID = "TEMELIRSALIYE"
DESPATCH_TYPE_CODE = "SEVK"
PLAKA_SCHEME_ID = "PLAKA"
TCKN_SCHEME_ID = "TCKN"
NATIONALITY_ID = "TR"

_PLAKA_NORMALIZE = re.compile(r"\s+")
_PLAKA_PATTERN = re.compile(r"^(0[1-9]|[1-7][0-9]|8[01])[A-Z]+[0-9]+$")


@dataclass(frozen=True)
class IrsaliyeSatir:
    ad: str
    miktar: Decimal
    birim_kodu: str
    urun_kodu: str = ""

    def __post_init__(self) -> None:
        if self.miktar <= 0:
            raise ValueError("irsaliye satır miktarı sıfırdan büyük olmalıdır")


@dataclass(frozen=True)
class TeslimatAdresi:
    adres: str = ""
    sehir: str = ""
    ilce: str = ""
    posta_kodu: str = ""
    ulke: str = "Türkiye"


@dataclass(frozen=True)
class Irsaliye:
    no: str
    tarih: date
    saat: time
    sevk_tarihi: date
    gonderen: Taraf
    alici: Taraf
    satirlar: list[IrsaliyeSatir]
    uuid: str
    plaka: str
    sofor_adi: str = ""
    sofor_tckn: str = ""
    teslimat: TeslimatAdresi | None = None
    notlar: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.satirlar:
            raise ValueError("irsaliye satırı içermiyor")
        self.plaka_normalized()
        if self.sofor() is not None and not tckn_gecerli_mi(self.sofor_tckn):
            raise ValueError("şoför TCKN geçersiz veya eksik")

    def plaka_normalized(self) -> str:
        plaka = _PLAKA_NORMALIZE.sub("", self.plaka).upper()
        if not _PLAKA_PATTERN.match(plaka):
            raise ValueError(f"araç plakası geçersiz: {self.plaka!r}")
        return plaka

    def sofor(self) -> tuple[str, str] | None:
        parts = self.sofor_adi.split()
        if not parts:
            return None
        if len(parts) < 2:
            raise ValueError("şoför adı ve soyadı birlikte girilmelidir")
        return " ".join(parts[:-1]), parts[-1]


def _teslimat_adresi(irsaliye: Irsaliye) -> TeslimatAdresi:
    if irsaliye.teslimat is not None:
        return irsaliye.teslimat
    alici = irsaliye.alici
    posta_kodu = alici.posta_kodu if isinstance(alici, PostaKodluTaraf) else ""
    return TeslimatAdresi(alici.adres, alici.sehir, alici.ilce, posta_kodu, alici.ulke)


def _delivery_address(parent: etree._Element, teslimat: TeslimatAdresi) -> None:
    address = _cac(parent, "DeliveryAddress")
    adres_alanlari(address, teslimat.adres, teslimat.ilce, teslimat.sehir, teslimat.posta_kodu, teslimat.ulke)


def _shipment(root: etree._Element, irsaliye: Irsaliye) -> None:
    shipment = _cac(root, "Shipment")
    _cbc(shipment, "ID", irsaliye.no)
    stage = _cac(shipment, "ShipmentStage")
    transport = _cac(stage, "TransportMeans")
    road = _cac(transport, "RoadTransport")
    _cbc(road, "LicensePlateID", irsaliye.plaka_normalized(), schemeID=PLAKA_SCHEME_ID)
    driver = irsaliye.sofor()
    if driver is not None:
        person = _cac(stage, "DriverPerson")
        _cbc(person, "ID", irsaliye.sofor_tckn, schemeID=TCKN_SCHEME_ID)
        _cbc(person, "FirstName", driver[0])
        _cbc(person, "FamilyName", driver[1])
        _cbc(person, "NationalityID", NATIONALITY_ID)
    delivery = _cac(shipment, "Delivery")
    _delivery_address(delivery, _teslimat_adresi(irsaliye))
    despatch = _cac(delivery, "Despatch")
    _cbc(despatch, "ActualDespatchDate", irsaliye.sevk_tarihi.isoformat())
    _cbc(despatch, "ActualDespatchTime", irsaliye.saat.strftime("%H:%M:%S"))


def _despatch_line(root: etree._Element, index: int, satir: IrsaliyeSatir) -> None:
    line = _cac(root, "DespatchLine")
    _cbc(line, "ID", str(index))
    _cbc(line, "DeliveredQuantity", format(satir.miktar.normalize(), "f"), unitCode=satir.birim_kodu)
    order_line = _cac(line, "OrderLineReference")
    _cbc(order_line, "LineID", str(index))
    item = _cac(line, "Item")
    _cbc(item, "Name", satir.ad)
    if satir.urun_kodu:
        seller = _cac(item, "SellersItemIdentification")
        _cbc(seller, "ID", satir.urun_kodu)


def build_despatch_xml(irsaliye: Irsaliye) -> bytes:
    root = etree.Element(f"{{{NS_DESPATCH}}}DespatchAdvice", nsmap=NSMAP)
    _cbc(root, "UBLVersionID", UBL_VERSION_ID)
    _cbc(root, "CustomizationID", CUSTOMIZATION_ID)
    _cbc(root, "ProfileID", PROFILE_ID)
    _cbc(root, "ID", irsaliye.no)
    _cbc(root, "UUID", irsaliye.uuid)
    _cbc(root, "IssueDate", irsaliye.tarih.isoformat())
    _cbc(root, "IssueTime", irsaliye.saat.strftime("%H:%M:%S"))
    _cbc(root, "DespatchAdviceTypeCode", DESPATCH_TYPE_CODE)
    for note in irsaliye.notlar:
        if note.strip():
            _cbc(root, "Note", note)
    _cbc(root, "LineCountNumeric", str(len(irsaliye.satirlar)))
    _party(root, "DespatchSupplierParty", irsaliye.gonderen)
    _party(root, "DeliveryCustomerParty", irsaliye.alici)
    _shipment(root, irsaliye)
    for index, satir in enumerate(irsaliye.satirlar, start=1):
        _despatch_line(root, index, satir)
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", pretty_print=True)
