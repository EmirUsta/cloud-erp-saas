from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from collections.abc import Iterable
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.cari_hareket.models import CariHareket
from app.modules.doviz import service as doviz_service
from app.modules.doviz.errors import DovizError
from app.modules.doviz.tcmb import TcmbClient
from app.modules.fatura.models import Fatura

TRY = doviz_service.TRY
FATURA_KAYNAKLARI = frozenset({"fatura", "fatura_iptal"})
TL_KUANTUM = Decimal("0.01")
DEGERLEME_TUR = "doviz_alis"
ZERO = Decimal("0")
TAHSILAT_ODEME_ETIKET = {"tahsilat": "Tahsilat", "odeme": "Ödeme"}


@dataclass(frozen=True)
class DovizSatir:
    para_birimi: str
    doviz_bakiye: Decimal
    kayitli_tl: Decimal
    kur: Decimal | None
    kur_kaynak: str | None
    kur_tarihi: date | None
    guncel_tl: Decimal | None
    kur_farki: Decimal | None


@dataclass(frozen=True)
class DovizBakiyeSonuc:
    cari_id: uuid.UUID
    tarih: date
    tl_bakiye: Decimal
    toplam_kur_farki: Decimal
    eksik_kurlar: list[str] = field(default_factory=list)
    bakiyeler: list[DovizSatir] = field(default_factory=list)


def _tl(deger: Decimal) -> Decimal:
    return deger.quantize(TL_KUANTUM, rounding=ROUND_HALF_UP)


def _doviz_alanlari(
    tutar: Decimal,
    para_birimi: str,
    doviz_tutar: Decimal | None,
    kur: Decimal | None,
) -> tuple[str, Decimal, Decimal]:
    kod = doviz_service.normalize_para_birimi(para_birimi)
    if kod == TRY:
        if kur is not None and Decimal(kur) != 1:
            raise ValueError("TL hareketinde kur 1 olmalı")
        if doviz_tutar is not None and Decimal(doviz_tutar) != tutar:
            raise ValueError("TL hareketinde döviz tutarı TL tutarına eşit olmalı")
        return TRY, tutar, Decimal(1)
    if doviz_tutar is None or Decimal(doviz_tutar) <= 0:
        raise ValueError("döviz hareketi için döviz tutarı pozitif olmalı")
    if kur is None or Decimal(kur) <= 0:
        raise ValueError("döviz hareketi için kur pozitif olmalı")
    return kod, Decimal(doviz_tutar), Decimal(kur)


async def _fatura_doviz(session: AsyncSession, kaynak_id: uuid.UUID) -> tuple[str, Decimal, Decimal] | None:
    fatura = await session.get(Fatura, kaynak_id)
    if fatura is None or fatura.para_birimi == TRY or fatura.kur is None:
        return None
    return fatura.para_birimi, Decimal(fatura.genel_toplam), Decimal(fatura.kur)


async def add_hareket(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    cari_id: uuid.UUID,
    tip: str,
    tutar: Decimal,
    kaynak_tip: str | None = None,
    kaynak_id: uuid.UUID | None = None,
    tarih: datetime | None = None,
    aciklama: str | None = None,
    commit: bool = False,
    *,
    para_birimi: str | None = None,
    doviz_tutar: Decimal | None = None,
    kur: Decimal | None = None,
) -> CariHareket:
    if tip not in ("borc", "alacak"):
        raise ValueError("tip borç veya alacak olmalı")
    tutar = Decimal(tutar)
    if tutar <= 0:
        raise ValueError("tutar pozitif olmalı")
    if (aciklama is None or not aciklama.strip()) and kaynak_tip in TAHSILAT_ODEME_ETIKET:
        aciklama = TAHSILAT_ODEME_ETIKET[kaynak_tip]
    if para_birimi is None and kaynak_tip in FATURA_KAYNAKLARI and kaynak_id is not None:
        fatura_doviz = await _fatura_doviz(session, kaynak_id)
        if fatura_doviz is not None:
            para_birimi, doviz_tutar, kur = fatura_doviz
    if para_birimi is None:
        para_birimi, doviz_tutar, kur = TRY, tutar, Decimal(1)
    else:
        para_birimi, doviz_tutar, kur = _doviz_alanlari(tutar, para_birimi, doviz_tutar, kur)
    hareket = CariHareket(
        tenant_id=tenant_id,
        cari_id=cari_id,
        tip=tip,
        tutar=tutar,
        kaynak_tip=kaynak_tip,
        kaynak_id=kaynak_id,
        aciklama=aciklama,
        para_birimi=para_birimi,
        doviz_tutar=doviz_tutar,
        kur=kur,
    )
    if tarih is not None:
        hareket.tarih = tarih
    session.add(hareket)
    await session.flush()
    if commit:
        await session.commit()
    return hareket


