from __future__ import annotations

from datetime import date
from decimal import Decimal as D

import pytest
from lxml import etree

from app.domain.invoice import Fatura, FaturaTipi, Profil, Satir, Senaryo, Taraf
from app.domain.tax import DiscountType
from app.domain.ubl_tr import NS_CAC, NS_CBC, NS_INVOICE, build_invoice_xml

NS = {"i": NS_INVOICE, "cac": NS_CAC, "cbc": NS_CBC}


def make(satirlar, **kw):
    return Fatura(
        no="ABC2026000000001",
        tarih=date(2026, 10, 7),
        satici=Taraf("Satici AS", "1234567890", "Kadikoy", "Cad 1", "Istanbul"),
        alici=Taraf("Ali Veli", "10000000146"),
        satirlar=satirlar,
        uuid="11111111-2222-3333-4444-555555555555",
        **kw,
    )


def parse(f):
    return etree.fromstring(build_invoice_xml(f))


def amt(root, path):
    return D(root.xpath(path, namespaces=NS)[0].text)


def test_header_fields():
    root = parse(make([Satir("Urun", D("1"), D("100"))]))
    x = lambda p: root.xpath(p, namespaces=NS)[0]
    assert x("cbc:UBLVersionID").text == "2.1"
    assert x("cbc:CustomizationID").text == "TR1.2"
    assert x("cbc:ProfileID").text == "TEMELFATURA"
    assert x("cbc:ID").text == "ABC2026000000001"
    assert x("cbc:UUID").text == "11111111-2222-3333-4444-555555555555"
    assert x("cbc:IssueDate").text == "2026-10-07"
    assert x("cbc:InvoiceTypeCode").text == "SATIS"
    assert x("cbc:DocumentCurrencyCode").text == "TRY"
    assert x("cac:AccountingSupplierParty/cac:Party/cac:PartyIdentification/cbc:ID").get("schemeID") == "VKN"
    assert x("cac:AccountingCustomerParty/cac:Party/cac:PartyIdentification/cbc:ID").get("schemeID") == "TCKN"
    assert x("cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cac:TaxScheme/cbc:TaxTypeCode").text == "0015"


def test_ticari_senaryo():
    root = parse(make([Satir("U", D("1"), D("1"))], senaryo=Senaryo.TICARIFATURA))
    assert root.xpath("cbc:ProfileID", namespaces=NS)[0].text == "TICARIFATURA"


def test_totals_match_xml():
    satirlar = [
        Satir("A", D("3"), D("33.3333"), D("20"), iskonto_tipi=DiscountType.PERCENT, iskonto=D("10")),
        Satir("B", D("7"), D("0.99"), D("1")),
        Satir("C", D("2.5"), D("0.03"), D("10")),
        Satir("D", D("1"), D("100"), D("20"), tevkifat=(5, 10), tevkifat_kodu="603"),
        Satir("E", D("1"), D("0.03"), D("20")),
    ]
    f = make(satirlar)
    root = parse(f)
    t = f.toplamlar()
    assert amt(root, "cac:TaxTotal/cbc:TaxAmount") == t.kdv
    assert amt(root, "cac:LegalMonetaryTotal/cbc:LineExtensionAmount") == t.taxable
    assert amt(root, "cac:LegalMonetaryTotal/cbc:PayableAmount") == t.grand_total
    assert amt(root, "cac:WithholdingTaxTotal/cbc:TaxAmount") == t.withholding_kdv
    line_ext = [D(e.text) for e in root.xpath("cac:InvoiceLine/cbc:LineExtensionAmount", namespaces=NS)]
    line_kdv = [D(e.text) for e in root.xpath("cac:InvoiceLine/cac:TaxTotal/cbc:TaxAmount", namespaces=NS)]
    assert sum(line_ext) == t.taxable
    assert sum(line_kdv) == t.kdv
    sub_tax = [D(e.text) for e in root.xpath("cac:TaxTotal/cac:TaxSubtotal/cbc:TaxAmount", namespaces=NS)]
    assert sum(sub_tax) == t.kdv
    assert len(root.xpath("cac:InvoiceLine", namespaces=NS)) == 5
    assert root.xpath("cbc:InvoiceTypeCode", namespaces=NS)[0].text == "TEVKIFAT"


def test_discount_in_line():
    root = parse(make([Satir("A", D("1"), D("100"), iskonto_tipi=DiscountType.PERCENT, iskonto=D("10"))]))
    assert amt(root, "cac:InvoiceLine/cac:AllowanceCharge/cbc:Amount") == D("10.00")
    assert amt(root, "cac:InvoiceLine/cbc:LineExtensionAmount") == D("90.00")
    assert amt(root, "cac:LegalMonetaryTotal/cbc:PayableAmount") == D("108.00")


def test_alis_rejected():
    with pytest.raises(ValueError):
        build_invoice_xml(make([Satir("A", D("1"), D("1"))], tip=FaturaTipi.ALIS))


