from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from lxml import etree

from app.domain.gib_codes import (
    EARSIV_PROFILE_ID,
    IHRAC_REASON_CODES,
    ISTISNA_REASON_CODES,
    OZEL_MATRAH_REASON_CODES,
    TAX_EXEMPTION_REASON_CODES,
    WITHHOLDING_PERCENTS,
)
from app.domain.invoice import Fatura, FaturaTipi, Profil, Satir, Taraf
from app.domain.kimlik_no import tckn_gecerli_mi
from app.domain.money import format_amount, format_unit_price
from app.domain.tax import DiscountType, DocumentTotals, LineTotals

NS_INVOICE = "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
NS_CAC = "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
NS_CBC = "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"
NSMAP = {None: NS_INVOICE, "cac": NS_CAC, "cbc": NS_CBC}

ALIS_REJECTED_MESSAGE = (
    "ALIS (incoming) invoices are issued by the supplier and cannot be generated as UBL-TR; only SATIS invoices can be issued"
)
PAYMENT_MEANS_UNSPECIFIED = "ZZZ"
TRY = "TRY"
EXEMPTION_NO_TYPE_CHANGE = "555"


@dataclass(frozen=True)
class PostaKodluTaraf(Taraf):
    posta_kodu: str = ""


def _cbc(parent: etree._Element, name: str, text: str, **attrs: str) -> etree._Element:
    el = etree.SubElement(parent, f"{{{NS_CBC}}}{name}")
    el.text = text
    for key, value in attrs.items():
        el.set(key, value)
    return el


def _cac(parent: etree._Element, name: str) -> etree._Element:
    return etree.SubElement(parent, f"{{{NS_CAC}}}{name}")


def adres_alanlari(
    address: etree._Element, adres: str, ilce: str, sehir: str, posta_kodu: str, ulke: str
) -> None:
    if adres:
        _cbc(address, "StreetName", adres)
    if ilce:
        _cbc(address, "CitySubdivisionName", ilce)
    _cbc(address, "CityName", sehir or "-")
    if posta_kodu:
        _cbc(address, "PostalZone", posta_kodu)
    country = _cac(address, "Country")
    _cbc(country, "Name", ulke)


def _party(parent: etree._Element, wrapper: str, taraf: Taraf) -> None:
    outer = _cac(parent, wrapper)
    party = _cac(outer, "Party")
    ident = _cac(party, "PartyIdentification")
    _cbc(ident, "ID", taraf.vergi_no, schemeID=taraf.scheme_id)
    if taraf.scheme_id == "VKN" or taraf.unvan:
        name = _cac(party, "PartyName")
        _cbc(name, "Name", taraf.unvan)
    address = _cac(party, "PostalAddress")
    posta_kodu = taraf.posta_kodu if isinstance(taraf, PostaKodluTaraf) else ""
    adres_alanlari(address, taraf.adres, taraf.ilce, taraf.sehir, posta_kodu, taraf.ulke)
    if taraf.vergi_dairesi:
        scheme = _cac(party, "PartyTaxScheme")
        office = _cac(scheme, "TaxScheme")
        _cbc(office, "Name", taraf.vergi_dairesi)
    if taraf.telefon or taraf.email:
        contact = _cac(party, "Contact")
        if taraf.telefon:
            _cbc(contact, "Telephone", taraf.telefon)
        if taraf.email:
            _cbc(contact, "ElectronicMail", taraf.email)
    if taraf.scheme_id == "TCKN":
        first, family = taraf.kisi_adi()
        person = _cac(party, "Person")
        _cbc(person, "FirstName", first)
        _cbc(person, "FamilyName", family)


def _tax_subtotal(
    parent: etree._Element,
    currency: str,
    taxable: Decimal,
    tax: Decimal,
    rate: Decimal,
    code: str,
    name: str,
    exemption: tuple[str, str] | None = None,
) -> None:
    sub = _cac(parent, "TaxSubtotal")
    _cbc(sub, "TaxableAmount", format_amount(taxable), currencyID=currency)
    _cbc(sub, "TaxAmount", format_amount(tax), currencyID=currency)
    _cbc(sub, "Percent", format(rate.normalize(), "f"))
    category = _cac(sub, "TaxCategory")
    if exemption is not None:
        _cbc(category, "TaxExemptionReasonCode", exemption[0])
        _cbc(category, "TaxExemptionReason", exemption[1])
    scheme = _cac(category, "TaxScheme")
    _cbc(scheme, "Name", name)
    _cbc(scheme, "TaxTypeCode", code)


