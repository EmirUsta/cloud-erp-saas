from __future__ import annotations

import uuid
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.zaman import bugun_istanbul
from app.modules.cari.models import Cari
from app.modules.cari_hareket.service import add_hareket
from app.modules.cek import muhasebe as cek_muhasebe
from app.modules.cek.models import CekHareket, CekSenet
from app.modules.cek.schemas import CekCreate
from app.modules.kasa.models import Hesap, HesapHareket
from app.modules.muhasebe import service as muhasebe_service

ALINAN_TURLER = frozenset({"alinan_cek", "alacak_senedi"})
VERILEN_TURLER = frozenset({"verilen_cek", "borc_senedi"})
CARI_TIP_GIRIS_ALINAN = "alacak"
CARI_TIP_GIRIS_VERILEN = "borc"
CARI_TIP_ODEME = "borc"
CARI_TIP_KARSILIKSIZ = "borc"
CARI_TIP_IPTAL_ALINAN = "borc"
CARI_TIP_IPTAL_VERILEN = "alacak"
ACIK_DURUMLAR = ("portfoy", "tahsilde")


class NotFoundError(Exception):
    pass


class StateError(Exception):
    pass


async def _donem_kontrolu(session: AsyncSession, tenant_id: uuid.UUID, gun: date) -> None:
    await muhasebe_service.donem_kontrol(
        session,
        tenant_id,
        gun,
        "Dönem kilitli: bu çek işleminin tarihi kapatılmış bir döneme düşüyor. İşlem için önce dönem kilidini açın.",
    )


def _gun(tarih: date | None) -> tuple[date, datetime]:
    gun = tarih or bugun_istanbul()
    return gun, datetime.combine(gun, time.min, tzinfo=timezone.utc)


async def _cek_getir(session: AsyncSession, cek_id: uuid.UUID) -> CekSenet:
    cek = await session.get(CekSenet, cek_id)
    if cek is None:
        raise NotFoundError("Çek bulunamadı")
    return cek


async def _cari_kontrol(session: AsyncSession, cari_id: uuid.UUID) -> None:
    if await session.get(Cari, cari_id) is None:
        raise NotFoundError("Cari bulunamadı")


async def _hesap_getir(session: AsyncSession, hesap_id: uuid.UUID) -> Hesap:
    hesap = await session.get(Hesap, hesap_id)
    if hesap is None:
        raise NotFoundError("Hesap bulunamadı")
    return hesap


def _alinan_kontrol(cek: CekSenet) -> None:
    if cek.tur not in ALINAN_TURLER:
        raise StateError("İşlem yalnızca alınan çek/senet için geçerli")


def _verilen_kontrol(cek: CekSenet) -> None:
    if cek.tur not in VERILEN_TURLER:
        raise StateError("İşlem yalnızca verilen çek/senet için geçerli")


def _gecis_kontrol(cek: CekSenet, izinli: tuple[str, ...], yeni: str) -> None:
    if cek.durum not in izinli:
        raise StateError(f"Geçersiz durum geçişi: {cek.durum} -> {yeni}")


async def _gecis_yaz(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    cek: CekSenet,
    yeni: str,
    tarih: datetime,
    aciklama: str,
    ilgili_cari_id: uuid.UUID | None = None,
    kasa_hareket_id: uuid.UUID | None = None,
) -> CekHareket:
    eski = cek.durum
    cek.durum = yeni
    hareket = CekHareket(
        tenant_id=tenant_id,
        cek_id=cek.id,
        eski_durum=eski,
        yeni_durum=yeni,
        tarih=tarih,
        aciklama=aciklama,
        ilgili_cari_id=ilgili_cari_id,
        kasa_hareket_id=kasa_hareket_id,
    )
    session.add(hareket)
    await session.flush()
    return hareket


