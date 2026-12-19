from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.cari.models import Cari
from app.modules.cari_hareket.models import CariHareket
from app.modules.cari_hareket.service import FATURA_KAYNAKLARI
from app.modules.doviz import service as doviz_service
from app.modules.doviz.errors import DovizError
from app.modules.doviz.tcmb import TcmbClient
from app.modules.muhasebe import service
from app.modules.muhasebe.models import KurFarkiKayit, YevmiyeFis
from app.modules.muhasebe.service import StateError

ZERO = Decimal("0")
TL_KUANTUM = Decimal("0.01")
KUR_KUANTUM = Decimal("0.000001")
TRY = doviz_service.TRY
DEGERLEME_TUR = "degerleme"
GERCEKLESEN_TUR = "gerceklesen"
DEGERLEME_KUR_TURU = "doviz_alis"
ALICI_HESAP = "120"
SATICI_HESAP = "320"
KAMBIYO_KAR = "646"
KAMBIYO_ZARAR = "656"
KAPANIS_KAYNAKLARI = ("tahsilat", "odeme")
ISTANBUL = "Europe/Istanbul"

RAPOR_NOTLARI = (
    "Kur farkı faturası (KDV'li, GİB e-fatura) bu raporun kapsamı dışındadır; kur farkı faturasına KDV uygulanıp uygulanmayacağı mali müşavir tarafından teyit edilmelidir.",
    "Tevkifat veya stopaj uygulanan faturalar için otomatik muhasebe fişi üretilmez; bu faturaların kur farkı etkisi müşavir kontrolünde değerlendirilmelidir.",
)

Anahtar = tuple[uuid.UUID, str]


def _tl(deger: Decimal) -> Decimal:
    return deger.quantize(TL_KUANTUM, rounding=ROUND_HALF_UP)


def _avg_kur(fatura_tl: Decimal, fatura_doviz: Decimal) -> Decimal | None:
    if fatura_doviz == ZERO:
        return None
    return (fatura_tl / fatura_doviz).quantize(KUR_KUANTUM, rounding=ROUND_HALF_UP)


def _maliyet(acik_doviz: Decimal, avg: Decimal | None) -> Decimal | None:
    if avg is None:
        return ZERO if acik_doviz == ZERO else None
    return _tl(acik_doviz * avg)


def _hesap_kodu(fatura_doviz: Decimal) -> str:
    return SATICI_HESAP if fatura_doviz < ZERO else ALICI_HESAP


def _isaret() -> Any:
    return case((CariHareket.tip == "borc", 1), else_=-1)


def _doviz_tutari() -> Any:
    return func.coalesce(CariHareket.doviz_tutar, CariHareket.tutar)


def _istanbul_tarihi() -> Any:
    return func.date(func.timezone(ISTANBUL, CariHareket.tarih))


@dataclass(frozen=True)
class CariOzet:
    cari_id: uuid.UUID
    unvan: str
    para_birimi: str
    acik_doviz: Decimal
    kayitli_tl: Decimal
    fatura_doviz: Decimal
    fatura_tl: Decimal

    @property
    def anahtar(self) -> Anahtar:
        return self.cari_id, self.para_birimi

    @property
    def avg(self) -> Decimal | None:
        return _avg_kur(self.fatura_tl, self.fatura_doviz)

    @property
    def hesap_kodu(self) -> str:
        return _hesap_kodu(self.fatura_doviz)


@dataclass(frozen=True)
class DegerlemeSatiri:
    cari_id: uuid.UUID
    unvan: str
    para_birimi: str
    hesap_kodu: str
    acik_doviz: Decimal
    kur: Decimal | None
    kur_tarihi: date | None
    guncel_tl: Decimal
    tasinan_tl: Decimal
    fark: Decimal


