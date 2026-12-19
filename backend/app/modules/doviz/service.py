from __future__ import annotations

import re
import uuid
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.doviz.errors import FirmaKuruNotFound, GecersizIstek, KurBulunamadi
from app.modules.doviz.models import DovizKuru, FirmaKuru
from app.modules.doviz.tcmb import TcmbBulten, TcmbClient

TRY = "TRY"
GERI_GUN = 7
KAYNAK_FIRMA = "firma"
KAYNAK_TCMB = "tcmb"
KAYNAK_SABIT = "sabit"
TURLER = frozenset({"doviz_alis", "doviz_satis", "efektif_alis", "efektif_satis"})
KUR_ALANLARI = ("birim", "doviz_alis", "doviz_satis", "efektif_alis", "efektif_satis")
KUR_BIRIM_KUANTUM = Decimal("0.000001")
ISO_KOD = re.compile(r"[A-Z]{3}")


def normalize_para_birimi(value: str) -> str:
    kod = value.strip().upper()
    if not ISO_KOD.fullmatch(kod):
        raise GecersizIstek("para_birimi ISO 4217 üç harfli kod olmalı")
    return kod


def _tur(tur: str) -> str:
    if tur not in TURLER:
        raise GecersizIstek(f"tur şunlardan biri olmalı: {sorted(TURLER)}")
    return tur


def _birim_bol(deger: Decimal, birim: int) -> Decimal:
    return (deger / Decimal(birim)).quantize(KUR_BIRIM_KUANTUM, rounding=ROUND_HALF_UP)


async def _tcmb_kayit_kaydet(session: AsyncSession, bulten: TcmbBulten) -> None:
    benzersiz = {k.para_birimi: k for k in bulten.kurlar}
    values = [
        {
            "id": uuid.uuid4(),
            "tarih": bulten.tarih,
            "para_birimi": kod,
            "birim": kur.birim,
            "doviz_alis": kur.doviz_alis,
            "doviz_satis": kur.doviz_satis,
            "efektif_alis": kur.efektif_alis,
            "efektif_satis": kur.efektif_satis,
            "kaynak": KAYNAK_TCMB,
        }
        for kod, kur in benzersiz.items()
    ]
    stmt = pg_insert(DovizKuru).values(values)
    stmt = stmt.on_conflict_do_update(
        constraint="uq_doviz_kurlari_tarih_pb_kaynak",
        set_={alan: stmt.excluded[alan] for alan in KUR_ALANLARI},
    )
    await session.execute(stmt)


async def _tcmb_kayitlari(session: AsyncSession, gun: date) -> list[DovizKuru]:
    result = await session.scalars(
        select(DovizKuru).where(DovizKuru.tarih == gun, DovizKuru.kaynak == KAYNAK_TCMB)
    )
    return list(result)


async def _gun_kurlari(
    session: AsyncSession, tcmb: TcmbClient, tarih: date
) -> tuple[date, list[DovizKuru]] | None:
    for fark in range(GERI_GUN + 1):
        gun = tarih - timedelta(days=fark)
        kayitlar = await _tcmb_kayitlari(session, gun)
        if not kayitlar:
            bulten = await tcmb.bulten_getir(gun)
            if bulten is None:
                continue
            await _tcmb_kayit_kaydet(session, bulten)
            if bulten.tarih != gun:
                continue
            kayitlar = await _tcmb_kayitlari(session, gun)
        return gun, kayitlar
    return None