async def get_bakiye(session: AsyncSession, cari_id: uuid.UUID) -> Decimal:
    signed = case((CariHareket.tip == "borc", CariHareket.tutar), else_=-CariHareket.tutar)
    total = await session.scalar(
        select(func.coalesce(func.sum(signed), 0)).where(CariHareket.cari_id == cari_id)
    )
    return Decimal(total)


async def get_bakiyeler(session: AsyncSession, cari_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, Decimal]:
    ids = list(cari_ids)
    if not ids:
        return {}
    signed = case((CariHareket.tip == "borc", CariHareket.tutar), else_=-CariHareket.tutar)
    result = await session.execute(
        select(CariHareket.cari_id, func.coalesce(func.sum(signed), 0))
        .where(CariHareket.cari_id.in_(ids))
        .group_by(CariHareket.cari_id)
    )
    toplamlar = {cari_id: Decimal(total) for cari_id, total in result.all()}
    return {cari_id: toplamlar.get(cari_id, ZERO) for cari_id in ids}


async def get_doviz_bakiye(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    cari_id: uuid.UUID,
    tarih: date,
    *,
    tcmb: TcmbClient | None = None,
) -> DovizBakiyeSonuc:
    doviz_tutar = func.coalesce(CariHareket.doviz_tutar, CariHareket.tutar)
    signed_doviz = case((CariHareket.tip == "borc", doviz_tutar), else_=-doviz_tutar)
    signed_tl = case((CariHareket.tip == "borc", CariHareket.tutar), else_=-CariHareket.tutar)
    result = await session.execute(
        select(
            CariHareket.para_birimi,
            func.coalesce(func.sum(signed_doviz), 0),
            func.coalesce(func.sum(signed_tl), 0),
        )
        .where(CariHareket.cari_id == cari_id)
        .group_by(CariHareket.para_birimi)
        .order_by(CariHareket.para_birimi)
    )
    satirlar: list[DovizSatir] = []
    eksik: list[str] = []
    toplam_fark = ZERO
    tl_bakiye = ZERO
    for kod, toplam_doviz, toplam_tl in result.all():
        doviz_bakiye = Decimal(toplam_doviz)
        kayitli_tl = _tl(Decimal(toplam_tl))
        tl_bakiye += kayitli_tl
        if doviz_bakiye == ZERO and kayitli_tl == ZERO:
            continue
        kur: Decimal | None = Decimal(1)
        kur_kaynak: str | None = doviz_service.KAYNAK_SABIT
        kur_tarihi: date | None = tarih
        if kod != TRY and doviz_bakiye != ZERO:
            try:
                kur, kur_kaynak, kur_tarihi = await doviz_service.kur_getir(
                    session, tenant_id, tarih, kod, DEGERLEME_TUR, tcmb=tcmb
                )
            except DovizError:
                kur, kur_kaynak, kur_tarihi = None, None, None
                eksik.append(kod)
        guncel_tl: Decimal | None = None
        kur_farki: Decimal | None = None
        if doviz_bakiye == ZERO:
            guncel_tl = ZERO
            kur_farki = _tl(-kayitli_tl)
            toplam_fark += kur_farki
        elif kur is not None:
            guncel_tl = _tl(doviz_bakiye * kur)
            kur_farki = guncel_tl - kayitli_tl
            toplam_fark += kur_farki
        satirlar.append(
            DovizSatir(
                para_birimi=kod,
                doviz_bakiye=doviz_bakiye,
                kayitli_tl=kayitli_tl,
                kur=kur,
                kur_kaynak=kur_kaynak,
                kur_tarihi=kur_tarihi,
                guncel_tl=guncel_tl,
                kur_farki=kur_farki,
            )
        )
    return DovizBakiyeSonuc(
        cari_id=cari_id,
        tarih=tarih,
        tl_bakiye=_tl(tl_bakiye),
        toplam_kur_farki=_tl(toplam_fark),
        eksik_kurlar=eksik,
        bakiyeler=satirlar,
    )