def _withholding_percent(satir: Satir) -> Decimal:
    if satir.tevkifat is None:
        raise ValueError("line has no withholding")
    num, den = satir.tevkifat
    return Decimal(num) * 100 / Decimal(den)


def _check_withholding(satir: Satir) -> None:
    if satir.tevkifat is None:
        return
    percent = _withholding_percent(satir)
    allowed = WITHHOLDING_PERCENTS.get(satir.tevkifat_kodu)
    if allowed is None:
        raise ValueError(f"tevkifat_kodu is required and must be a GIB withholding code, got {satir.tevkifat_kodu!r}")
    if percent not in {Decimal(p) for p in allowed}:
        raise ValueError(
            f"withholding percent {percent.normalize():f} is not valid for code {satir.tevkifat_kodu}; allowed {allowed}"
        )


def _exemption(satir: Satir) -> tuple[str, str] | None:
    if satir.kdv_orani != 0:
        return None
    code = satir.istisna_kodu
    if code not in TAX_EXEMPTION_REASON_CODES:
        raise ValueError(f"line with 0% KDV needs a valid istisna_kodu, got {code!r}")
    if code in OZEL_MATRAH_REASON_CODES or code in IHRAC_REASON_CODES:
        raise ValueError(f"istisna_kodu {code} requires OZELMATRAH/IHRACKAYITLI invoice type which is not supported")
    return code, satir.istisna_sebebi or f"KDV istisna sebep kodu {code}"


def _invoice_line(
    root: etree._Element, index: int, satir: Satir, totals: LineTotals, currency: str
) -> None:
    line = _cac(root, "InvoiceLine")
    _cbc(line, "ID", str(index))
    _cbc(line, "InvoicedQuantity", format(satir.miktar.normalize(), "f"), unitCode=satir.birim_kodu)
    _cbc(line, "LineExtensionAmount", format_amount(totals.taxable), currencyID=currency)
    if totals.discount > 0:
        allowance = _cac(line, "AllowanceCharge")
        _cbc(allowance, "ChargeIndicator", "false")
        if satir.iskonto_tipi is DiscountType.PERCENT:
            _cbc(allowance, "MultiplierFactorNumeric", format((satir.iskonto / 100).normalize(), "f"))
        _cbc(allowance, "Amount", format_amount(totals.discount), currencyID=currency)
        _cbc(allowance, "BaseAmount", format_amount(totals.gross), currencyID=currency)
    tax_total = _cac(line, "TaxTotal")
    _cbc(tax_total, "TaxAmount", format_amount(totals.kdv), currencyID=currency)
    _tax_subtotal(tax_total, currency, totals.taxable, totals.kdv, totals.kdv_rate, "0015", "KDV", _exemption(satir))
    if satir.tevkifat is not None:
        wh = _cac(line, "WithholdingTaxTotal")
        _cbc(wh, "TaxAmount", format_amount(totals.withholding_kdv), currencyID=currency)
        _tax_subtotal(
            wh,
            currency,
            totals.kdv,
            totals.withholding_kdv,
            _withholding_percent(satir),
            satir.tevkifat_kodu,
            "KDV TEVKIFAT",
        )
    item = _cac(line, "Item")
    _cbc(item, "Name", satir.ad)
    if satir.urun_kodu:
        seller = _cac(item, "SellersItemIdentification")
        _cbc(seller, "ID", satir.urun_kodu)
    price = _cac(line, "Price")
    _cbc(price, "PriceAmount", format_unit_price(totals.unit_price), currencyID=currency)


def _pricing_exchange_rate(root: etree._Element, currency: str, kur: Decimal) -> None:
    rate = _cac(root, "PricingExchangeRate")
    _cbc(rate, "SourceCurrencyCode", currency)
    _cbc(rate, "TargetCurrencyCode", TRY)
    _cbc(rate, "CalculationRate", format(kur.normalize(), "f"))


def _invoice_type(fatura: Fatura, has_withholding: bool) -> str:
    exempt = [s for s in fatura.satirlar if s.kdv_orani == 0]
    for satir in exempt:
        _exemption(satir)
    needs_istisna = any(
        s.istisna_kodu in ISTISNA_REASON_CODES and s.istisna_kodu != EXEMPTION_NO_TYPE_CHANGE for s in exempt
    )
    if has_withholding and needs_istisna:
        raise ValueError("TEVKIFAT and ISTISNA lines cannot be combined in one invoice")
    if has_withholding:
        return "TEVKIFAT"
    if needs_istisna:
        return "ISTISNA"
    return fatura.tip.value


def _profile_id(fatura: Fatura) -> str:
    if fatura.profil is Profil.E_ARSIV:
        return EARSIV_PROFILE_ID
    return fatura.senaryo.value


