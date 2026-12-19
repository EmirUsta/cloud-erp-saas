from __future__ import annotations

import random
import uuid
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from fractions import Fraction
from types import SimpleNamespace
from typing import Any

import pytest

from app.domain.invoice import tl_tutarlari
from app.domain.money import round_amount, round_unit_price
from app.domain.tax import DiscountType, LineInput, compute_document, compute_line
from app.modules.perakende.schemas import FisIstek, SatirIstek
from app.modules.perakende.service import _satir_hesaplari
from tests.gercekci.degismezler import Veritabani, assert_tutarli

VAKA = 500
ORANLAR = (Decimal("0"), Decimal("1"), Decimal("10"), Decimal("20"))
TEVKIFAT_KODLARI = tuple((pay, 10) for pay in range(1, 11))
SIFIR = Decimal("0")
IKI = Decimal("0.01")


@dataclass(frozen=True)
class _Ref:
    brut: Decimal
    isk: Decimal
    matrah: Decimal
    kdv: Decimal
    tevkif: Decimal
    odenecek_kdv: Decimal
    toplam: Decimal


def _yuvarla(deger: Fraction, basamak: int = 2) -> Decimal:
    if deger < 0:
        raise ValueError("referans yalnız negatif olmayan değerler için")
    ara = deger * 10**basamak + Fraction(1, 2)
    tam = ara.numerator // ara.denominator
    return Decimal(tam).scaleb(-basamak).quantize(Decimal(1).scaleb(-basamak))


def _kurus_mu(deger: Decimal) -> bool:
    return deger == deger.quantize(IKI)


