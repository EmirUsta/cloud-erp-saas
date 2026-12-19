from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.money import ZERO, round_amount
from app.modules.beyan.schemas import (
    AlisBolumu,
    AlisTevkifatSatiri,
    IstisnaSatiri,
    KdvBeyanOzeti,
    KdvOzet,
    MuhtasarOzeti,
    OranSatiri,
    SatisBolumu,
    StopajBelgeSatiri,
    StopajOzetSatiri,
    TevkifatSatiri,
    Uyari,
)
from app.modules.beyan.stopaj import STOPAJ_TURLERI
from app.modules.cari.models import Cari
from app.modules.fatura.models import Fatura, FaturaSatir
from app.modules.perakende.models import PerakendeFis, PerakendeSatir

ORANLAR = (0, 1, 10, 20)
YEREL_SAAT = ZoneInfo("Europe/Istanbul")
PERAKENDE_DURUMLAR = ("tamam", "iade")
BILGI = "Bu rapor bilgi amaçlıdır; beyanname mali müşavir tarafından kontrol edilerek verilmelidir."


def donem_siniri(yil: int, ay: int) -> tuple[date, date]:
    bas = date(yil, ay, 1)
    sonraki = date(yil + 1, 1, 1) if ay == 12 else date(yil, ay + 1, 1)
    return bas, sonraki


def _satir_sorgu(tip: str, bas: date, bit: date, *cols):
    return (
        select(*cols)
        .select_from(FaturaSatir)
        .join(Fatura, Fatura.id == FaturaSatir.fatura_id)
        .where(
            Fatura.tip == tip,
            Fatura.durum == "onayli",
            Fatura.tarih >= bas,
            Fatura.tarih < bit,
        )
    )


def _perakende_sorgu(bas: date, bit: date, *cols):
    bas_dt = datetime.combine(bas, time.min, tzinfo=YEREL_SAAT)
    bit_dt = datetime.combine(bit, time.min, tzinfo=YEREL_SAAT)
    return (
        select(*cols)
        .select_from(PerakendeSatir)
        .join(PerakendeFis, PerakendeFis.id == PerakendeSatir.fis_id)
        .where(
            PerakendeFis.durum.in_(PERAKENDE_DURUMLAR),
            PerakendeFis.tarih >= bas_dt,
            PerakendeFis.tarih < bit_dt,
        )
    )


async def _perakende_kirilim(
    session: AsyncSession, bas: date, bit: date
) -> dict[int, tuple[Decimal, Decimal]]:
    isaret = case((PerakendeFis.durum == "iade", -1), else_=1)
    stmt = _perakende_sorgu(
        bas,
        bit,
        PerakendeSatir.kdv_orani,
        func.sum(PerakendeSatir.matrah * isaret).label("matrah"),
        func.sum(PerakendeSatir.kdv * isaret).label("kdv"),
    ).group_by(PerakendeSatir.kdv_orani)
    return {
        int(r.kdv_orani): (Decimal(r.matrah or ZERO), Decimal(r.kdv or ZERO))
        for r in await session.execute(stmt)
    }


async def _oranlar(
    session: AsyncSession,
    tip: str,
    bas: date,
    bit: date,
    tevkifatsiz: bool,
    perakende: dict[int, tuple[Decimal, Decimal]] | None = None,
) -> list[OranSatiri]:
    stmt = _satir_sorgu(
        tip,
        bas,
        bit,
        FaturaSatir.kdv_orani,
        func.sum(FaturaSatir.matrah_tl).label("matrah"),
        func.sum(FaturaSatir.kdv_tl).label("kdv"),
    ).group_by(FaturaSatir.kdv_orani)
    if tevkifatsiz:
        stmt = stmt.where(FaturaSatir.tevkifat_pay.is_(None))
    sonuc = {int(r.kdv_orani): (r.matrah or ZERO, r.kdv or ZERO) for r in await session.execute(stmt)}
    ek = perakende or {}
    satirlar: list[OranSatiri] = []
    for oran in ORANLAR:
        fatura_matrah, fatura_kdv = sonuc.get(oran, (ZERO, ZERO))
        perakende_matrah, perakende_kdv = ek.get(oran, (ZERO, ZERO))
        satirlar.append(
            OranSatiri(
                kdv_orani=oran,
                matrah=round_amount(fatura_matrah + perakende_matrah),
                kdv=round_amount(fatura_kdv + perakende_kdv),
            )
        )
    return satirlar


async def _tevkifat_grup(session: AsyncSession, tip: str, bas: date, bit: date):
    stmt = (
        _satir_sorgu(
            tip,
            bas,
            bit,
            FaturaSatir.tevkifat_kodu,
            FaturaSatir.tevkifat_pay,
            FaturaSatir.tevkifat_payda,
            func.count(FaturaSatir.id).label("adet"),
            func.sum(FaturaSatir.matrah_tl).label("matrah"),
            func.sum(FaturaSatir.kdv_tl).label("kdv"),
            func.sum(FaturaSatir.tevkifat_tl).label("tevkif"),
        )
        .where(FaturaSatir.tevkifat_pay.is_not(None))
        .group_by(FaturaSatir.tevkifat_kodu, FaturaSatir.tevkifat_pay, FaturaSatir.tevkifat_payda)
        .order_by(FaturaSatir.tevkifat_kodu, FaturaSatir.tevkifat_pay, FaturaSatir.tevkifat_payda)
    )
    return list(await session.execute(stmt))