async def kur_getir(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    tarih: date,
    para_birimi: str,
    tur: str = "doviz_satis",
    *,
    tcmb: TcmbClient | None = None,
) -> tuple[Decimal, str, date]:
    kod = normalize_para_birimi(para_birimi)
    tur = _tur(tur)
    if kod == TRY:
        return Decimal(1), KAYNAK_SABIT, tarih

    firma = await session.scalar(
        select(FirmaKuru).where(
            FirmaKuru.tenant_id == tenant_id,
            FirmaKuru.tarih == tarih,
            FirmaKuru.para_birimi == kod,
        )
    )
    if firma is not None:
        return firma.kur, KAYNAK_FIRMA, tarih

    bulunan = await _gun_kurlari(session, tcmb or TcmbClient.from_settings(), tarih)
    if bulunan is None:
        raise KurBulunamadi(f"{tarih} ve öncesi {GERI_GUN} gün için TCMB kuru bulunamadı")
    gun, kayitlar = bulunan
    kayit = next((k for k in kayitlar if k.para_birimi == kod), None)
    if kayit is None:
        raise KurBulunamadi(f"{kod} için TCMB {gun} bülteninde kur yok")
    deger = getattr(kayit, tur)
    if deger is None:
        raise KurBulunamadi(f"{kod} için {tur} kuru yayımlanmamış")
    return _birim_bol(deger, kayit.birim), KAYNAK_TCMB, gun


async def kurlar_getir(
    session: AsyncSession, tarih: date, *, tcmb: TcmbClient | None = None
) -> tuple[date, list[DovizKuru]]:
    bulunan = await _gun_kurlari(session, tcmb or TcmbClient.from_settings(), tarih)
    if bulunan is None:
        raise KurBulunamadi(f"{tarih} ve öncesi {GERI_GUN} gün için TCMB kuru bulunamadı")
    gun, kayitlar = bulunan
    return gun, sorted(kayitlar, key=lambda k: k.para_birimi)


async def tcmb_guncelle(
    session: AsyncSession, tarih: date, *, tcmb: TcmbClient | None = None
) -> tuple[date, int]:
    bulten = await (tcmb or TcmbClient.from_settings()).bulten_getir(tarih)
    if bulten is None:
        raise KurBulunamadi(f"TCMB {tarih} tarihinde bülten yayımlamadı")
    await _tcmb_kayit_kaydet(session, bulten)
    return bulten.tarih, len({k.para_birimi for k in bulten.kurlar})


async def firma_kurlari_listele(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    tarih: date | None = None,
    para_birimi: str | None = None,
) -> list[FirmaKuru]:
    stmt = select(FirmaKuru).where(FirmaKuru.tenant_id == tenant_id)
    if tarih is not None:
        stmt = stmt.where(FirmaKuru.tarih == tarih)
    if para_birimi is not None:
        stmt = stmt.where(FirmaKuru.para_birimi == normalize_para_birimi(para_birimi))
    result = await session.scalars(stmt.order_by(FirmaKuru.tarih.desc(), FirmaKuru.para_birimi))
    return list(result)


async def firma_kuru_getir(session: AsyncSession, tenant_id: uuid.UUID, kur_id: uuid.UUID) -> FirmaKuru:
    kayit = await session.scalar(
        select(FirmaKuru).where(FirmaKuru.id == kur_id, FirmaKuru.tenant_id == tenant_id)
    )
    if kayit is None:
        raise FirmaKuruNotFound("Firma kuru not found")
    return kayit


async def firma_kuru_olustur(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    tarih: date,
    para_birimi: str,
    kur: Decimal,
    aciklama: str | None,
) -> FirmaKuru:
    kod = normalize_para_birimi(para_birimi)
    if kod == TRY:
        raise GecersizIstek("TRY için firma kuru girilemez")
    kayit = FirmaKuru(
        tenant_id=tenant_id, tarih=tarih, para_birimi=kod, kur=kur, aciklama=aciklama
    )
    session.add(kayit)
    await session.flush()
    return kayit


async def firma_kuru_guncelle(session: AsyncSession, kayit: FirmaKuru, degisiklik: dict) -> FirmaKuru:
    if "kur" in degisiklik and degisiklik["kur"] is None:
        raise GecersizIstek("kur boş olamaz")
    for alan, deger in degisiklik.items():
        setattr(kayit, alan, deger)
    await session.flush()
    return kayit


async def firma_kuru_sil(session: AsyncSession, kayit: FirmaKuru) -> None:
    await session.delete(kayit)
    await session.flush()