def _kurus_siniri(deger: Fraction) -> bool:
    ara = deger * 100
    return ara - (ara.numerator // ara.denominator) == Fraction(1, 2)


def _kontrol(tohum: int, vaka: Any, girdi: Any, karsilastirmalar: list[tuple[str, Any, Any]]) -> None:
    for ad, beklenen, gozlenen in karsilastirmalar:
        assert beklenen == gozlenen, (
            f"[tohum={tohum} vaka={vaka}] {ad}: beklenen {beklenen!r}, gözlenen {gozlenen!r} | girdi={girdi!r}"
        )


def _satir_ref(
    miktar: Decimal,
    fiyat: Decimal,
    oran: Decimal,
    tip: DiscountType,
    isk: Decimal,
    tevkifat: tuple[int, int] | None,
) -> _Ref:
    birim = _yuvarla(Fraction(fiyat), 4)
    brut = _yuvarla(Fraction(miktar) * Fraction(birim))
    if tip is DiscountType.PERCENT:
        iskonto = _yuvarla(Fraction(brut) * Fraction(isk) / 100)
    elif tip is DiscountType.AMOUNT:
        iskonto = _yuvarla(Fraction(isk))
    else:
        iskonto = SIFIR
    matrah = brut - iskonto
    kdv = _yuvarla(Fraction(matrah) * Fraction(oran) / 100)
    tev = SIFIR
    if tevkifat is not None:
        pay, payda = tevkifat
        tev = _yuvarla(Fraction(kdv) * pay / payda)
    odenecek = kdv - tev
    return _Ref(brut, iskonto, matrah, kdv, tev, odenecek, matrah + odenecek)


def _miktar(r: random.Random) -> Decimal:
    secim = r.random()
    if secim < 0.4:
        return Decimal(r.randint(1, 60))
    if secim < 0.7:
        return Decimal(r.randint(1, 1999)) / Decimal(4)
    return Decimal(r.randint(1, 999999)) / Decimal(10000)


def _fiyat(r: random.Random) -> Decimal:
    secim = r.random()
    if secim < 0.5:
        return Decimal(r.randint(1, 99999)) / Decimal(100)
    if secim < 0.8:
        return Decimal(r.randint(1, 999999)) / Decimal(10000)
    return Decimal(r.randint(1, 500)) / Decimal(100)


def _iskonto(r: random.Random, brut: Decimal) -> tuple[DiscountType, Decimal]:
    secim = r.random()
    if secim < 0.6:
        return DiscountType.NONE, SIFIR
    if secim < 0.75:
        return DiscountType.PERCENT, Decimal(r.randint(0, 10000)) / Decimal(100)
    if secim < 0.85:
        return DiscountType.PERCENT, Decimal("100")
    return DiscountType.AMOUNT, Decimal(r.randint(0, int(brut * 100))) / Decimal(100)


def test_satir_matrah_kdv_toplam_500_vaka() -> None:
    tohum = 101
    r = random.Random(tohum)
    sinir_vakalari = 0
    for vaka in range(VAKA):
        miktar, fiyat, oran = _miktar(r), _fiyat(r), r.choice(ORANLAR)
        if vaka % 5 == 0:
            oran = Decimal("10")
            miktar = Decimal(r.randint(1, 60))
            fiyat = Decimal(10 * r.randint(0, 99999) + 5) / Decimal(100)
        brut_ref = _satir_ref(miktar, fiyat, oran, DiscountType.NONE, SIFIR, None).brut
        tip, isk = _iskonto(r, brut_ref)
        girdi = LineInput(
            quantity=miktar,
            unit_price=fiyat,
            kdv_rate=oran,
            discount_type=tip,
            discount_value=isk,
        )
        ref = _satir_ref(miktar, fiyat, oran, tip, isk, None)
        t = compute_line(girdi)
        if _kurus_siniri(Fraction(ref.matrah) * Fraction(oran) / 100):
            sinir_vakalari += 1
        _kontrol(
            tohum,
            vaka,
            girdi,
            [
                ("brüt tutar", ref.brut, t.gross),
                ("iskonto", ref.isk, t.discount),
                ("matrah", ref.matrah, t.taxable),
                ("KDV", ref.kdv, t.kdv),
                ("toplam = matrah + KDV", ref.matrah + ref.kdv, t.total),
                ("tutarlar negatif değil", True, min(t.gross, t.discount, t.taxable, t.kdv, t.total) >= 0),
                (
                    "tutarlar 2 ondalık",
                    True,
                    all(_kurus_mu(x) for x in (t.gross, t.discount, t.taxable, t.kdv, t.total)),
                ),
            ],
        )
        if tip is DiscountType.PERCENT and isk == 100:
            _kontrol(tohum, vaka, girdi, [("%100 iskontoda matrah sıfır", SIFIR, t.taxable)])
    _kontrol(tohum, "özet", "yuvarlama sınırı sayımı", [("KDV kuruş sınırı vaka sayısı >= 20", True, sinir_vakalari >= 20)])


def test_belge_toplamlari_500_vaka() -> None:
    tohum = 202
    r = random.Random(tohum)
    for vaka in range(VAKA):
        girdiler: list[LineInput] = []
        refler: list[_Ref] = []
        for _ in range(r.randint(1, 12)):
            miktar, fiyat, oran = _miktar(r), _fiyat(r), r.choice(ORANLAR)
            brut = _satir_ref(miktar, fiyat, oran, DiscountType.NONE, SIFIR, None).brut
            tip, isk = _iskonto(r, brut)
            tevk = r.choice(TEVKIFAT_KODLARI) if r.random() < 0.2 else None
            girdiler.append(
                LineInput(
                    quantity=miktar,
                    unit_price=fiyat,
                    kdv_rate=oran,
                    discount_type=tip,
                    discount_value=isk,
                    withholding=tevk,
                )
            )
            refler.append(_satir_ref(miktar, fiyat, oran, tip, isk, tevk))
        satirlar = [compute_line(g) for g in girdiler]
        belge = compute_document(satirlar)

        kirilim: dict[Decimal, tuple[Decimal, Decimal]] = {}
        for g, ref in zip(girdiler, refler):
            baz, vergi = kirilim.get(g.kdv_rate, (SIFIR, SIFIR))
            kirilim[g.kdv_rate] = (baz + ref.matrah, vergi + ref.kdv)

        _kontrol(
            tohum,
            vaka,
            girdiler,
            [
                ("brüt toplam", sum((x.brut for x in refler), SIFIR), belge.gross),
                ("iskonto toplam", sum((x.isk for x in refler), SIFIR), belge.discount),
                ("matrah toplam", sum((x.matrah for x in refler), SIFIR), belge.taxable),
                ("KDV toplam", sum((x.kdv for x in refler), SIFIR), belge.kdv),
                ("tevkifat toplam", sum((x.tevkif for x in refler), SIFIR), belge.withholding_kdv),
                ("ödenecek KDV = KDV - tevkifat", belge.kdv - belge.withholding_kdv, belge.payable_kdv),
                ("genel toplam = Σ satır toplamı", sum((x.toplam for x in refler), SIFIR), belge.grand_total),
                (
                    "genel toplam = matrah + ödenecek KDV",
                    belge.taxable + belge.kdv - belge.withholding_kdv,
                    belge.grand_total,
                ),
                ("KDV oran kırılımı", kirilim, belge.kdv_breakdown),
                (
                    "kırılım KDV toplamı = KDV toplamı",
                    belge.kdv,
                    sum((v[1] for v in belge.kdv_breakdown.values()), SIFIR),
                ),
            ],
        )


def test_tevkifat_tum_kodlar_500_vaka() -> None:
    tohum = 303
    r = random.Random(tohum)
    for vaka in range(VAKA):
        pay, payda = TEVKIFAT_KODLARI[vaka % len(TEVKIFAT_KODLARI)]
        miktar, fiyat, oran = _miktar(r), _fiyat(r), r.choice(ORANLAR)
        brut = _satir_ref(miktar, fiyat, oran, DiscountType.NONE, SIFIR, None).brut
        tip, isk = _iskonto(r, brut)
        girdi = LineInput(
            quantity=miktar,
            unit_price=fiyat,
            kdv_rate=oran,
            discount_type=tip,
            discount_value=isk,
            withholding=(pay, payda),
        )
        ref = _satir_ref(miktar, fiyat, oran, tip, isk, (pay, payda))
        t = compute_line(girdi)
        _kontrol(
            tohum,
            vaka,
            girdi,
            [
                (f"tevkifat {pay}/{payda}", ref.tevkif, t.withholding_kdv),
                ("ödenecek KDV = KDV - tevkifat", ref.kdv - ref.tevkif, t.payable_kdv),
                ("ödenecek toplam = matrah + KDV - tevkifat", ref.matrah + ref.kdv - ref.tevkif, t.total),
                ("tevkifat sıfır ile KDV arasında", True, SIFIR <= t.withholding_kdv <= t.kdv),
            ],
        )
    for gecersiz in ((11, 10), (-1, 10), (1, 0)):
        girdi = LineInput(
            quantity=Decimal("1"),
            unit_price=Decimal("100"),
            kdv_rate=Decimal("20"),
            withholding=gecersiz,
        )
        with pytest.raises(ValueError, match="invalid withholding ratio"):
            compute_line(girdi)


def test_doviz_tl_karsiliklari_500_vaka() -> None:
    tohum = 404
    r = random.Random(tohum)
    for vaka in range(VAKA):
        dp = r.choice((4, 5, 6))
        kur = Decimal(r.randint(10 * 10**dp, 60 * 10**dp)) / Decimal(10**dp)
        satir_genel_toplam = SIFIR
        baslik_matrah = baslik_kdv = baslik_tev = SIFIR
        for _ in range(r.randint(1, 5)):
            miktar, fiyat, oran = _miktar(r), _fiyat(r), r.choice(ORANLAR)
            tevk = r.choice(TEVKIFAT_KODLARI) if r.random() < 0.25 else None
            brut = _satir_ref(miktar, fiyat, oran, DiscountType.NONE, SIFIR, None).brut
            tip, isk = _iskonto(r, brut)
            girdi = (kur, miktar, fiyat, oran, tip, isk, tevk)
            fx = compute_line(
                LineInput(
                    quantity=miktar,
                    unit_price=fiyat,
                    kdv_rate=oran,
                    discount_type=tip,
                    discount_value=isk,
                    withholding=tevk,
                )
            )
            ref = _satir_ref(miktar, fiyat, oran, tip, isk, tevk)
            tl_matrah = _yuvarla(Fraction(ref.matrah) * Fraction(kur))
            tl_kdv = _yuvarla(Fraction(tl_matrah) * Fraction(oran) / 100)
            tl_tev = SIFIR if tevk is None else _yuvarla(Fraction(tl_kdv) * tevk[0] / tevk[1])
            tl = tl_tutarlari(fx.taxable, oran, tevk, kur)
            _kontrol(
                tohum,
                vaka,
                girdi,
                [
                    ("FX matrah", ref.matrah, fx.taxable),
                    ("TL matrah = round(matrah × kur)", tl_matrah, tl.matrah),
                    ("TL KDV", tl_kdv, tl.kdv),
                    ("TL tevkifat", tl_tev, tl.tevkifat),
                ],
            )
            satir_genel_toplam += tl.matrah + tl.kdv - tl.tevkifat
            baslik_matrah += tl.matrah
            baslik_kdv += tl.kdv
            baslik_tev += tl.tevkifat
        _kontrol(
            tohum,
            vaka,
            kur,
            [
                ("başlık genel toplam = Σ satır toplamı", satir_genel_toplam, baslik_matrah + baslik_kdv - baslik_tev),
            ],
        )


def test_perakende_kdv_dahil_500_vaka() -> None:
    tohum = 505
    r = random.Random(tohum)
    for vaka in range(VAKA):
        oran = r.choice((0, 1, 10, 20))
        miktar = _miktar(r)
        fiyat = _fiyat(r)
        urun_id = uuid.UUID(int=r.getrandbits(128))
        urun = SimpleNamespace(aktif=True, ad="Test ürünü", kdv_orani=oran, satis_fiyati=Decimal("1"))
        veri = FisIstek(
            istemci_id=uuid.UUID(int=r.getrandbits(128)),
            depo_id=uuid.UUID(int=r.getrandbits(128)),
            satirlar=[SatirIstek(urun_id=urun_id, miktar=miktar, birim_fiyat_kdv_dahil=fiyat)],
        )
        sonuc = _satir_hesaplari(veri, {urun_id: urun})[0]
        tutar_ref = _yuvarla(Fraction(miktar) * Fraction(fiyat))
        matrah_ref = _yuvarla(Fraction(tutar_ref) * 100 / (100 + oran))
        kdv_ref = tutar_ref - matrah_ref
        girdi = (miktar, fiyat, oran)
        _kontrol(
            tohum,
            vaka,
            girdi,
            [
                ("tutar = round(miktar × fiyat)", tutar_ref, sonuc.tutar),
                ("matrah = round(tutar / (1 + oran))", matrah_ref, sonuc.matrah),
                ("KDV = tutar - matrah", kdv_ref, sonuc.kdv),
                ("matrah + KDV = KDV dahil tutar", tutar_ref, sonuc.matrah + sonuc.kdv),
                ("tutar 2 ondalık", True, _kurus_mu(sonuc.tutar)),
                ("matrah 2 ondalık", True, _kurus_mu(sonuc.matrah)),
                ("oran sıfırsa KDV sıfır", True, oran != 0 or sonuc.kdv == SIFIR),
            ],
        )


def _fatura_satirlari(r: random.Random, stoklu: list[dict]) -> list[dict]:
    satirlar: list[dict] = []
    for _ in range(r.randint(1, 3)):
        if r.random() < 0.6:
            satir: dict[str, Any] = {"urun": r.choice(stoklu), "miktar": str(r.randint(1, 5))}
            if r.random() < 0.3:
                satir["iskonto_yuzde"] = str(r.choice(["5", "12.5", "33.33", "100"]))
        else:
            satir = {
                "aciklama": "Keşif ve montaj hizmeti",
                "miktar": str(r.randint(1, 4)),
                "birim": "saat",
                "birim_fiyat": str(Decimal(r.randint(100, 150000)) / 100),
                "kdv_orani": r.choice([1, 10, 20]),
            }
            if r.random() < 0.3:
                satir["iskonto_tutar"] = str(Decimal(r.randint(0, 500)) / 100)
        satirlar.append(satir)
    return satirlar


def _ozet_girdi(satirlar: list[dict]) -> list[tuple]:
    return [
        (
            (s["urun"]["kod"] if "urun" in s else s.get("aciklama")),
            s.get("miktar"),
            s.get("kdv_orani"),
            s.get("iskonto_yuzde"),
            s.get("iskonto_tutar"),
        )
        for s in satirlar
    ]


async def _anlik(s, db: Veritabani, cariler: list[dict], stoklu: list[dict]):
    bakiye = {
        str(c["id"]): Decimal(str((await s.get(f"/api/cari-hareket/bakiye/{c['id']}"))["bakiye"]))
        for c in cariler
    }
    stok_kayitlari = {str(b["urun_id"]): Decimal(str(b["bakiye"])) for b in await s.get("/api/stok/bakiyeler")}
    stok = {str(u["id"]): stok_kayitlari.get(str(u["id"]), SIFIR) for u in stoklu}
    kalemler = {
        str(k["id"]): (str(k["hesap_id"]), Decimal(str(k["borc"])), Decimal(str(k["alacak"])))
        for k in await db.sorgu("SELECT id, hesap_id, borc, alacak FROM yevmiye_kalemleri WHERE tenant_id = :t")
    }
    return bakiye, stok, kalemler


async def test_iptal_sonrasi_cari_stok_ve_yevmiye_baslangica_doner(yeni_senaryo) -> None:
    tohum = 606
    r = random.Random(tohum)
    s = await yeni_senaryo("iptal", tohum=tohum)
    cariler = [await s.cari_ekle("musteri", "vkn"), await s.cari_ekle("musteri", "tckn")]
    stoklu = [await s.urun_ekle(u) for u in s.u.elektrik_urunleri(3)]
    for urun in stoklu:
        await s.stok_giris(urun, "100000")
    async with Veritabani(s.tenant_id) as db:
        for vaka in range(20):
            onceki_bakiye, onceki_stok, onceki_kalem = await _anlik(s, db, cariler, stoklu)
            cari = r.choice(cariler)
            satirlar = _fatura_satirlari(r, stoklu)
            fatura = await s.satis_faturasi(cari, satirlar)
            await s.fatura_iptal(fatura)
            sonraki_bakiye, sonraki_stok, sonraki_kalem = await _anlik(s, db, cariler, stoklu)
            silinen = set(onceki_kalem) - set(sonraki_kalem)
            yeni = [sonraki_kalem[k] for k in sonraki_kalem if k not in onceki_kalem]
            net: dict[str, Decimal] = {}
            for hesap, borc, alacak in yeni:
                net[hesap] = net.get(hesap, SIFIR) + borc - alacak
            girdi = (cari["unvan"], _ozet_girdi(satirlar))
            _kontrol(
                tohum,
                vaka,
                girdi,
                [
                    *[
                        (f"cari {cid} bakiyesi iptal sonrası", onceki_bakiye[cid], sonraki_bakiye[cid])
                        for cid in onceki_bakiye
                    ],
                    *[
                        (f"ürün {uid} stoku iptal sonrası", onceki_stok[uid], sonraki_stok[uid])
                        for uid in onceki_stok
                    ],
                    ("yevmiye kalemi silinmedi", set(), silinen),
                    ("fatura ve iptal yevmiye kalemi üretti", True, len(yeni) > 0),
                    ("yevmiye hesap bazında net 0", {}, {h: v for h, v in net.items() if v != SIFIR}),
                ],
            )
    await assert_tutarli(s)


def test_yuvarlama_siniri_half_up_500_vaka() -> None:
    tohum = 707
    r = random.Random(tohum)
    sabit = [Decimal(x) for x in ("0.005", "0.015", "0.025", "0.125", "0.135", "0.245", "2.675", "12.345", "1.005")]
    kur_sinir = (
        (Decimal("0.05"), Decimal("0.5")),
        (Decimal("0.10"), Decimal("0.25")),
        (Decimal("1.05"), Decimal("0.5")),
    )
    _kontrol(
        tohum,
        "kural",
        "round_amount(0.125)",
        [
            ("yuvarlama kuralı ROUND_HALF_UP (0.125 → 0.13, banker's değil)", Decimal("0.13"), round_amount(Decimal("0.125"))),
            ("banker's yuvarlamasından farklı", True, Decimal("0.125").quantize(IKI, rounding=ROUND_HALF_EVEN) != round_amount(Decimal("0.125"))),
        ],
    )
    for vaka in range(VAKA):
        if vaka < len(sabit):
            deger = sabit[vaka]
        else:
            deger = Decimal(10 * r.randint(0, 10**6) + 5) / Decimal(1000)
        _kontrol(
            tohum,
            vaka,
            deger,
            [("round_amount half-up", _yuvarla(Fraction(deger)), round_amount(deger))],
        )
        birim = Decimal(10 * r.randint(0, 10**5) + 5) / Decimal(10**5)
        _kontrol(
            tohum,
            vaka,
            birim,
            [("round_unit_price half-up", _yuvarla(Fraction(birim), 4), round_unit_price(birim))],
        )
    for matrah, kur in kur_sinir:
        tl = tl_tutarlari(matrah, Decimal("0"), None, kur)
        _kontrol(
            tohum,
            "tl sınır",
            (matrah, kur),
            [("TL matrah half-up", _yuvarla(Fraction(matrah) * Fraction(kur)), tl.matrah)],
        )
    gross = compute_line(LineInput(quantity=Decimal("0.5"), unit_price=Decimal("0.25"), kdv_rate=Decimal("0")))
    _kontrol(tohum, "satır sınır", "0.5 × 0.25", [("gross 0.125 → 0.13", Decimal("0.13"), gross.gross)])
    kdv_sinir = compute_line(LineInput(quantity=Decimal("1"), unit_price=Decimal("0.05"), kdv_rate=Decimal("10")))
    _kontrol(tohum, "satır sınır", "0.05 @ %10", [("KDV 0.005 → 0.01", Decimal("0.01"), kdv_sinir.kdv)])
    iskonto_sinir = compute_line(
        LineInput(
            quantity=Decimal("1"),
            unit_price=Decimal("0.10"),
            kdv_rate=Decimal("0"),
            discount_type=DiscountType.PERCENT,
            discount_value=Decimal("25"),
        )
    )
    _kontrol(tohum, "satır sınır", "0.10 @ %25 iskonto", [("iskonto 0.025 → 0.03", Decimal("0.03"), iskonto_sinir.discount)])