async def _istisnalar(session: AsyncSession, bas: date, bit: date) -> list[IstisnaSatiri]:
    stmt = (
        _satir_sorgu(
            "satis",
            bas,
            bit,
            FaturaSatir.istisna_kodu,
            func.count(FaturaSatir.id).label("adet"),
            func.sum(FaturaSatir.matrah_tl).label("matrah"),
        )
        .where(FaturaSatir.kdv_orani == 0)
        .group_by(FaturaSatir.istisna_kodu)
        .order_by(FaturaSatir.istisna_kodu)
    )
    return [
        IstisnaSatiri(istisna_kodu=r.istisna_kodu, satir_adedi=r.adet, matrah=round_amount(r.matrah))
        for r in await session.execute(stmt)
    ]


async def kdv_beyan(
    session: AsyncSession, yil: int, ay: int, onceki_devreden: Decimal
) -> KdvBeyanOzeti:
    bas, bit = donem_siniri(yil, ay)

    perakende = await _perakende_kirilim(session, bas, bit)
    perakende_kdv = round_amount(sum((kdv for _, kdv in perakende.values()), ZERO))
    satis_oranlar = await _oranlar(session, "satis", bas, bit, tevkifatsiz=False, perakende=perakende)
    satis_tevkifat_rows = await _tevkifat_grup(session, "satis", bas, bit)
    satis_tevkifatlar = [
        TevkifatSatiri(
            tevkifat_kodu=r.tevkifat_kodu,
            pay=r.tevkifat_pay,
            payda=r.tevkifat_payda,
            satir_adedi=r.adet,
            matrah=round_amount(r.matrah),
            hesaplanan_kdv=round_amount(r.kdv),
            tevkif_edilen_kdv=round_amount(r.tevkif),
            beyan_edilecek_kdv=round_amount(r.kdv - r.tevkif),
        )
        for r in satis_tevkifat_rows
    ]
    satis_istisnalar = await _istisnalar(session, bas, bit)

    alis_oranlar = await _oranlar(session, "alis", bas, bit, tevkifatsiz=True)
    alis_tevkifat_rows = await _tevkifat_grup(session, "alis", bas, bit)
    alis_tevkifatlar = [
        AlisTevkifatSatiri(
            tevkifat_kodu=r.tevkifat_kodu,
            pay=r.tevkifat_pay,
            payda=r.tevkifat_payda,
            satir_adedi=r.adet,
            matrah=round_amount(r.matrah),
            kdv=round_amount(r.kdv),
            tevkif_edilen_kdv=round_amount(r.tevkif),
            indirilecek_kdv=round_amount(r.kdv),
        )
        for r in alis_tevkifat_rows
    ]

    satis_kdv_toplam = round_amount(sum((o.kdv for o in satis_oranlar), ZERO))
    satis_tevkif_toplam = round_amount(sum((t.tevkif_edilen_kdv for t in satis_tevkifatlar), ZERO))
    hesaplanan = round_amount(satis_kdv_toplam - satis_tevkif_toplam)
    indirilecek = round_amount(
        sum((o.kdv for o in alis_oranlar), ZERO) + sum((t.indirilecek_kdv for t in alis_tevkifatlar), ZERO)
    )
    fark = round_amount(hesaplanan - indirilecek)
    onceki = round_amount(onceki_devreden)
    net = fark - onceki
    odenecek = round_amount(max(net, ZERO))
    devreden = round_amount(max(-net, ZERO))
    sorumlu_kdv2 = round_amount(sum((t.tevkif_edilen_kdv for t in alis_tevkifatlar), ZERO))

    istisna_eksik = sum(i.satir_adedi for i in satis_istisnalar if i.istisna_kodu is None)
    tevkifat_eksik = sum(t.satir_adedi for t in satis_tevkifatlar if t.tevkifat_kodu is None) + sum(
        t.satir_adedi for t in alis_tevkifatlar if t.tevkifat_kodu is None
    )
    taslak = await session.scalar(
        select(func.count(Fatura.id)).where(
            Fatura.durum == "taslak", Fatura.tarih >= bas, Fatura.tarih < bit
        )
    )

    uyarilar: list[Uyari] = []
    if istisna_eksik:
        uyarilar.append(
            Uyari(
                kod="istisna_kodu_eksik",
                mesaj="KDV %0 satırlarında istisna kodu boş; bu satırlar beyanname öncesi düzeltilmelidir.",
                adet=istisna_eksik,
            )
        )
    if tevkifat_eksik:
        uyarilar.append(
            Uyari(
                kod="tevkifat_kodu_eksik",
                mesaj="Tevkifat oranı var ancak tevkifat kodu boş; bu satırlar kontrol edilmelidir.",
                adet=tevkifat_eksik,
            )
        )
    if taslak:
        uyarilar.append(
            Uyari(
                kod="taslak_fatura",
                mesaj="Bu döneme ait taslak fatura(lar) hesaba katılmadı; onaylanmadıkça beyana dahil değildir.",
                adet=taslak,
            )
        )

    return KdvBeyanOzeti(
        yil=yil,
        ay=ay,
        donem_baslangic=bas,
        donem_bitis=bit - timedelta(days=1),
        satis=SatisBolumu(oranlar=satis_oranlar, tevkifatlar=satis_tevkifatlar, istisnalar=satis_istisnalar),
        alis=AlisBolumu(oranlar=alis_oranlar, tevkifatlar=alis_tevkifatlar),
        ozet=KdvOzet(
            satis_kdv_toplam=satis_kdv_toplam,
            satis_tevkif_toplam=satis_tevkif_toplam,
            perakende_satis_kdv=perakende_kdv,
            hesaplanan_kdv=hesaplanan,
            indirilecek_kdv=indirilecek,
            fark=fark,
            onceki_devreden_kdv=onceki,
            odenecek_kdv=odenecek,
            sonraki_doneme_devreden_kdv=devreden,
            sorumlu_tevkif_kdv2_bilgi=sorumlu_kdv2,
        ),
        uyarilar=uyarilar,
        bilgi=BILGI,
    )