async def _kasa_hareketi_yaz(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    hesap: Hesap,
    tip: str,
    cek: CekSenet,
    tarih: datetime,
    aciklama: str,
) -> HesapHareket:
    hareket = HesapHareket(
        tenant_id=tenant_id,
        hesap_id=hesap.id,
        tip=tip,
        tutar=cek.tutar,
        tarih=tarih,
        cari_id=cek.cari_id,
        aciklama=aciklama,
    )
    session.add(hareket)
    await session.flush()
    return hareket


async def olustur(session: AsyncSession, tenant_id: uuid.UUID, data: CekCreate) -> CekSenet:
    gun, gun_dt = _gun(data.tarih)
    await _donem_kontrolu(session, tenant_id, gun)
    await _cari_kontrol(session, data.cari_id)
    ayar = await cek_muhasebe.ayar_getir(session, tenant_id)
    tutar = Decimal(data.tutar)
    kalemler = cek_muhasebe.giris_kalemleri(ayar, data.tur.value, tutar) if ayar is not None else None
    if kalemler is not None:
        await cek_muhasebe.hesap_kontrol(session, tenant_id, kalemler)
    cek = CekSenet(
        tenant_id=tenant_id,
        tur=data.tur.value,
        no=data.no,
        banka_adi=data.banka_adi,
        sube=data.sube,
        hesap_no=data.hesap_no,
        kesideci=data.kesideci,
        duzenleyen=data.duzenleyen,
        vade=data.vade,
        tutar=tutar,
        para_birimi=data.para_birimi,
        cari_id=data.cari_id,
        durum="portfoy",
    )
    session.add(cek)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise StateError("Çek zaten kayıtlı") from exc
    aciklama = f"Çek girişi {data.no}"
    hareket = CekHareket(
        tenant_id=tenant_id,
        cek_id=cek.id,
        eski_durum=None,
        yeni_durum="portfoy",
        tarih=gun_dt,
        aciklama=aciklama,
        ilgili_cari_id=cek.cari_id,
    )
    session.add(hareket)
    await session.flush()
    cari_tip = CARI_TIP_GIRIS_ALINAN if data.tur.value in ALINAN_TURLER else CARI_TIP_GIRIS_VERILEN
    await add_hareket(
        session,
        tenant_id,
        cek.cari_id,
        cari_tip,
        tutar,
        kaynak_tip="cek_giris",
        kaynak_id=hareket.id,
        tarih=gun_dt,
        aciklama=aciklama,
    )
    await cek_muhasebe.fis_yaz(session, tenant_id, ayar, gun, aciklama, kalemler, cek_muhasebe.KAYNAK_CEK, hareket.id)
    return cek


async def tahsil(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    cek_id: uuid.UUID,
    hesap_id: uuid.UUID,
    tarih: date | None = None,
) -> CekSenet:
    cek = await _cek_getir(session, cek_id)
    _alinan_kontrol(cek)
    _gecis_kontrol(cek, ACIK_DURUMLAR, "tahsil_edildi")
    hesap = await _hesap_getir(session, hesap_id)
    gun, gun_dt = _gun(tarih)
    await _donem_kontrolu(session, tenant_id, gun)
    ayar = await cek_muhasebe.ayar_getir(session, tenant_id)
    kalemler = cek_muhasebe.tahsil_kalemleri(ayar, hesap, cek.tur, cek.tutar) if ayar is not None else None
    if kalemler is not None:
        await cek_muhasebe.hesap_kontrol(session, tenant_id, kalemler)
    aciklama = f"Çek tahsili {cek.no}"
    kasa = await _kasa_hareketi_yaz(session, tenant_id, hesap, "giris", cek, gun_dt, aciklama)
    await _gecis_yaz(session, tenant_id, cek, "tahsil_edildi", gun_dt, aciklama, cek.cari_id, kasa.id)
    await cek_muhasebe.fis_yaz(session, tenant_id, ayar, gun, aciklama, kalemler, cek_muhasebe.KAYNAK_TAHSILAT, kasa.id)
    return cek


