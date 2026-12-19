from __future__ import annotations

import io
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.domain.money import round_amount
from app.modules.fatura_belge.sayi_yazi import para_yazi
from app.modules.rapor.export import _register_fonts

PDF_MIME = "application/pdf"
RESMI_DEGIL_NOTU = (
    "Bu belge bilgi amaçlıdır; resmî e-Fatura/e-Arşiv görüntüsü entegratör tarafından üretilir."
)
FILIGRAN = {"taslak": "TASLAK", "iptal": "İPTAL"}
SAYFA_KENARI = 14 * mm


@dataclass(frozen=True)
class Taraf:
    unvan: str
    vergi_no: str | None
    vergi_dairesi: str | None
    adres: str | None
    iletisim: str | None


@dataclass(frozen=True)
class SatirBelge:
    sira: int
    aciklama: str
    notlar: tuple[str, ...]
    miktar: Decimal
    birim: str
    birim_fiyat: Decimal
    iskonto: Decimal
    kdv_orani: int
    matrah: Decimal
    kdv: Decimal
    tevkifat: Decimal
    stopaj: Decimal
    toplam: Decimal
    matrah_tl: Decimal | None = None
    kdv_tl: Decimal | None = None
    urun_ad: str | None = None


@dataclass(frozen=True)
class BelgeVeri:
    baslik: str
    no: str | None
    durum: str
    tarih: date
    vade_tarihi: date | None
    para_birimi: str
    satici: Taraf
    alici: Taraf
    satirlar: Sequence[SatirBelge]
    matrah: Decimal
    kdv: Decimal
    tevkifat: Decimal
    stopaj: Decimal
    genel_toplam: Decimal
    kur: Decimal | None = None
    kur_kaynagi: str | None = None
    kur_tarihi: date | None = None
    matrah_tl: Decimal | None = None
    kdv_tl: Decimal | None = None
    tevkifat_tl: Decimal | None = None
    stopaj_tl: Decimal | None = None
    genel_toplam_tl: Decimal | None = None
    ettn: str | None = None
    aciklama: str | None = None
    notlar: list[str] = field(default_factory=list)


def tr_sayi(deger: Decimal, ondalik: int = 2) -> str:
    kuantum = Decimal(1).scaleb(-ondalik)
    metin = f"{deger.quantize(kuantum):,.{ondalik}f}"
    return metin.replace(",", "X").replace(".", ",").replace("X", ".")


def _tutar(deger: Decimal | None) -> str:
    return "-" if deger is None else tr_sayi(round_amount(deger))


def _miktar(deger: Decimal) -> str:
    metin = tr_sayi(deger, 4).rstrip("0").rstrip(",")
    return metin


def _p(metin: str, stil: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(metin).replace("\n", "<br/>"), stil)


def _tarih(deger: date | None) -> str:
    return "-" if deger is None else deger.strftime("%d.%m.%Y")


def _vergi_etiketi(vergi_no: str | None) -> str:
    if vergi_no is None:
        return "VKN/TCKN"
    return "TCKN" if len(vergi_no) == 11 else "VKN"


def _oran_dokumu(satirlar: Sequence[SatirBelge]) -> list[tuple[int, Decimal, Decimal, Decimal | None, Decimal | None]]:
    gruplar: dict[int, list[Decimal]] = {}
    for satir in satirlar:
        bucket = gruplar.setdefault(satir.kdv_orani, [Decimal(0), Decimal(0), Decimal(0), Decimal(0)])
        bucket[0] += satir.matrah
        bucket[1] += satir.kdv
        bucket[2] += satir.matrah_tl or Decimal(0)
        bucket[3] += satir.kdv_tl or Decimal(0)
    dokum = []
    for oran in sorted(gruplar):
        matrah, kdv, matrah_tl, kdv_tl = gruplar[oran]
        dolu = any(s.matrah_tl is not None for s in satirlar if s.kdv_orani == oran)
        dokum.append((oran, matrah, kdv, matrah_tl if dolu else None, kdv_tl if dolu else None))
    return dokum


