from __future__ import annotations

import os
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pytest
from lxml import etree

from app.domain.invoice import Fatura, Profil, Satir, Senaryo, Taraf
from app.domain.tax import DiscountType
from app.domain.ubl_tr import build_invoice_xml


def _schema() -> etree.XMLSchema:
    base = os.environ.get("UBL_XSD_DIR")
    if not base:
        pytest.skip("UBL_XSD_DIR not set")
    main = Path(base) / "maindoc" / "UBL-Invoice-2.1.xsd"
    if not main.is_file():
        pytest.skip(f"{main} not found")
    return etree.XMLSchema(etree.parse(str(main)))


def _seller() -> Taraf:
    return Taraf(
        "Satici AS", "1234567890", "Kadikoy", "Cad 1 No 2", "Istanbul", ilce="Kadikoy",
        email="info@satici.test", telefon="02161234567",
    )


def _fatura(satirlar: list[Satir], alici: Taraf, **kw: object) -> Fatura:
    return Fatura(
        no="ABC2026000000001",
        tarih=date(2026, 10, 7),
        satici=_seller(),
        alici=alici,
        satirlar=satirlar,
        uuid="11111111-2222-3333-4444-555555555555",
        **kw,
    )


CASES = {
    "basic": lambda: _fatura([Satir("Urun", D("1"), D("100"))], Taraf("Alici AS", "9876543217")),
    "tckn_buyer": lambda: _fatura([Satir("Urun", D("2"), D("10.5"))], Taraf("Ali Veli", "10000000146")),
    "full": lambda: _fatura(
        [
            Satir("A", D("3"), D("33.3333"), D("20"), iskonto_tipi=DiscountType.PERCENT, iskonto=D("10"), urun_kodu="K-1"),
            Satir("B", D("7"), D("0.99"), D("1"), birim_kodu="KGM"),
            Satir("C", D("2.5"), D("0.03"), D("10"), iskonto_tipi=DiscountType.AMOUNT, iskonto=D("0.01")),
            Satir("D", D("1"), D("100"), D("20"), tevkifat=(5, 10), tevkifat_kodu="603"),
        ],
        Taraf("Alici AS", "9876543217", "Cankaya", "Adres 5", "Ankara", ilce="Cankaya", email="a@b.test", telefon="0312"),
        vade_tarihi=date(2026, 11, 7),
        notlar=["Not bir", "Not iki"],
        senaryo=Senaryo.TICARIFATURA,
    ),
    "istisna": lambda: _fatura(
        [Satir("Muaf", D("1"), D("50"), D("0"), istisna_kodu="201", istisna_sebebi="Istisna")],
        Taraf("Alici AS", "9876543217"),
    ),
    "earsiv": lambda: _fatura(
        [Satir("Urun", D("1"), D("100"))], Taraf("Ali Veli", "10000000146"), profil=Profil.E_ARSIV
    ),
}


@pytest.mark.parametrize("name", sorted(CASES))
def test_xml_validates_against_ubl_21_xsd(name: str) -> None:
    schema = _schema()
    doc = etree.fromstring(build_invoice_xml(CASES[name]()))
    assert schema.validate(doc), [f"{e.line}: {e.message}" for e in schema.error_log]