async def ciro(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    cek_id: uuid.UUID,
    cari_id: uuid.UUID,
    tarih: date | None = None,
) -> CekSenet:
    cek = await _cek_getir(session, cek_id)
    _alinan_kontrol(cek)
    _gecis_kontrol(cek, ("portfoy",), "ciro_edildi")
    await _cari_kontrol(session, cari_id)
    gun, gun_dt = _gun(tarih)
    await _donem_kontrolu(session, tenant_id, gun)
    ayar = await cek_muhasebe.ayar_getir(session, tenant_id)
    kalemler = cek_muhasebe.ciro_kalemleri(ayar, cek.tur, cek.tutar) if ayar is not None else None
    if kalemler is not None:
        await cek_muhasebe.hesap_kontrol(session, tenant_id, kalemler)
    aciklama = f"Çek cirosu {cek.no}"
    hareket = await _gecis_yaz(session, tenant_id, cek, "ciro_edildi", gun_dt, aciklama, cari_id)
    await add_hareket(
        session,
        tenant_id,
        cari_id,
        CARI_TIP_ODEME,
        cek.tutar,
        kaynak_tip="cek_ciro",
        kaynak_id=hareket.id,
        tarih=gun_dt,
        aciklama=aciklama,
    )
    await cek_muhasebe.fis_yaz(session, tenant_id, ayar, gun, aciklama, kalemler, cek_muhasebe.KAYNAK_CEK, hareket.id)
    return cek


async def karsiliksiz(
    session: AsyncSession, tenant_id: uuid.UUID, cek_id: uuid.UUID, tarih: date | None = None
) -> CekSenet:
    cek = await _cek_getir(session, cek_id)
    _alinan_kontrol(cek)
    _gecis_kontrol(cek, ACIK_DURUMLAR, "karsiliksiz")
    gun, gun_dt = _gun(tarih)
    await _donem_kontrolu(session, tenant_id, gun)
    ayar = await cek_muhasebe.ayar_getir(session, tenant_id)
    kalemler = cek_muhasebe.karsiliksiz_kalemleri(ayar, cek.tur, cek.tutar) if ayar is not None else None
    if kalemler is not None:
        await cek_muhasebe.hesap_kontrol(session, tenant_id, kalemler)
    aciklama = f"Karşılıksız çek {cek.no}"
    hareket = await _gecis_yaz(session, tenant_id, cek, "karsiliksiz", gun_dt, aciklama, cek.cari_id)
    await add_hareket(
        session,
        tenant_id,
        cek.cari_id,
        CARI_TIP_KARSILIKSIZ,
        cek.tutar,
        kaynak_tip="cek_karsiliksiz",
        kaynak_id=hareket.id,
        tarih=gun_dt,
        aciklama=aciklama,
    )
    await cek_muhasebe.fis_yaz(session, tenant_id, ayar, gun, aciklama, kalemler, cek_muhasebe.KAYNAK_CEK, hareket.id)
    return cek


async def ode(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    cek_id: uuid.UUID,
    hesap_id: uuid.UUID,
    tarih: date | None = None,
) -> CekSenet:
    cek = await _cek_getir(session, cek_id)
    _verilen_kontrol(cek)
    _gecis_kontrol(cek, ("portfoy",), "odendi")
    hesap = await _hesap_getir(session, hesap_id)
    gun, gun_dt = _gun(tarih)
    await _donem_kontrolu(session, tenant_id, gun)
    ayar = await cek_muhasebe.ayar_getir(session, tenant_id)
    kalemler = cek_muhasebe.ode_kalemleri(ayar, hesap, cek.tur, cek.tutar) if ayar is not None else None
    if kalemler is not None:
        await cek_muhasebe.hesap_kontrol(session, tenant_id, kalemler)
    aciklama = f"Çek ödemesi {cek.no}"
    kasa = await _kasa_hareketi_yaz(session, tenant_id, hesap, "cikis", cek, gun_dt, aciklama)
    await _gecis_yaz(session, tenant_id, cek, "odendi", gun_dt, aciklama, cek.cari_id, kasa.id)
    await cek_muhasebe.fis_yaz(session, tenant_id, ayar, gun, aciklama, kalemler, cek_muhasebe.KAYNAK_ODEME, kasa.id)
    return cek