def _document_subtotals(
    fatura: Fatura, line_totals: list[LineTotals], totals: DocumentTotals
) -> list[tuple[Decimal, Decimal, Decimal, tuple[str, str] | None]]:
    rows: list[tuple[Decimal, Decimal, Decimal, tuple[str, str] | None]] = []
    for rate in sorted(totals.kdv_breakdown):
        base, tax = totals.kdv_breakdown[rate]
        if rate != 0:
            rows.append((rate, base, tax, None))
            continue
        groups: dict[tuple[str, str], Decimal] = {}
        for satir, lt in zip(fatura.satirlar, line_totals):
            exemption = _exemption(satir)
            if exemption is not None:
                groups[exemption] = groups.get(exemption, Decimal("0")) + lt.taxable
        for exemption, amount in groups.items():
            rows.append((rate, amount, Decimal("0"), exemption))
    return rows


def build_invoice_xml(fatura: Fatura) -> bytes:
    if fatura.tip is not FaturaTipi.SATIS:
        raise ValueError(ALIS_REJECTED_MESSAGE)
    if not fatura.satirlar:
        raise ValueError("invoice has no lines")
    currency = fatura.para_birimi
    if currency != TRY and fatura.kur is None:
        raise ValueError(f"{currency} faturasında kur zorunlu")
    line_totals = fatura.satir_toplamlari()
    totals = fatura.toplamlar()
    has_withholding = any(s.tevkifat is not None for s in fatura.satirlar)
    for satir in fatura.satirlar:
        _check_withholding(satir)
    type_code = _invoice_type(fatura, has_withholding)

    root = etree.Element(f"{{{NS_INVOICE}}}Invoice", nsmap=NSMAP)
    _cbc(root, "UBLVersionID", "2.1")
    _cbc(root, "CustomizationID", "TR1.2")
    _cbc(root, "ProfileID", _profile_id(fatura))
    _cbc(root, "ID", fatura.no)
    _cbc(root, "CopyIndicator", "false")
    _cbc(root, "UUID", fatura.uuid)
    _cbc(root, "IssueDate", fatura.tarih.isoformat())
    _cbc(root, "InvoiceTypeCode", type_code)
    for note in fatura.notlar:
        if note.strip():
            _cbc(root, "Note", note)
    _cbc(root, "DocumentCurrencyCode", currency)
    _cbc(root, "LineCountNumeric", str(len(fatura.satirlar)))
    _party(root, "AccountingSupplierParty", fatura.satici)
    _party(root, "AccountingCustomerParty", fatura.alici)

    if fatura.vade_tarihi is not None:
        means = _cac(root, "PaymentMeans")
        _cbc(means, "PaymentMeansCode", PAYMENT_MEANS_UNSPECIFIED)
        _cbc(means, "PaymentDueDate", fatura.vade_tarihi.isoformat())

    if currency != TRY:
        _pricing_exchange_rate(root, currency, fatura.kur)

    tax_total = _cac(root, "TaxTotal")
    _cbc(tax_total, "TaxAmount", format_amount(totals.kdv), currencyID=currency)
    for rate, base, tax, exemption in _document_subtotals(fatura, line_totals, totals):
        _tax_subtotal(tax_total, currency, base, tax, rate, "0015", "KDV", exemption)

    if has_withholding:
        wh = _cac(root, "WithholdingTaxTotal")
        _cbc(wh, "TaxAmount", format_amount(totals.withholding_kdv), currencyID=currency)
        for satir, lt in zip(fatura.satirlar, line_totals):
            if satir.tevkifat is not None:
                _tax_subtotal(
                    wh,
                    currency,
                    lt.kdv,
                    lt.withholding_kdv,
                    _withholding_percent(satir),
                    satir.tevkifat_kodu,
                    "KDV TEVKIFAT",
                )

    monetary = _cac(root, "LegalMonetaryTotal")
    _cbc(monetary, "LineExtensionAmount", format_amount(totals.taxable), currencyID=currency)
    _cbc(monetary, "TaxExclusiveAmount", format_amount(totals.taxable), currencyID=currency)
    _cbc(monetary, "TaxInclusiveAmount", format_amount(totals.taxable + totals.kdv), currencyID=currency)
    if totals.discount > 0:
        _cbc(monetary, "AllowanceTotalAmount", format_amount(totals.discount), currencyID=currency)
    _cbc(monetary, "PayableAmount", format_amount(totals.grand_total), currencyID=currency)

    for index, (satir, lt) in enumerate(zip(fatura.satirlar, line_totals), start=1):
        _invoice_line(root, index, satir, lt, currency)

    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", pretty_print=True)