@dataclass(frozen=True)
class DegerlemeOnizleme:
    tarih: date
    satirlar: list[DegerlemeSatiri]
    eksik_kurlar: list[str] = field(default_factory=list)
    eksik_maliyet: list[str] = field(default_factory=list)

    @property
    def toplam_fark(self) -> Decimal:
        return sum((s.fark for s in self.satirlar), ZERO)


@dataclass(frozen=True)
class GerceklesenSatiri:
    cari_id: uuid.UUID
    unvan: str
    para_birimi: str
    hesap_kodu: str
    kapanan_doviz: Decimal
    fatura_tl: Decimal
    tahsilat_tl: Decimal
    fark: Decimal


@dataclass(frozen=True)
class GerceklesenRapor:
    baslangic: date
    bitis: date
    satirlar: list[GerceklesenSatiri]
    eksik: list[str] = field(default_factory=list)

    @property
    def toplam_fark(self) -> Decimal:
        return sum((s.fark for s in self.satirlar), ZERO)


@dataclass(frozen=True)
class KesimSatiri:
    cari_id: uuid.UUID
    unvan: str
    para_birimi: str
    hesap_kodu: str
    tutar: Decimal


async def _ozet(session: AsyncSession, tenant_id: uuid.UUID, son: date) -> dict[Anahtar, CariOzet]:
    isaret = _isaret()
    doviz = _doviz_tutari()
    fatura = CariHareket.kaynak_tip.in_(FATURA_KAYNAKLARI)
    result = await session.execute(
        select(
            CariHareket.cari_id,
            Cari.unvan,
            CariHareket.para_birimi,
            func.coalesce(func.sum(isaret * doviz), 0),
            func.coalesce(func.sum(isaret * CariHareket.tutar), 0),
            func.coalesce(func.sum(case((fatura, isaret * doviz), else_=0)), 0),
            func.coalesce(func.sum(case((fatura, isaret * CariHareket.tutar), else_=0)), 0),
        )
        .join(Cari, Cari.id == CariHareket.cari_id)
        .where(
            CariHareket.tenant_id == tenant_id,
            CariHareket.para_birimi != TRY,
            _istanbul_tarihi() <= son,
        )
        .group_by(CariHareket.cari_id, Cari.unvan, CariHareket.para_birimi)
        .order_by(Cari.unvan, CariHareket.para_birimi)
    )
    ozetler: dict[Anahtar, CariOzet] = {}
    for cari_id, unvan, pb, acik, kayitli, f_doviz, f_tl in result.all():
        ozet = CariOzet(
            cari_id=cari_id,
            unvan=unvan,
            para_birimi=pb,
            acik_doviz=Decimal(acik),
            kayitli_tl=Decimal(kayitli),
            fatura_doviz=Decimal(f_doviz),
            fatura_tl=Decimal(f_tl),
        )
        ozetler[ozet.anahtar] = ozet
    return ozetler


async def _kapanis_toplamlari(
    session: AsyncSession, tenant_id: uuid.UUID, bas: date, bit: date
) -> dict[Anahtar, tuple[Decimal, Decimal]]:
    isaret = _isaret()
    doviz = _doviz_tutari()
    result = await session.execute(
        select(
            CariHareket.cari_id,
            CariHareket.para_birimi,
            func.coalesce(func.sum(isaret * doviz), 0),
            func.coalesce(func.sum(isaret * CariHareket.tutar), 0),
        )
        .where(
            CariHareket.tenant_id == tenant_id,
            CariHareket.para_birimi != TRY,
            CariHareket.kaynak_tip.in_(KAPANIS_KAYNAKLARI),
            _istanbul_tarihi() >= bas,
            _istanbul_tarihi() <= bit,
        )
        .group_by(CariHareket.cari_id, CariHareket.para_birimi)
    )
    return {(cari_id, pb): (Decimal(d), Decimal(t)) for cari_id, pb, d, t in result.all()}