def _stiller() -> dict[str, ParagraphStyle]:
    regular, bold = _register_fonts()
    base = getSampleStyleSheet()
    return {
        "baslik": ParagraphStyle("baslik", parent=base["Title"], fontName=bold, fontSize=16, leading=20, alignment=2),
        "firma": ParagraphStyle("firma", parent=base["Normal"], fontName=bold, fontSize=11, leading=14),
        "govde": ParagraphStyle("govde", parent=base["Normal"], fontName=regular, fontSize=8.5, leading=11),
        "kucuk": ParagraphStyle("kucuk", parent=base["Normal"], fontName=regular, fontSize=7, leading=9, textColor=colors.HexColor("#444444")),
        "hucre_sag": ParagraphStyle("hucre_sag", parent=base["Normal"], fontName=regular, fontSize=7.5, leading=9),
        "bolum": ParagraphStyle("bolum", parent=base["Normal"], fontName=bold, fontSize=9.5, leading=12, spaceBefore=6, spaceAfter=3),
        "yazi": ParagraphStyle("yazi", parent=base["Normal"], fontName=bold, fontSize=9, leading=12),
    }


def _kur_satiri(belge: BelgeVeri) -> str | None:
    if belge.kur is None:
        return None
    parca = f"Kur: 1 {belge.para_birimi} = {tr_sayi(belge.kur, 6)} TL"
    if belge.kur_kaynagi:
        parca += f" ({belge.kur_kaynagi})"
    if belge.kur_tarihi:
        parca += f", {_tarih(belge.kur_tarihi)}"
    return parca


def _taraf_tablosu(belge: BelgeVeri, stil: dict[str, ParagraphStyle], genislik: float) -> Table:
    def blok(baslik: str, taraf: Taraf) -> list[Paragraph]:
        satirlar = [_p(baslik, stil["bolum"]), _p(taraf.unvan, stil["firma"])]
        if taraf.vergi_no:
            satirlar.append(_p(f"{_vergi_etiketi(taraf.vergi_no)}: {taraf.vergi_no}", stil["govde"]))
        if taraf.vergi_dairesi:
            satirlar.append(_p(f"Vergi dairesi: {taraf.vergi_dairesi}", stil["govde"]))
        if taraf.adres:
            satirlar.append(_p(taraf.adres, stil["govde"]))
        if taraf.iletisim:
            satirlar.append(_p(taraf.iletisim, stil["govde"]))
        return satirlar

    sol = blok("Satıcı", belge.satici)
    sag = blok("Alıcı", belge.alici)
    tablo = Table([[sol, sag]], colWidths=[genislik / 2, genislik / 2])
    tablo.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#999999")),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#999999")),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return tablo


def _kalemler_tablosu(belge: BelgeVeri, stil: dict[str, ParagraphStyle], genislik: float) -> Table:
    basliklar = ["#", "Ad / Açıklama", "Miktar", "Birim", "Birim Fiyat", "İskonto", "KDV %", "Matrah", "KDV", "Toplam"]
    oranlar = [18, 116, 44, 34, 58, 48, 34, 62, 52, 66]
    olcek = genislik / sum(oranlar)
    veri: list[list[object]] = [[_p(b, stil["hucre_sag"]) for b in basliklar]]
    for satir in belge.satirlar:
        ad = [_p(satir.aciklama or satir.urun_ad or "-", stil["hucre_sag"])]
        for not_ in satir.notlar:
            ad.append(_p(not_, stil["kucuk"]))
        veri.append(
            [
                str(satir.sira + 1),
                ad,
                _miktar(satir.miktar),
                satir.birim,
                tr_sayi(satir.birim_fiyat, 4),
                _tutar(satir.iskonto),
                str(satir.kdv_orani),
                _tutar(satir.matrah),
                _tutar(satir.kdv),
                _tutar(satir.toplam),
            ]
        )
    tablo = Table(veri, colWidths=[w * olcek for w in oranlar], repeatRows=1)
    stiller: list[tuple] = [
        ("FONTNAME", (0, 0), (-1, -1), _register_fonts()[0]),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8e8e8")),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#999999")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]
    for ci in (2, 4, 5, 7, 8, 9):
        stiller.append(("ALIGN", (ci, 0), (ci, -1), "RIGHT"))
    tablo.setStyle(TableStyle(stiller))
    return tablo


