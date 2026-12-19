from __future__ import annotations

import uuid
from collections.abc import Iterable
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.zaman import bugun_istanbul
from app.modules.cari.models import Cari
from app.modules.cari_hareket.service import add_hareket
from app.modules.doviz import service as doviz_service
from app.modules.kasa.models import Hesap, HesapHareket
from app.modules.muhasebe import oto
from app.modules.muhasebe import service as muhasebe_service

TL_KUANTUM = Decimal("0.01")
KASA_KUR_TURU = "doviz_alis"
KASA_ACIKLAMA_ETIKET = {"tahsilat": "Tahsilat", "odeme": "Ödeme"}


class NotFoundError(Exception):
    pass


class IdempotensCatisma(muhasebe_service.StateError):
    pass


async def get_hesap_bakiye(session: AsyncSession, hesap_id: uuid.UUID) -> Decimal:
    signed = case((HesapHareket.tip == "giris", HesapHareket.tutar), else_=-HesapHareket.tutar)
    total = await session.scalar(
        select(func.coalesce(func.sum(signed), 0)).where(HesapHareket.hesap_id == hesap_id)
    )
    return Decimal(total)


async def get_hesap_bakiyeler(session: AsyncSession, hesap_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, Decimal]:
    ids = list(hesap_ids)
    if not ids:
        return {}
    signed = case((HesapHareket.tip == "giris", HesapHareket.tutar), else_=-HesapHareket.tutar)
    result = await session.execute(
        select(HesapHareket.hesap_id, func.coalesce(func.sum(signed), 0))
        .where(HesapHareket.hesap_id.in_(ids))
        .group_by(HesapHareket.hesap_id)
    )
    toplamlar = {hesap_id: Decimal(total) for hesap_id, total in result.all()}
    return {hesap_id: toplamlar.get(hesap_id, Decimal(0)) for hesap_id in ids}


async def _kur_ve_tl(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    hesap: Hesap,
    tutar: Decimal,
    kur: Decimal | None,
    gun: date,
) -> tuple[Decimal, Decimal]:
    if hesap.para_birimi == doviz_service.TRY:
        if kur is not None and Decimal(kur) != 1:
            raise ValueError("TL hesapta kur girilemez")
        return Decimal(1), tutar
    if kur is None:
        kur, _, _ = await doviz_service.kur_getir(session, tenant_id, gun, hesap.para_birimi, KASA_KUR_TURU)
    tl = (tutar * Decimal(kur)).quantize(TL_KUANTUM, rounding=ROUND_HALF_UP)
    if tl <= 0:
        raise ValueError("TL karşılığı sıfır olamaz")
    return Decimal(kur), tl


class _MevcutHareket(Exception):
    def __init__(self, hareket: HesapHareket) -> None:
        self.hareket = hareket


def _icerik_kontrol(
    mevcut: HesapHareket, hesap_id: uuid.UUID, cari_id: uuid.UUID, tutar: Decimal, hesap_tip: str
) -> None:
    if (mevcut.hesap_id, mevcut.cari_id, mevcut.tip, mevcut.tutar) != (hesap_id, cari_id, hesap_tip, Decimal(tutar)):
        raise IdempotensCatisma("Aynı işlem kimliği farklı içerikle kullanıldı")


async def _istemci_hareketi(session: AsyncSession, tenant_id: uuid.UUID, istemci_id: uuid.UUID) -> HesapHareket | None:
    return await session.scalar(
        select(HesapHareket).where(HesapHareket.tenant_id == tenant_id, HesapHareket.istemci_id == istemci_id)
    )


async def _hareket(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    hesap_id: uuid.UUID,
    cari_id: uuid.UUID,
    tutar: Decimal,
    hesap_tip: str,
    cari_tip: str,
    kaynak_tip: str,
    tarih: datetime | None,
    aciklama: str | None,
    kur: Decimal | None,
    istemci_id: uuid.UUID | None,
) -> tuple[HesapHareket, Hesap]:
    tutar = Decimal(tutar)
    if tutar <= 0:
        raise ValueError("tutar pozitif olmalı")
    hesap = await session.get(Hesap, hesap_id)
    if hesap is None:
        raise NotFoundError("Hesap bulunamadı")
    if await session.get(Cari, cari_id) is None:
        raise NotFoundError("Cari bulunamadı")
    if aciklama is None or not aciklama.strip():
        aciklama = f"{KASA_ACIKLAMA_ETIKET[kaynak_tip]} – {hesap.ad}"
    gun = tarih.date() if tarih else bugun_istanbul()
    kur_degeri, tutar_tl = await _kur_ve_tl(session, tenant_id, hesap, tutar, kur, gun)
    hareket = HesapHareket(
        tenant_id=tenant_id,
        hesap_id=hesap_id,
        tip=hesap_tip,
        tutar=tutar,
        cari_id=cari_id,
        aciklama=aciklama,
        kur=kur_degeri,
        tutar_tl=tutar_tl,
        istemci_id=istemci_id,
    )
    if tarih is not None:
        hareket.tarih = tarih
    if istemci_id is None:
        session.add(hareket)
        await session.flush()
    else:
        try:
            async with session.begin_nested():
                session.add(hareket)
                await session.flush()
        except IntegrityError:
            mevcut = await _istemci_hareketi(session, tenant_id, istemci_id)
            if mevcut is None:
                raise
            raise _MevcutHareket(mevcut)
    await add_hareket(
        session,
        tenant_id,
        cari_id,
        cari_tip,
        tutar_tl,
        kaynak_tip=kaynak_tip,
        kaynak_id=hareket.id,
        tarih=tarih,
        aciklama=aciklama,
        para_birimi=hesap.para_birimi,
        doviz_tutar=tutar,
        kur=kur_degeri,
    )
    return hareket, hesap