MUHTASAR_BILGI = (
    "Bu rapor bilgi amaçlıdır; yalnızca faturalı stopajları kapsar (bordro hariç). "
    "Stopaj oranları ve matrahlar mali müşavir tarafından mevzuatla teyit edilerek beyana aktarılmalıdır."
)


async def muhtasar(session: AsyncSession, yil: int, ay: int) -> MuhtasarOzeti:
    bas, bit = donem_siniri(yil, ay)

    ozet_rows = await session.execute(
        _satir_sorgu(
            "alis",
            bas,
            bit,
            FaturaSatir.stopaj_turu,
            FaturaSatir.stopaj_orani,
            func.count(FaturaSatir.id).label("adet"),
            func.sum(FaturaSatir.matrah_tl).label("matrah"),
            func.sum(FaturaSatir.stopaj_tl).label("kesilen"),
        )
        .where(FaturaSatir.stopaj_turu.is_not(None))
        .group_by(FaturaSatir.stopaj_turu, FaturaSatir.stopaj_orani)
        .order_by(FaturaSatir.stopaj_turu, FaturaSatir.stopaj_orani)
    )
    ozet: list[StopajOzetSatiri] = []
    for r in ozet_rows:
        tur = STOPAJ_TURLERI[r.stopaj_turu]
        ozet.append(
            StopajOzetSatiri(
                stopaj_turu=r.stopaj_turu,
                etiket=tur.etiket,
                dayanak=tur.dayanak,
                oran=r.stopaj_orani,
                satir_adedi=r.adet,
                matrah=round_amount(r.matrah or ZERO),
                kesilen_vergi=round_amount(r.kesilen or ZERO),
            )
        )

    belge_rows = await session.execute(
        _satir_sorgu(
            "alis",
            bas,
            bit,
            Fatura.id,
            Fatura.no,
            Fatura.tarih,
            Cari.unvan,
            Cari.vergi_no,
            FaturaSatir.stopaj_turu,
            FaturaSatir.stopaj_orani,
            FaturaSatir.matrah_tl,
            FaturaSatir.stopaj_tl,
        )
        .join(Cari, Cari.id == Fatura.cari_id)
        .where(FaturaSatir.stopaj_turu.is_not(None))
        .order_by(Fatura.tarih, Fatura.no, FaturaSatir.sira)
    )
    belgeler = [
        StopajBelgeSatiri(
            fatura_id=r.id,
            fatura_no=r.no,
            tarih=r.tarih,
            cari_unvan=r.unvan,
            vergi_no=r.vergi_no or None,
            stopaj_turu=r.stopaj_turu,
            oran=r.stopaj_orani,
            matrah=round_amount(r.matrah_tl or ZERO),
            kesilen_vergi=round_amount(r.stopaj_tl or ZERO),
        )
        for r in belge_rows
    ]

    uyarilar: list[Uyari] = []
    vergi_no_eksik = sum(1 for b in belgeler if b.vergi_no is None)
    if vergi_no_eksik:
        uyarilar.append(
            Uyari(
                kod="cari_vergi_no_eksik",
                mesaj="Stopaj kesilen carilerin vergi kimlik numarası boş; beyanname öncesi tamamlanmalıdır.",
                adet=vergi_no_eksik,
            )
        )

    return MuhtasarOzeti(
        yil=yil,
        ay=ay,
        donem_baslangic=bas,
        donem_bitis=bit - timedelta(days=1),
        ozet=ozet,
        belgeler=belgeler,
        toplam_matrah=round_amount(sum((o.matrah for o in ozet), ZERO)),
        toplam_kesilen_vergi=round_amount(sum((o.kesilen_vergi for o in ozet), ZERO)),
        uyarilar=uyarilar,
        bilgi=MUHTASAR_BILGI,
    )