def _kdv_dokumu_tablosu(belge: BelgeVeri, stil: dict[str, ParagraphStyle], genislik: float) -> Table:
    doviz = belge.para_birimi != "TRY" and belge.kur is not None
    basliklar = ["KDV Oranı", "Matrah", "KDV"]
    if doviz:
        basliklar += ["Matrah (TL)", "KDV (TL)"]
    veri: list[list[object]] = [[_p(b, stil["hucre_sag"]) for b in basliklar]]
    for oran, matrah, kdv, matrah_tl, kdv_tl in _oran_dokumu(belge.satirlar):
        satir: list[object] = [f"%{oran}", _tutar(matrah), _tutar(kdv)]
        if doviz:
            satir += [_tutar(matrah_tl), _tutar(kdv_tl)]
        veri.append(satir)
    oranlar = [0.2, 0.27, 0.27] if not doviz else [0.16, 0.21, 0.21, 0.21, 0.21]
    tablo = Table(veri, colWidths=[genislik * o for o in oranlar])
    stiller: list[tuple] = [
        ("FONTNAME", (0, 0), (-1, -1), _register_fonts()[0]),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8e8e8")),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#999999")),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
    ]
    tablo.setStyle(TableStyle(stiller))
    return tablo


def _toplam_satirlari(belge: BelgeVeri, stil: dict[str, ParagraphStyle]) -> list[list[object]]:
    para = belge.para_birimi
    satirlar: list[list[object]] = [
        [_p("Matrah", stil["govde"]), f"{_tutar(belge.matrah)} {para}"],
        [_p("KDV", stil["govde"]), f"{_tutar(belge.kdv)} {para}"],
    ]
    if belge.tevkifat:
        satirlar.append([_p("KDV Tevkifatı", stil["govde"]), f"-{_tutar(belge.tevkifat)} {para}"])
    if belge.stopaj:
        satirlar.append([_p("Stopaj", stil["govde"]), f"-{_tutar(belge.stopaj)} {para}"])
    etiket = "Net Ödenecek" if belge.stopaj else "Genel Toplam"
    satirlar.append([_p(etiket, stil["yazi"]), f"{_tutar(belge.genel_toplam)} {para}"])
    if belge.genel_toplam_tl is not None and para != "TRY":
        satirlar.append([_p("Matrah (TL)", stil["govde"]), _tutar(belge.matrah_tl)])
        satirlar.append([_p("KDV (TL)", stil["govde"]), _tutar(belge.kdv_tl)])
        if belge.tevkifat_tl:
            satirlar.append([_p("KDV Tevkifatı (TL)", stil["govde"]), f"-{_tutar(belge.tevkifat_tl)}"])
        if belge.stopaj_tl:
            satirlar.append([_p("Stopaj (TL)", stil["govde"]), f"-{_tutar(belge.stopaj_tl)}"])
        satirlar.append([_p("Genel Toplam (TL)", stil["yazi"]), _tutar(belge.genel_toplam_tl)])
    return satirlar


def _toplam_tablosu(belge: BelgeVeri, stil: dict[str, ParagraphStyle], genislik: float) -> Table:
    satirlar = _toplam_satirlari(belge, stil)
    tablo = Table(satirlar, colWidths=[genislik * 0.35, genislik * 0.35])
    tablo.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, -1), _register_fonts()[0]),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("LINEABOVE", (0, -1), (-1, -1), 0.5, colors.black),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    return tablo


