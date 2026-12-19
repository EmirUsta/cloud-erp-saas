from __future__ import annotations

import uuid
from collections.abc import Mapping, Sequence
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.zaman import bugun_istanbul
from app.modules.muhasebe.models import (
    KAYNAK_TIPLERI,
    FisSayac,
    MuhasebeAyar,
    MuhasebeHesap,
    YevmiyeFis,
    YevmiyeKalem,
)
from app.modules.muhasebe.sablon import SABLON, VARSAYILAN_AYARLAR
from app.modules.muhasebe.schemas import AyarUpdate, FisKalemIn, HesapCreate, HesapUpdate

ZERO = Decimal("0")
AYAR_KOD_ALANLARI = (
    "satis_hesabi",
    "alis_hesabi",
    "alici_hesabi",
    "satici_hesabi",
    "hesaplanan_kdv",
    "indirilecek_kdv",
)


class NotFoundError(Exception):
    pass


class StateError(Exception):
    pass


async def _ayar_ekle(session: AsyncSession, tenant_id: uuid.UUID) -> bool:
    result = await session.execute(
        pg_insert(MuhasebeAyar)
        .values(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            kasa_banka_hesap_esleme={},
            **VARSAYILAN_AYARLAR,
        )
        .on_conflict_do_nothing(constraint="uq_muhasebe_ayarlari_tenant")
    )
    return result.rowcount == 1


async def ayar_getir(session: AsyncSession, tenant_id: uuid.UUID) -> MuhasebeAyar | None:
    return (
        await session.scalars(
            select(MuhasebeAyar)
            .where(MuhasebeAyar.tenant_id == tenant_id)
            .execution_options(populate_existing=True)
        )
    ).first()


async def ayar_al(session: AsyncSession, tenant_id: uuid.UUID) -> MuhasebeAyar:
    ayar = await ayar_getir(session, tenant_id)
    if ayar is None:
        await _ayar_ekle(session, tenant_id)
        ayar = await ayar_getir(session, tenant_id)
    assert ayar is not None
    return ayar


async def baslat(session: AsyncSession, tenant_id: uuid.UUID, commit: bool = False) -> tuple[int, bool]:
    await session.execute(
        pg_insert(MuhasebeHesap)
        .values(
            [
                {
                    "id": uuid.uuid4(),
                    "tenant_id": tenant_id,
                    "kod": kod,
                    "ad": ad,
                    "tip": tip,
                    "ust_kod": None,
                    "aktif": True,
                    "sistem": True,
                }
                for kod, ad, tip in SABLON
            ]
        )
        .on_conflict_do_nothing(constraint="uq_muhasebe_hesaplar_tenant_kod")
    )
    ayar_olusturuldu = await _ayar_ekle(session, tenant_id)
    await session.flush()
    if commit:
        await session.commit()
    hesap_sayisi = len(await hesap_listele(session, tenant_id))
    return hesap_sayisi, ayar_olusturuldu


async def hesap_listele(
    session: AsyncSession, tenant_id: uuid.UUID, aktif: bool | None = None
) -> list[MuhasebeHesap]:
    stmt = select(MuhasebeHesap).where(MuhasebeHesap.tenant_id == tenant_id).order_by(MuhasebeHesap.kod)
    if aktif is not None:
        stmt = stmt.where(MuhasebeHesap.aktif == aktif)
    return list((await session.scalars(stmt)).all())


async def hesap_getir(session: AsyncSession, tenant_id: uuid.UUID, kod: str) -> MuhasebeHesap:
    hesap = (
        await session.scalars(
            select(MuhasebeHesap)
            .where(MuhasebeHesap.tenant_id == tenant_id, MuhasebeHesap.kod == kod)
            .execution_options(populate_existing=True)
        )
    ).first()
    if hesap is None:
        raise NotFoundError("Hesap bulunamadı")
    return hesap


async def _aktif_hesap_kontrol(session: AsyncSession, tenant_id: uuid.UUID, kod: str) -> None:
    hesap = (
        await session.scalars(
            select(MuhasebeHesap).where(MuhasebeHesap.tenant_id == tenant_id, MuhasebeHesap.kod == kod)
        )
    ).first()
    if hesap is None:
        raise ValueError(f"Hesap bulunamadı: {kod}")
    if not hesap.aktif:
        raise ValueError(f"Hesap pasif: {kod}")