def test_invalid_vergi_no():
    with pytest.raises(ValueError):
        Taraf("X", "123")


def test_earsiv_profile_default_enum():
    f = make([Satir("A", D("1"), D("1"))], profil=Profil.E_ARSIV)
    assert f.profil is Profil.E_ARSIV


def x1(root, path):
    return root.xpath(path, namespaces=NS)[0]


def test_alis_rejected_with_explicit_message():
    with pytest.raises(ValueError, match="ALIS .*cannot be generated"):
        build_invoice_xml(make([Satir("A", D("1"), D("1"))], tip=FaturaTipi.ALIS))


def test_earsiv_profile_id():
    root = parse(make([Satir("A", D("1"), D("1"))], profil=Profil.E_ARSIV))
    assert x1(root, "cbc:ProfileID").text == "EARSIVFATURA"


def test_party_details_and_person():
    f = make(
        [Satir("A", D("1"), D("1"))],
    )
    f.satici = Taraf("S AS", "1234567890", "VD", "Cad", "Ist", ilce="Kadikoy", email="a@b.test", telefon="555")
    root = parse(f)
    sup = "cac:AccountingSupplierParty/cac:Party"
    assert x1(root, sup + "/cac:PostalAddress/cbc:CitySubdivisionName").text == "Kadikoy"
    assert x1(root, sup + "/cac:Contact/cbc:ElectronicMail").text == "a@b.test"
    assert x1(root, sup + "/cac:Contact/cbc:Telephone").text == "555"
    assert x1(root, sup + "/cac:PartyTaxScheme/cac:TaxScheme/cbc:Name").text == "VD"
    cus = "cac:AccountingCustomerParty/cac:Party/cac:Person"
    assert x1(root, cus + "/cbc:FirstName").text == "Ali"
    assert x1(root, cus + "/cbc:FamilyName").text == "Veli"


def test_tckn_party_without_split_name_rejected():
    f = make([Satir("A", D("1"), D("1"))])
    f.alici = Taraf("Tek", "10000000146")
    with pytest.raises(ValueError, match="ad ve soyad"):
        build_invoice_xml(f)


def test_due_date_notes_item_code_unit():
    root = parse(
        make(
            [Satir("A", D("2"), D("5"), birim_kodu="KGM", urun_kodu="SKU-9")],
            vade_tarihi=date(2026, 11, 1),
            notlar=["Bir", "Iki"],
        )
    )
    assert x1(root, "cac:PaymentMeans/cbc:PaymentDueDate").text == "2026-11-01"
    assert [n.text for n in root.xpath("cbc:Note", namespaces=NS)] == ["Bir", "Iki"]
    assert x1(root, "cac:InvoiceLine/cac:Item/cac:SellersItemIdentification/cbc:ID").text == "SKU-9"
    assert x1(root, "cac:InvoiceLine/cbc:InvoicedQuantity").get("unitCode") == "KGM"


def test_withholding_uses_gib_code():
    root = parse(make([Satir("D", D("1"), D("100"), tevkifat=(5, 10), tevkifat_kodu="603")]))
    code = "cac:WithholdingTaxTotal/cac:TaxSubtotal/cac:TaxCategory/cac:TaxScheme/cbc:TaxTypeCode"
    assert x1(root, code).text == "603"
    assert x1(root, "cac:WithholdingTaxTotal/cac:TaxSubtotal/cbc:Percent").text == "50"


def test_withholding_requires_valid_code_and_percent():
    with pytest.raises(ValueError, match="tevkifat_kodu"):
        build_invoice_xml(make([Satir("D", D("1"), D("100"), tevkifat=(5, 10))]))
    with pytest.raises(ValueError, match="not valid for code"):
        build_invoice_xml(make([Satir("D", D("1"), D("100"), tevkifat=(9, 10), tevkifat_kodu="603")]))


def test_zero_rate_requires_exemption_and_sets_istisna():
    with pytest.raises(ValueError, match="istisna_kodu"):
        build_invoice_xml(make([Satir("A", D("1"), D("100"), D("0"))]))
    root = parse(make([Satir("A", D("1"), D("100"), D("0"), istisna_kodu="201")]))
    assert x1(root, "cbc:InvoiceTypeCode").text == "ISTISNA"
    cat = "cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory"
    assert x1(root, cat + "/cbc:TaxExemptionReasonCode").text == "201"
    assert x1(root, cat + "/cbc:TaxExemptionReason").text


def test_unit_dictionary():
    from app.domain.units import birim_kodu

    assert birim_kodu("Adet") == "C62"
    assert birim_kodu("KG") == "KGM"
    assert birim_kodu("lt") == "LTR"
    assert birim_kodu("m") == "MTR"
    assert birim_kodu("paket") == "PA"
    assert birim_kodu("gün") == "DAY"
    assert birim_kodu("xyz-unknown") == "C62"
    assert birim_kodu("NIU") == "NIU"
    with pytest.raises(ValueError):
        birim_kodu("bilinmeyen", strict=True)