def _sayfa_cizimi(belge: BelgeVeri, stil: dict[str, ParagraphStyle]):
    filigran = FILIGRAN.get(belge.durum)

    def ciz(canvas: Canvas, doc: SimpleDocTemplate) -> None:
        regular, bold = _register_fonts()
        genislik, yukseklik = A4
        canvas.saveState()
        if filigran:
            canvas.setFillColor(colors.Color(0.82, 0.82, 0.82))
            canvas.translate(genislik / 2, yukseklik / 2)
            canvas.rotate(45)
            canvas.setFont(bold, 110)
            canvas.drawCentredString(0, 0, filigran)
            canvas.restoreState()
            canvas.saveState()
        canvas.setFont(regular, 7)
        canvas.setFillColor(colors.HexColor("#444444"))
        canvas.drawString(SAYFA_KENARI, 9 * mm, RESMI_DEGIL_NOTU)
        canvas.drawRightString(genislik - SAYFA_KENARI, 9 * mm, f"Sayfa {doc.page}")
        canvas.restoreState()

    return ciz


def build_fatura_pdf(belge: BelgeVeri) -> bytes:
    regular, bold = _register_fonts()
    stil = _stiller()
    genislik = A4[0] - 2 * SAYFA_KENARI
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=SAYFA_KENARI,
        rightMargin=SAYFA_KENARI,
        topMargin=14 * mm,
        bottomMargin=16 * mm,
        title=f"{belge.baslik} {belge.no or 'Taslak'}",
        author=belge.satici.unvan,
    )
    ust = [
        [
            [
                _p(belge.satici.unvan, stil["firma"]),
                _p(belge.satici.adres or "", stil["govde"]),
                _p(belge.satici.iletisim or "", stil["govde"]),
            ],
            [
                _p(belge.baslik, stil["baslik"]),
                _p(f"No: {belge.no or 'Taslak'}", stil["govde"]),
                _p(f"Tarih: {_tarih(belge.tarih)}", stil["govde"]),
                _p(f"Vade: {_tarih(belge.vade_tarihi)}", stil["govde"]),
                _p(f"ETTN: {belge.ettn}" if belge.ettn else "", stil["kucuk"]),
            ],
        ]
    ]
    ust_tablo = Table(ust, colWidths=[genislik * 0.55, genislik * 0.45])
    ust_tablo.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))

    hikaye: list[object] = [ust_tablo, Spacer(1, 8), _taraf_tablosu(belge, stil, genislik), Spacer(1, 8)]
    hikaye.append(_p("Kalemler", stil["bolum"]))
    hikaye.append(_kalemler_tablosu(belge, stil, genislik))
    hikaye.append(Spacer(1, 8))
    hikaye.append(_p("KDV Dökümü", stil["bolum"]))
    hikaye.append(_kdv_dokumu_tablosu(belge, stil, genislik))
    hikaye.append(Spacer(1, 8))
    kur = _kur_satiri(belge)
    if kur:
        hikaye.append(_p(kur, stil["govde"]))
        hikaye.append(Spacer(1, 4))
    hikaye.append(_toplam_tablosu(belge, stil, genislik))
    hikaye.append(Spacer(1, 6))
    if belge.para_birimi == "TRY":
        hikaye.append(_p(f"Yalnız: {para_yazi(belge.genel_toplam)}", stil["yazi"]))
    elif belge.genel_toplam_tl is not None:
        hikaye.append(_p(f"Yalnız: {para_yazi(belge.genel_toplam_tl)}", stil["yazi"]))
    if belge.aciklama or belge.notlar:
        hikaye.append(_p("Notlar", stil["bolum"]))
        for metin in ([belge.aciklama] if belge.aciklama else []) + belge.notlar:
            hikaye.append(_p(metin, stil["govde"]))

    ciz = _sayfa_cizimi(belge, stil)
    doc.build(hikaye, onFirstPage=ciz, onLaterPages=ciz)
    return buf.getvalue()