async def _kayit_toplamlari(
    session: AsyncSession, tenant_id: uuid.UUID, tur: str, *, once: date | None, esit_veya_once: date | None
) -> dict[Anahtar, Decimal]:
    stmt = (
        select(KurFarkiKayit.cari_id, KurFarkiKayit.para_birimi, func.coalesce(func.sum(KurFarkiKayit.tutar), 0))
        .where(KurFarkiKayit.tenant_id == tenant_id, KurFarkiKayit.tur == tur)
        .group_by(KurFarkiKayit.cari_id, KurFarkiKayit.para_birimi)
    )
    if once is not None:
        stmt = stmt.where(KurFarkiKayit.tarih < once)
    if esit_veya_once is not None:
        stmt = stmt.where(KurFarkiKayit.tarih <= esit_veya_once)
    result = await session.execute(stmt)
    return {(cari_id, pb): Decimal(toplam) for cari_id, pb, toplam in result.all()}


async def _son_tarih(session: AsyncSession, tenant_id: uuid.UUID, tur: str) -> date | None:
    return await session.scalar(
        select(func.max(KurFarkiKayit.tarih)).where(
            KurFarkiKayit.tenant_id == tenant_id, KurFarkiKayit.tur == tur
        )
    )


async def degerleme_yapildi(session: AsyncSession, tenant_id: uuid.UUID, tarih: date) -> bool:
    return await _tarih_kayitli(session, tenant_id, DEGERLEME_TUR, tarih)


async def _tarih_kayitli(session: AsyncSession, tenant_id: uuid.UUID, tur: str, tarih: date) -> bool:
    kayit = await session.scalar(
        select(KurFarkiKayit.id).where(
            KurFarkiKayit.tenant_id == tenant_id, KurFarkiKayit.tur == tur, KurFarkiKayit.tarih == tarih
        )
    )
    return kayit is not None


async def degerleme_onizle(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    tarih: date,
    *,
    tcmb: TcmbClient | None = None,
) -> DegerlemeOnizleme:
    ozetler = await _ozet(session, tenant_id, tarih)
    onceki = await _kayit_toplamlari(session, tenant_id, DEGERLEME_TUR, once=tarih, esit_veya_once=None)
    kurlar: dict[str, tuple[Decimal, date] | None] = {}
    satirlar: list[DegerlemeSatiri] = []
    eksik_kurlar: list[str] = []
    eksik_maliyet: list[str] = []
    for anahtar, ozet in ozetler.items():
        onceki_tl = onceki.get(anahtar, ZERO)
        maliyet = _maliyet(ozet.acik_doviz, ozet.avg)
        if maliyet is None:
            eksik_maliyet.append(f"{ozet.unvan} ({ozet.para_birimi})")
            continue
        kur: Decimal | None = None
        kur_tarihi: date | None = None
        guncel = ZERO
        if ozet.acik_doviz != ZERO:
            if ozet.para_birimi not in kurlar:
                try:
                    kur_bilgi, _, gun = await doviz_service.kur_getir(
                        session, tenant_id, tarih, ozet.para_birimi, DEGERLEME_KUR_TURU, tcmb=tcmb
                    )
                    kurlar[ozet.para_birimi] = (kur_bilgi, gun)
                except DovizError:
                    kurlar[ozet.para_birimi] = None
                    eksik_kurlar.append(ozet.para_birimi)
            bilgi = kurlar[ozet.para_birimi]
            if bilgi is None:
                continue
            kur, kur_tarihi = bilgi
            guncel = _tl(ozet.acik_doviz * kur)
        fark = guncel - maliyet - onceki_tl
        if fark == ZERO and guncel == ZERO and maliyet == ZERO and onceki_tl == ZERO:
            continue
        satirlar.append(
            DegerlemeSatiri(
                cari_id=ozet.cari_id,
                unvan=ozet.unvan,
                para_birimi=ozet.para_birimi,
                hesap_kodu=ozet.hesap_kodu,
                acik_doviz=ozet.acik_doviz,
                kur=kur,
                kur_tarihi=kur_tarihi,
                guncel_tl=guncel,
                tasinan_tl=maliyet + onceki_tl,
                fark=fark,
            )
        )
    return DegerlemeOnizleme(
        tarih=tarih,
        satirlar=satirlar,
        eksik_kurlar=sorted(set(eksik_kurlar)),
        eksik_maliyet=sorted(set(eksik_maliyet)),
    )