async def hesap_ekle(
    session: AsyncSession, tenant_id: uuid.UUID, data: HesapCreate, commit: bool = False
) -> MuhasebeHesap:
    mevcut = (
        await session.scalars(
            select(MuhasebeHesap.id).where(MuhasebeHesap.tenant_id == tenant_id, MuhasebeHesap.kod == data.kod)
        )
    ).first()
    if mevcut is not None:
        raise StateError("Hesap kodu zaten var")
    if data.ust_kod is not None:
        ust = (
            await session.scalars(
                select(MuhasebeHesap.id).where(
                    MuhasebeHesap.tenant_id == tenant_id, MuhasebeHesap.kod == data.ust_kod
                )
            )
        ).first()
        if ust is None:
            raise ValueError("Üst hesap bulunamadı")
    hesap = MuhasebeHesap(
        tenant_id=tenant_id,
        kod=data.kod,
        ad=data.ad,
        tip=data.tip,
        ust_kod=data.ust_kod,
        aktif=True,
        sistem=False,
    )
    session.add(hesap)
    try:
        await session.flush()
    except IntegrityError:
        raise StateError("Hesap kodu zaten var")
    if commit:
        await session.commit()
    return hesap


async def hesap_guncelle(
    session: AsyncSession, tenant_id: uuid.UUID, kod: str, data: HesapUpdate, commit: bool = False
) -> MuhasebeHesap:
    hesap = await hesap_getir(session, tenant_id, kod)
    if hesap.sistem:
        raise StateError("Sistem hesabı değiştirilemez")
    for alan, deger in data.model_dump(exclude_unset=True).items():
        if deger is not None:
            setattr(hesap, alan, deger)
    await session.flush()
    if commit:
        await session.commit()
    return hesap


async def ayar_guncelle(
    session: AsyncSession, tenant_id: uuid.UUID, data: AyarUpdate, commit: bool = False
) -> MuhasebeAyar:
    ayar = await ayar_al(session, tenant_id)
    for alan, deger in data.model_dump(exclude_unset=True, exclude={"kasa_banka_hesap_esleme"}).items():
        if deger is None:
            continue
        await _aktif_hesap_kontrol(session, tenant_id, deger)
        setattr(ayar, alan, deger)
    if data.kasa_banka_hesap_esleme is not None:
        for kod in data.kasa_banka_hesap_esleme.values():
            await _aktif_hesap_kontrol(session, tenant_id, kod)
        ayar.kasa_banka_hesap_esleme = dict(data.kasa_banka_hesap_esleme)
    await session.flush()
    if commit:
        await session.commit()
    return ayar


async def kilit_guncelle(
    session: AsyncSession, tenant_id: uuid.UUID, tarih: date | None, commit: bool = False
) -> MuhasebeAyar:
    ayar = await ayar_al(session, tenant_id)
    ayar.kilit_tarihi = tarih
    await session.flush()
    if commit:
        await session.commit()
    return ayar


async def donem_kontrol(
    session: AsyncSession, tenant_id: uuid.UUID, tarih: date, mesaj: str | None = None
) -> None:
    kilit = await session.scalar(
        select(MuhasebeAyar.kilit_tarihi).where(MuhasebeAyar.tenant_id == tenant_id)
    )
    if kilit is not None and tarih <= kilit:
        raise StateError(mesaj or f"Dönem kilitli: {kilit} tarihine kadar fiş eklenemez")


async def _donem_kontrol(session: AsyncSession, tenant_id: uuid.UUID, tarih: date) -> None:
    await donem_kontrol(session, tenant_id, tarih)


async def _hesaplari_coz(
    session: AsyncSession, tenant_id: uuid.UUID, kodlar: set[str], aktiflik_kontrol: bool
) -> dict[str, MuhasebeHesap]:
    rows = (
        await session.scalars(
            select(MuhasebeHesap).where(MuhasebeHesap.tenant_id == tenant_id, MuhasebeHesap.kod.in_(kodlar))
        )
    ).all()
    by_kod = {hesap.kod: hesap for hesap in rows}
    for kod in sorted(kodlar):
        hesap = by_kod.get(kod)
        if hesap is None:
            raise ValueError(f"Hesap bulunamadı: {kod}")
        if aktiflik_kontrol and not hesap.aktif:
            raise ValueError(f"Hesap pasif: {kod}")
    return by_kod


async def _sonraki_fis_no(session: AsyncSession, tenant_id: uuid.UUID, yil: int) -> int:
    stmt = (
        pg_insert(FisSayac)
        .values(id=uuid.uuid4(), tenant_id=tenant_id, yil=yil, son_no=1)
        .on_conflict_do_update(constraint="uq_yevmiye_sayaclari", set_={"son_no": FisSayac.son_no + 1})
        .returning(FisSayac.son_no)
    )
    return (await session.execute(stmt)).scalar_one()