async def iptal(
    session: AsyncSession, tenant_id: uuid.UUID, cek_id: uuid.UUID, tarih: date | None = None
) -> CekSenet:
    cek = await _cek_getir(session, cek_id)
    _gecis_kontrol(cek, ("portfoy",), "iptal")
    giris = (
        await session.scalars(
            select(CekHareket)
            .where(CekHareket.cek_id == cek.id, CekHareket.eski_durum.is_(None))
            .order_by(CekHareket.created_at, CekHareket.id)
            .limit(1)
        )
    ).first()
    if giris is None:
        raise StateError("Çek giriş hareketi bulunamadı")
    gun, gun_dt = _gun(tarih)
    await _donem_kontrolu(session, tenant_id, gun)
    aciklama = f"Çek iptali {cek.no}"
    await _gecis_yaz(session, tenant_id, cek, "iptal", gun_dt, aciklama, cek.cari_id)
    cari_tip = CARI_TIP_IPTAL_ALINAN if cek.tur in ALINAN_TURLER else CARI_TIP_IPTAL_VERILEN
    await add_hareket(
        session,
        tenant_id,
        cek.cari_id,
        cari_tip,
        cek.tutar,
        kaynak_tip="cek_iptal",
        kaynak_id=giris.id,
        tarih=gun_dt,
        aciklama=aciklama,
    )
    await cek_muhasebe.giris_fisi_ters_cevir(session, tenant_id, giris.id, gun)
    return cek


async def listele(
    session: AsyncSession,
    tur: str | None = None,
    durum: str | None = None,
    vade_bas: date | None = None,
    vade_bit: date | None = None,
    cari_id: uuid.UUID | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[CekSenet]:
    stmt = select(CekSenet).order_by(CekSenet.vade, CekSenet.created_at, CekSenet.id).limit(limit).offset(offset)
    if tur is not None:
        stmt = stmt.where(CekSenet.tur == tur)
    if durum is not None:
        stmt = stmt.where(CekSenet.durum == durum)
    if vade_bas is not None:
        stmt = stmt.where(CekSenet.vade >= vade_bas)
    if vade_bit is not None:
        stmt = stmt.where(CekSenet.vade <= vade_bit)
    if cari_id is not None:
        stmt = stmt.where(CekSenet.cari_id == cari_id)
    return list((await session.scalars(stmt)).all())


async def detay(session: AsyncSession, cek_id: uuid.UUID) -> tuple[CekSenet, list[CekHareket]]:
    cek = await _cek_getir(session, cek_id)
    hareketler = list(
        (
            await session.scalars(
                select(CekHareket)
                .where(CekHareket.cek_id == cek_id)
                .order_by(CekHareket.created_at, CekHareket.id)
            )
        ).all()
    )
    return cek, hareketler


async def vade_raporu(session: AsyncSession, gun: int) -> tuple[date, date, list[CekSenet], list[tuple[str, int, Decimal]]]:
    bugun = bugun_istanbul()
    bit = bugun + timedelta(days=gun)
    kalemler = list(
        (
            await session.scalars(
                select(CekSenet)
                .where(CekSenet.durum.in_(ACIK_DURUMLAR), CekSenet.vade <= bit)
                .order_by(CekSenet.vade, CekSenet.created_at, CekSenet.id)
            )
        ).all()
    )
    rows = (
        await session.execute(
            select(CekSenet.tur, func.count(CekSenet.id), func.sum(CekSenet.tutar))
            .where(CekSenet.durum.in_(ACIK_DURUMLAR), CekSenet.vade <= bit)
            .group_by(CekSenet.tur)
            .order_by(CekSenet.tur)
        )
    ).all()
    toplamlar = [(tur, int(adet), Decimal(toplam)) for tur, adet, toplam in rows]
    return bugun, bit, kalemler, toplamlar