def _fis_kalemleri(satirlar: list[tuple[str, Decimal]]) -> list[dict[str, object]]:
    toplam: dict[tuple[str, str], Decimal] = {}

    def ekle(kod: str, taraf: str, tutar: Decimal) -> None:
        toplam[(kod, taraf)] = toplam.get((kod, taraf), ZERO) + tutar

    for hesap, fark in satirlar:
        if fark > ZERO:
            ekle(hesap, "borc", fark)
            ekle(KAMBIYO_KAR, "alacak", fark)
        elif fark < ZERO:
            ekle(KAMBIYO_ZARAR, "borc", -fark)
            ekle(hesap, "alacak", -fark)
    return [
        {
            "hesap_kod": kod,
            "borc": tutar if taraf == "borc" else ZERO,
            "alacak": tutar if taraf == "alacak" else ZERO,
            "aciklama": None,
        }
        for (kod, taraf), tutar in sorted(toplam.items())
    ]


async def degerleme_kaydet(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    tarih: date,
    *,
    tcmb: TcmbClient | None = None,
) -> tuple[YevmiyeFis | None, DegerlemeOnizleme]:
    if await _tarih_kayitli(session, tenant_id, DEGERLEME_TUR, tarih):
        raise StateError(f"{tarih} tarihi için kur değerlemesi zaten yapılmış")
    son = await _son_tarih(session, tenant_id, DEGERLEME_TUR)
    if son is not None and tarih < son:
        raise StateError(f"Son değerleme tarihi ({son}) sonrası için değerleme yapılabilir")
    onizleme = await degerleme_onizle(session, tenant_id, tarih, tcmb=tcmb)
    if onizleme.eksik_kurlar:
        raise ValueError(f"Kur bulunamadı: {', '.join(onizleme.eksik_kurlar)}")
    if onizleme.eksik_maliyet:
        raise ValueError(f"Maliyet hesaplanamadı (fatura yok): {', '.join(onizleme.eksik_maliyet)}")
    kalemler = _fis_kalemleri([(s.hesap_kodu, s.fark) for s in onizleme.satirlar if s.fark != ZERO])
    fis: YevmiyeFis | None = None
    if kalemler:
        fis = await service.fis_olustur(
            session,
            tenant_id,
            tarih,
            f"Dönem sonu kur değerlemesi {tarih.isoformat()}",
            kalemler,
            "kur_farki",
        )
    for satir in onizleme.satirlar:
        session.add(
            KurFarkiKayit(
                tenant_id=tenant_id,
                tur=DEGERLEME_TUR,
                tarih=tarih,
                cari_id=satir.cari_id,
                para_birimi=satir.para_birimi,
                hesap_kod=satir.hesap_kodu,
                tutar=satir.fark,
                fis_id=fis.id if fis is not None else None,
            )
        )
    await session.flush()
    return fis, onizleme