async def _kaydet(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    hesap_id: uuid.UUID,
    cari_id: uuid.UUID,
    tutar: Decimal,
    tarih: datetime | None,
    aciklama: str | None,
    commit: bool,
    kur: Decimal | None,
    istemci_id: uuid.UUID | None,
    *,
    giris: bool,
) -> tuple[HesapHareket, bool]:
    hesap_tip = "giris" if giris else "cikis"
    if istemci_id is not None:
        mevcut = await _istemci_hareketi(session, tenant_id, istemci_id)
        if mevcut is not None:
            _icerik_kontrol(mevcut, hesap_id, cari_id, tutar, hesap_tip)
            return mevcut, False
    await muhasebe_service.donem_kontrol(
        session,
        tenant_id,
        tarih.date() if tarih else bugun_istanbul(),
        "Dönem kilitli: bu hareketin tarihi kapatılmış bir döneme düşüyor. Kayıt için önce dönem kilidini açın.",
    )
    try:
        hareket, hesap = await _hareket(
            session,
            tenant_id,
            hesap_id,
            cari_id,
            tutar,
            "giris" if giris else "cikis",
            "alacak" if giris else "borc",
            "tahsilat" if giris else "odeme",
            tarih,
            aciklama,
            kur,
            istemci_id,
        )
    except _MevcutHareket as exc:
        _icerik_kontrol(exc.hareket, hesap_id, cari_id, tutar, hesap_tip)
        return exc.hareket, False
    fis = oto.tahsilat_fisi if giris else oto.odeme_fisi
    await fis(
        session,
        tenant_id,
        hesap,
        cari_id,
        hareket.tutar_tl,
        tarih.date() if tarih else bugun_istanbul(),
        hareket.id,
    )
    if commit:
        await session.commit()
    return hareket, True


async def tahsilat_kaydet(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    hesap_id: uuid.UUID,
    cari_id: uuid.UUID,
    tutar: Decimal,
    tarih: datetime | None = None,
    aciklama: str | None = None,
    commit: bool = False,
    *,
    kur: Decimal | None = None,
    istemci_id: uuid.UUID | None = None,
) -> tuple[HesapHareket, bool]:
    return await _kaydet(
        session, tenant_id, hesap_id, cari_id, tutar, tarih, aciklama, commit, kur, istemci_id, giris=True
    )


async def odeme_kaydet(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    hesap_id: uuid.UUID,
    cari_id: uuid.UUID,
    tutar: Decimal,
    tarih: datetime | None = None,
    aciklama: str | None = None,
    commit: bool = False,
    *,
    kur: Decimal | None = None,
    istemci_id: uuid.UUID | None = None,
) -> tuple[HesapHareket, bool]:
    return await _kaydet(
        session, tenant_id, hesap_id, cari_id, tutar, tarih, aciklama, commit, kur, istemci_id, giris=False
    )


async def tahsilat(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    hesap_id: uuid.UUID,
    cari_id: uuid.UUID,
    tutar: Decimal,
    tarih: datetime | None = None,
    aciklama: str | None = None,
    commit: bool = False,
    *,
    kur: Decimal | None = None,
) -> HesapHareket:
    hareket, _ = await tahsilat_kaydet(session, tenant_id, hesap_id, cari_id, tutar, tarih, aciklama, commit, kur=kur)
    return hareket


async def odeme(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    hesap_id: uuid.UUID,
    cari_id: uuid.UUID,
    tutar: Decimal,
    tarih: datetime | None = None,
    aciklama: str | None = None,
    commit: bool = False,
    *,
    kur: Decimal | None = None,
) -> HesapHareket:
    hareket, _ = await odeme_kaydet(session, tenant_id, hesap_id, cari_id, tutar, tarih, aciklama, commit, kur=kur)
    return hareket
