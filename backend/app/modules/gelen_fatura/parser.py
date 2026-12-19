from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from fractions import Fraction

from lxml import etree

from app.domain.ubl_tr import NS_CAC, NS_CBC, NS_INVOICE
from app.modules.gelen_fatura.arsiv import MAX_DOSYA_BAYT
from app.modules.gelen_fatura.errors import GelenFaturaHata

NS = {"i": NS_INVOICE, "cac": NS_CAC, "cbc": NS_CBC}
KDV_ORANLARI = frozenset({0, 1, 10, 20})
TRY = "TRY"
KUR_KUANTUM = Decimal("0.000001")
DTD_IMZASI = b"<!DOCTYPE"
MAX_SATIR = 500


@dataclass(frozen=True)
class GelenTaraf:
    vkn: str
    unvan: str
    vergi_dairesi: str | None
    adres: str | None
    ilce: str | None
    il: str | None


@dataclass(frozen=True)
class GelenSatir:
    sira: int
    ad: str
    satici_kodu: str | None
    miktar: Decimal
    birim_kodu: str
    birim_fiyat: Decimal
    iskonto_tutar: Decimal | None
    kdv_orani: int
    istisna_kodu: str | None
    istisna_sebebi: str | None
    tevkifat_kodu: str | None
    tevkifat: tuple[int, int] | None


@dataclass(frozen=True)
class GelenVeri:
    ettn: str
    fatura_no: str
    tarih: date
    profil: str
    tip: str
    para_birimi: str
    kur: Decimal | None
    satici: GelenTaraf
    satirlar: list[GelenSatir]
    matrah: Decimal
    kdv_toplam: Decimal
    tevkifat_toplam: Decimal
    odenecek: Decimal
    uyarilar: list[str] = field(default_factory=list)


def _hata(mesaj: str) -> GelenFaturaHata:
    return GelenFaturaHata(422, mesaj)


def _metin(dugum: etree._Element, yol: str) -> str | None:
    sonuc = dugum.xpath(yol, namespaces=NS)
    if not sonuc:
        return None
    ilk = sonuc[0]
    deger = ilk if isinstance(ilk, str) else ilk.text
    if deger is None or not deger.strip():
        return None
    return deger.strip()


def _zorunlu(dugum: etree._Element, yol: str, alan: str) -> str:
    deger = _metin(dugum, yol)
    if deger is None:
        raise _hata(f"{alan} eksik")
    return deger


def _sayi(deger: str, alan: str) -> Decimal:
    try:
        sayi = Decimal(deger)
    except (InvalidOperation, TypeError):
        raise _hata(f"{alan} sayısal değil: {deger!r}")
    if not sayi.is_finite():
        raise _hata(f"{alan} geçersiz")
    return sayi


def _yuzde(alttoplam: etree._Element) -> Decimal | None:
    sonuc = alttoplam.xpath("cac:TaxCategory/cbc:Percent | cbc:Percent", namespaces=NS)
    if not sonuc:
        return None
    return _sayi(sonuc[0].text.strip(), "Yüzde")


def _kur_hesapla(root: etree._Element, para: str) -> Decimal | None:
    if para == TRY:
        return None
    for kur in root.xpath("cac:PricingExchangeRate", namespaces=NS):
        kaynak = _metin(kur, "cbc:SourceCurrencyCode")
        hedef = _metin(kur, "cbc:TargetCurrencyCode")
        deger = _metin(kur, "cbc:CalculationRate")
        if kaynak == para and hedef == TRY and deger is not None:
            oran = _sayi(deger, "Kur").quantize(KUR_KUANTUM, rounding=ROUND_HALF_UP)
            if oran <= 0:
                raise _hata("Kur sıfır veya negatif olamaz")
            return oran
    return None