async def gerceklesen_rapor(
    session: AsyncSession, tenant_id: uuid.UUID, baslangic: date, bitis: date
) -> GerceklesenRapor:
    ozetler = await _ozet(session, tenant_id, bitis)
    kapanislar = await _kapanis_toplamlari(session, tenant_id, baslangic, bitis)
    satirlar: list[GerceklesenSatiri] = []
    eksik: list[str] = []
    for anahtar, (s_doviz, s_tl) in kapanislar.items():
        ozet = ozetler.get(anahtar)
        if ozet is None or ozet.fatura_doviz == ZERO or ozet.avg is None:
            eksik.append(f"{anahtar[1]} ({anahtar[0]})")
            continue
        if s_doviz == ZERO and s_tl == ZERO:
            continue
        yon = 1 if ozet.fatura_doviz > ZERO else -1
        kapanan = -yon * s_doviz
        tahsilat = _tl(-yon * s_tl)
        fatura = _tl(kapanan * ozet.avg)
        fark = _tl(yon * (tahsilat - fatura))
        satirlar.append(
            GerceklesenSatiri(
                cari_id=ozet.cari_id,
                unvan=ozet.unvan,
                para_birimi=ozet.para_birimi,
                hesap_kodu=ozet.hesap_kodu,
                kapanan_doviz=kapanan,
                fatura_tl=fatura,
                tahsilat_tl=tahsilat,
                fark=fark,
            )
        )
    satirlar.sort(key=lambda s: (s.unvan, s.para_birimi))
    return GerceklesenRapor(
        baslangic=baslangic,
        bitis=bitis,
        satirlar=satirlar,
        eksik=sorted(set(eksik)),
    )


async def gerceklesen_kesim_onizle(
    session: AsyncSession, tenant_id: uuid.UUID, bitis: date
) -> tuple[list[KesimSatiri], list[str]]:
    ozetler = await _ozet(session, tenant_id, bitis)
    booked = await _kayit_toplamlari(
        session, tenant_id, GERCEKLESEN_TUR, once=None, esit_veya_once=bitis
    )
    satirlar: list[KesimSatiri] = []
    eksik: list[str] = []
    for anahtar, ozet in ozetler.items():
        maliyet = _maliyet(ozet.acik_doviz, ozet.avg)
        if maliyet is None:
            eksik.append(f"{ozet.unvan} ({ozet.para_birimi})")
            continue
        gerceklesen = -(ozet.kayitli_tl - maliyet)
        tutar = gerceklesen - booked.get(anahtar, ZERO)
        satirlar.append(
            KesimSatiri(
                cari_id=ozet.cari_id,
                unvan=ozet.unvan,
                para_birimi=ozet.para_birimi,
                hesap_kodu=ozet.hesap_kodu,
                tutar=tutar,
            )
        )
    return satirlar, sorted(set(eksik))


async def gerceklesen_kesim_kaydet(
    session: AsyncSession, tenant_id: uuid.UUID, bitis: date
) -> tuple[YevmiyeFis | None, list[KesimSatiri]]:
    if await _tarih_kayitli(session, tenant_id, GERCEKLESEN_TUR, bitis):
        raise StateError(f"{bitis} tarihi için gerçekleşen kur farkı fişi zaten kesilmiş")
    son = await _son_tarih(session, tenant_id, GERCEKLESEN_TUR)
    if son is not None and bitis < son:
        raise StateError(f"Son kesim tarihi ({son}) sonrası için kesim yapılabilir")
    satirlar, eksik = await gerceklesen_kesim_onizle(session, tenant_id, bitis)
    if eksik:
        raise ValueError(f"Maliyet hesaplanamadı (fatura yok): {', '.join(eksik)}")
    kalemler = _fis_kalemleri([(s.hesap_kodu, s.tutar) for s in satirlar if s.tutar != ZERO])
    fis: YevmiyeFis | None = None
    if kalemler:
        fis = await service.fis_olustur(
            session,
            tenant_id,
            bitis,
            f"Gerçekleşen kur farkı {bitis.isoformat()}",
            kalemler,
            "kur_farki",
        )
    for satir in satirlar:
        session.add(
            KurFarkiKayit(
                tenant_id=tenant_id,
                tur=GERCEKLESEN_TUR,
                tarih=bitis,
                cari_id=satir.cari_id,
                para_birimi=satir.para_birimi,
                hesap_kod=satir.hesap_kodu,
                tutar=satir.tutar,
                fis_id=fis.id if fis is not None else None,
            )
        )
    await session.flush()
    return fis, satirlar