async def _fis_kaydet(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    tarih: date,
    aciklama: str | None,
    kalemler: Sequence[FisKalemIn | Mapping[str, Any]],
    kaynak_tip: str,
    kaynak_id: uuid.UUID | None,
    ters_fis_id: uuid.UUID | None,
    aktiflik_kontrol: bool,
) -> YevmiyeFis:
    if kaynak_tip not in KAYNAK_TIPLERI:
        raise ValueError(f"Geçersiz kaynak tipi: {kaynak_tip}")
    girdiler = [FisKalemIn.model_validate(kalem) for kalem in kalemler]
    if len(girdiler) < 2:
        raise ValueError("Fiş en az iki kalem içermeli")
    toplam_borc = sum((kalem.borc for kalem in girdiler), ZERO)
    toplam_alacak = sum((kalem.alacak for kalem in girdiler), ZERO)
    if toplam_borc != toplam_alacak:
        raise ValueError(f"Borç toplamı ({toplam_borc}) alacak toplamına ({toplam_alacak}) eşit değil")
    await _donem_kontrol(session, tenant_id, tarih)
    hesaplar = await _hesaplari_coz(
        session, tenant_id, {kalem.hesap_kod for kalem in girdiler}, aktiflik_kontrol
    )
    fis = YevmiyeFis(
        tenant_id=tenant_id,
        yil=tarih.year,
        fis_no=await _sonraki_fis_no(session, tenant_id, tarih.year),
        tarih=tarih,
        aciklama=aciklama,
        kaynak_tip=kaynak_tip,
        kaynak_id=kaynak_id,
        ters_fis_id=ters_fis_id,
        durum="kesin",
    )
    fis.kalemler = [
        YevmiyeKalem(
            tenant_id=tenant_id,
            sira=i,
            hesap_id=hesaplar[kalem.hesap_kod].id,
            borc=kalem.borc,
            alacak=kalem.alacak,
            aciklama=kalem.aciklama,
        )
        for i, kalem in enumerate(girdiler)
    ]
    session.add(fis)
    await session.flush()
    return fis


async def fis_olustur(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    tarih: date,
    aciklama: str | None,
    kalemler: Sequence[FisKalemIn | Mapping[str, Any]],
    kaynak_tip: str,
    kaynak_id: uuid.UUID | None = None,
    commit: bool = False,
) -> YevmiyeFis:
    fis = await _fis_kaydet(
        session,
        tenant_id,
        tarih,
        aciklama,
        kalemler,
        kaynak_tip,
        kaynak_id,
        ters_fis_id=None,
        aktiflik_kontrol=True,
    )
    if commit:
        await session.commit()
    return await fis_getir(session, tenant_id, fis.id)


async def fis_getir(session: AsyncSession, tenant_id: uuid.UUID, fis_id: uuid.UUID) -> YevmiyeFis:
    fis = (
        await session.scalars(
            select(YevmiyeFis)
            .where(YevmiyeFis.tenant_id == tenant_id, YevmiyeFis.id == fis_id)
            .execution_options(populate_existing=True)
        )
    ).first()
    if fis is None:
        raise NotFoundError("Fiş bulunamadı")
    return fis


async def fis_listele(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    tarih_bas: date | None = None,
    tarih_bit: date | None = None,
    kaynak_tip: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[YevmiyeFis]:
    stmt = (
        select(YevmiyeFis)
        .where(YevmiyeFis.tenant_id == tenant_id)
        .order_by(YevmiyeFis.tarih, YevmiyeFis.yil, YevmiyeFis.fis_no)
        .limit(limit)
        .offset(offset)
    )
    if tarih_bas is not None:
        stmt = stmt.where(YevmiyeFis.tarih >= tarih_bas)
    if tarih_bit is not None:
        stmt = stmt.where(YevmiyeFis.tarih <= tarih_bit)
    if kaynak_tip is not None:
        stmt = stmt.where(YevmiyeFis.kaynak_tip == kaynak_tip)
    return list((await session.scalars(stmt)).all())


async def fis_ters_cevir(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    fis_id: uuid.UUID,
    tarih: date | None = None,
    commit: bool = False,
) -> YevmiyeFis:
    orijinal = await fis_getir(session, tenant_id, fis_id)
    if orijinal.kaynak_tip == "iptal":
        raise ValueError("Ters fiş tekrar ters çevrilemez")
    ters_var = await session.scalar(
        select(YevmiyeFis.id).where(YevmiyeFis.tenant_id == tenant_id, YevmiyeFis.ters_fis_id == fis_id)
    )
    if ters_var is not None:
        raise StateError("Fiş zaten ters çevrilmiş")
    kalemler = [
        {
            "hesap_kod": kalem.hesap.kod,
            "borc": kalem.alacak,
            "alacak": kalem.borc,
            "aciklama": kalem.aciklama,
        }
        for kalem in orijinal.kalemler
    ]
    ters = await _fis_kaydet(
        session,
        tenant_id,
        tarih or bugun_istanbul(),
        f"Ters kayıt: fiş {orijinal.yil}/{orijinal.fis_no}",
        kalemler,
        "iptal",
        orijinal.id,
        ters_fis_id=orijinal.id,
        aktiflik_kontrol=False,
    )
    if commit:
        await session.commit()
    return await fis_getir(session, tenant_id, ters.id)