def _satici(root: etree._Element) -> GelenTaraf:
    parti = root.xpath("cac:AccountingSupplierParty/cac:Party", namespaces=NS)
    if not parti:
        raise _hata("Satıcı bilgisi eksik")
    parti = parti[0]
    kimlikler = parti.xpath(
        "cac:PartyIdentification/cbc:ID[@schemeID='VKN' or @schemeID='TCKN']", namespaces=NS
    )
    if len(kimlikler) != 1:
        raise _hata("Satıcı VKN/TCKN bilgisi tek ve geçerli olmalı")
    vkn = (kimlikler[0].text or "").strip()
    if not vkn.isdigit() or len(vkn) not in (10, 11):
        raise _hata("Satıcı VKN/TCKN 10 veya 11 haneli olmalı")
    unvan = _metin(parti, "cac:PartyName/cbc:Name") or _metin(
        parti, "cac:PartyLegalEntity/cbc:RegistrationName"
    )
    if unvan is None:
        ad = _metin(parti, "cac:Person/cbc:FirstName")
        soyad = _metin(parti, "cac:Person/cbc:FamilyName")
        if ad and soyad:
            unvan = f"{ad} {soyad}"
    if unvan is None:
        raise _hata("Satıcı unvanı eksik")
    return GelenTaraf(
        vkn=vkn,
        unvan=unvan,
        vergi_dairesi=_metin(parti, "cac:PartyTaxScheme/cac:TaxScheme/cbc:Name"),
        adres=_metin(parti, "cac:PostalAddress/cbc:StreetName"),
        ilce=_metin(parti, "cac:PostalAddress/cbc:CitySubdivisionName"),
        il=_metin(parti, "cac:PostalAddress/cbc:CityName"),
    )


def _iskonto(satir: etree._Element) -> Decimal | None:
    toplam = Decimal("0")
    for indirim in satir.xpath("cac:AllowanceCharge", namespaces=NS):
        if _metin(indirim, "cbc:ChargeIndicator") != "false":
            raise _hata("Satır bazında ek ücret (ChargeIndicator=true) desteklenmiyor")
        tutar = _metin(indirim, "cbc:Amount")
        if tutar is not None:
            toplam += _sayi(tutar, "İskonto")
    return toplam if toplam > 0 else None


def _satir(satir: etree._Element, sira: int) -> GelenSatir:
    ad = _metin(satir, "cac:Item/cbc:Name") or f"Kalem {sira}"
    miktar_el = satir.xpath("cbc:InvoicedQuantity", namespaces=NS)
    if not miktar_el:
        raise _hata(f"Satır {sira}: miktar eksik")
    birim = miktar_el[0].get("unitCode")
    if not birim:
        raise _hata(f"Satır {sira}: birim kodu eksik")
    miktar = _sayi(miktar_el[0].text or "", f"Satır {sira} miktar")
    birim_fiyat = _sayi(_zorunlu(satir, "cac:Price/cbc:PriceAmount", f"Satır {sira} birim fiyat"), "Birim fiyat")

    alt_toplamlar = satir.xpath("cac:TaxTotal/cac:TaxSubtotal", namespaces=NS)
    if not alt_toplamlar:
        raise _hata(f"Satır {sira}: KDV bilgisi eksik")
    oran = _yuzde(alt_toplamlar[0])
    if oran is None or oran != oran.to_integral_value() or int(oran) not in KDV_ORANLARI:
        raise _hata(f"Satır {sira}: desteklenmeyen KDV oranı {oran}")
    kdv = int(oran)
    istisna_kodu = _metin(alt_toplamlar[0], "cac:TaxCategory/cbc:TaxExemptionReasonCode") if kdv == 0 else None
    istisna_sebebi = _metin(alt_toplamlar[0], "cac:TaxCategory/cbc:TaxExemptionReason") if kdv == 0 else None

    tevkifat_kodu: str | None = None
    tevkifat: tuple[int, int] | None = None
    tevkifat_alt = satir.xpath("cac:WithholdingTaxTotal/cac:TaxSubtotal", namespaces=NS)
    if tevkifat_alt:
        yuzde = _yuzde(tevkifat_alt[0])
        if yuzde is None:
            raise _hata(f"Satır {sira}: tevkifat oranı eksik")
        kesir = Fraction(str(yuzde)) / 100
        tevkifat = (kesir.numerator, kesir.denominator)
        tevkifat_kodu = _metin(tevkifat_alt[0], "cac:TaxCategory/cac:TaxScheme/cbc:TaxTypeCode")

    return GelenSatir(
        sira=sira,
        ad=ad[:255],
        satici_kodu=_metin(satir, "cac:Item/cac:SellersItemIdentification/cbc:ID"),
        miktar=miktar,
        birim_kodu=birim,
        birim_fiyat=birim_fiyat,
        iskonto_tutar=_iskonto(satir),
        kdv_orani=kdv,
        istisna_kodu=istisna_kodu,
        istisna_sebebi=istisna_sebebi[:255] if istisna_sebebi else None,
        tevkifat_kodu=tevkifat_kodu,
        tevkifat=tevkifat,
    )


def parse_ubl(icerik: bytes) -> GelenVeri:
    if len(icerik) > MAX_DOSYA_BAYT:
        raise GelenFaturaHata(413, "Dosya boyutu en fazla 5 MB olabilir")
    if DTD_IMZASI in icerik.upper():
        raise _hata("DOCTYPE/DTD içeren XML kabul edilmez")
    parser = etree.XMLParser(
        resolve_entities=False,
        no_network=True,
        huge_tree=False,
        load_dtd=False,
        dtd_validation=False,
    )
    try:
        root = etree.fromstring(icerik, parser)
    except etree.LxmlError:
        raise _hata("XML ayrıştırılamadı")
    if root.getroottree().docinfo.doctype:
        raise _hata("DOCTYPE/DTD içeren XML kabul edilmez")
    if any(True for _ in root.iter(etree.Entity)):
        raise _hata("Varlık (entity) içeren XML kabul edilmez")
    if root.tag != f"{{{NS_INVOICE}}}Invoice":
        raise _hata("UBL-TR fatura değil (Invoice kökü bekleniyor)")

    ettn_ham = _zorunlu(root, "cbc:UUID", "ETTN")
    try:
        ettn = str(uuid.UUID(ettn_ham))
    except ValueError:
        raise _hata("ETTN geçerli bir UUID değil")
    try:
        tarih = date.fromisoformat(_zorunlu(root, "cbc:IssueDate", "Tarih"))
    except ValueError:
        raise _hata("Fatura tarihi geçersiz")
    para = _zorunlu(root, "cbc:DocumentCurrencyCode", "Para birimi").upper()
    if len(para) != 3 or not para.isalpha():
        raise _hata("Para birimi ISO 4217 üç harfli kod olmalı")

    satir_dugumleri = root.xpath("cac:InvoiceLine", namespaces=NS)
    if not satir_dugumleri:
        raise _hata("Fatura satırı yok")
    if len(satir_dugumleri) > MAX_SATIR:
        raise _hata(f"Fatura en fazla {MAX_SATIR} satır içerebilir")
    satirlar = [_satir(dugum, i) for i, dugum in enumerate(satir_dugumleri, start=1)]

    toplam = root.xpath("cac:LegalMonetaryTotal", namespaces=NS)
    if not toplam:
        raise _hata("Parasal toplamlar (LegalMonetaryTotal) eksik")
    toplam = toplam[0]
    odenecek = _sayi(_zorunlu(toplam, "cbc:PayableAmount", "Ödenecek tutar"), "Ödenecek tutar")
    matrah = _sayi(_zorunlu(toplam, "cbc:LineExtensionAmount", "Mal/hizmet toplamı"), "Mal/hizmet toplamı")
    kdv_ham = _metin(root, "cac:TaxTotal/cbc:TaxAmount")
    kdv_toplam = _sayi(kdv_ham, "KDV toplamı") if kdv_ham is not None else Decimal("0")
    tevkifat_ham = _metin(root, "cac:WithholdingTaxTotal/cbc:TaxAmount")
    tevkifat_toplam = _sayi(tevkifat_ham, "Tevkifat toplamı") if tevkifat_ham is not None else Decimal("0")

    uyarilar: list[str] = []
    belge_iskonto = _metin(toplam, "cbc:AllowanceTotalAmount")
    if belge_iskonto is not None and _sayi(belge_iskonto, "Belge iskontosu") > 0:
        uyarilar.append("Belge geneli iskonto var; taslakta satır bazında karşılanmadığı için mutabakat farkı oluşabilir")
    if root.xpath("cac:AllowanceCharge", namespaces=NS):
        uyarilar.append("Belge geneli indirim/ek ücret satırları taslağa aktarılmaz")
    tip = _zorunlu(root, "cbc:InvoiceTypeCode", "Fatura tipi")
    if tip == "IADE":
        uyarilar.append("İade faturası: taslağın yönünü ve tutarlarını kontrol edin")

    return GelenVeri(
        ettn=ettn,
        fatura_no=_zorunlu(root, "cbc:ID", "Fatura no")[:64],
        tarih=tarih,
        profil=(_metin(root, "cbc:ProfileID") or "")[:32],
        tip=tip[:32],
        para_birimi=para,
        kur=_kur_hesapla(root, para),
        satici=_satici(root),
        satirlar=satirlar,
        matrah=matrah,
        kdv_toplam=kdv_toplam,
        tevkifat_toplam=tevkifat_toplam,
        odenecek=odenecek,
        uyarilar=uyarilar,
    )
