from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import case, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.money import ZERO, round_amount
from app.modules.kasa.models import Hesap, HesapHareket
from app.modules.muhasebe import oto
from app.modules.muhasebe import service as muhasebe_service
from app.modules.perakende.models import GunSonu, PerakendeFis, PerakendeSatir, PerakendeSayac
from app.modules.perakende.schemas import FisIstek, GunSonuIstek
from app.modules.stok import service as stok_service
from app.modules.stok.models import Urun
from app.modules.stok.schemas import HareketTip

YEREL_SAAT = ZoneInfo("Europe/Istanbul")
KAYNAK_SATIS = "perakende"
KAYNAK_IADE = "perakende_iade"
DURUM_TAMAM = "tamam"
DURUM_IADE = "iade"
HIZMET_TIP = "hizmet"
YUZDE = Decimal("100")
BIR = Decimal("1")


class PerakendeError(Exception):
    status_code = 422


class FisBulunamadi(PerakendeError):
    status_code = 404


class GecersizIstek(PerakendeError):
    status_code = 422


class Catisma(PerakendeError):
    status_code = 409


class Yetkisiz(PerakendeError):
    status_code = 403


@dataclass(frozen=True)
class _SatirHesap:
    urun: Urun
    miktar: Decimal
    birim_fiyat: Decimal
    tutar: Decimal
    matrah: Decimal
    kdv: Decimal


@dataclass
class _KdvToplam:
    matrah: Decimal = ZERO
    kdv: Decimal = ZERO
    tutar: Decimal = ZERO


@dataclass(frozen=True)
class FiyatOverride:
    urun_id: uuid.UUID
    liste_fiyati: Decimal
    uygulanan_fiyat: Decimal


@dataclass(frozen=True)
class GunOzeti:
    tarih: date
    fis_sayisi: int
    iade_sayisi: int
    satis_toplam: Decimal
    iade_toplam: Decimal
    net_toplam: Decimal
    nakit: Decimal
    kart: Decimal
    para_ustu: Decimal
    kdv_kirilim: list[tuple[int, _KdvToplam]] = field(default_factory=list)


def matrah_kdv(tutar: Decimal, kdv_orani: int) -> tuple[Decimal, Decimal]:
    matrah = round_amount(tutar / (BIR + Decimal(kdv_orani) / YUZDE))
    return matrah, tutar - matrah


def _yerel_gun(tarih: date) -> tuple[datetime, datetime]:
    bas = datetime.combine(tarih, time.min, tzinfo=YEREL_SAAT)
    return bas, bas + timedelta(days=1)


def _aralik_bas(tarih: date | None) -> datetime | None:
    if tarih is None:
        return None
    return datetime.combine(tarih, time.min, tzinfo=YEREL_SAAT)


def _aralik_bit(tarih: date | None) -> datetime | None:
    if tarih is None:
        return None
    return datetime.combine(tarih, time.min, tzinfo=YEREL_SAAT) + timedelta(days=1)


async def _istemci_fisi(session: AsyncSession, tenant_id: uuid.UUID, istemci_id: uuid.UUID) -> PerakendeFis | None:
    return await session.scalar(
        select(PerakendeFis).where(PerakendeFis.tenant_id == tenant_id, PerakendeFis.istemci_id == istemci_id)
    )


def _icerik_uyumlu(mevcut: PerakendeFis, data: FisIstek) -> bool:
    if mevcut.depo_id != data.depo_id:
        return False
    if mevcut.nakit + mevcut.para_ustu != data.odeme.nakit or mevcut.kart != data.odeme.kart:
        return False
    if len(mevcut.satirlar) != len(data.satirlar):
        return False
    for satir, istek in zip(mevcut.satirlar, data.satirlar):
        if satir.urun_id != istek.urun_id or satir.miktar != istek.miktar:
            return False
        if istek.birim_fiyat_kdv_dahil is not None and satir.birim_fiyat_kdv_dahil != istek.birim_fiyat_kdv_dahil:
            return False
    return True


def _mevcut_fis(mevcut: PerakendeFis, data: FisIstek) -> PerakendeFis:
    if not _icerik_uyumlu(mevcut, data):
        raise Catisma("Aynı işlem kimliği farklı içerikle kullanıldı")
    return mevcut


async def _urunleri_getir(
    session: AsyncSession, tenant_id: uuid.UUID, urun_ids: set[uuid.UUID]
) -> dict[uuid.UUID, Urun]:
    rows = (
        await session.scalars(select(Urun).where(Urun.tenant_id == tenant_id, Urun.id.in_(urun_ids)))
    ).all()
    urunler = {urun.id: urun for urun in rows}
    for urun_id in urun_ids:
        if urun_id not in urunler:
            raise FisBulunamadi(f"Ürün bulunamadı: {urun_id}")
    return urunler


async def _aktif_depo(session: AsyncSession, tenant_id: uuid.UUID, depo_id: uuid.UUID) -> None:
    try:
        await stok_service.aktif_depo(session, tenant_id, depo_id)
    except stok_service.DepoNotFound as exc:
        raise FisBulunamadi("Depo bulunamadı") from exc
    except stok_service.DepoRule as exc:
        raise GecersizIstek(str(exc)) from exc


def _satir_hesaplari(data: FisIstek, urunler: dict[uuid.UUID, Urun]) -> list[_SatirHesap]:
    sonuc: list[_SatirHesap] = []
    for satir in data.satirlar:
        urun = urunler[satir.urun_id]
        if not urun.aktif:
            raise GecersizIstek(f"Ürün pasif: {urun.ad}")
        birim_fiyat = satir.birim_fiyat_kdv_dahil if satir.birim_fiyat_kdv_dahil is not None else urun.satis_fiyati
        tutar = round_amount(satir.miktar * Decimal(birim_fiyat))
        matrah, kdv = matrah_kdv(tutar, urun.kdv_orani)
        sonuc.append(
            _SatirHesap(
                urun=urun,
                miktar=Decimal(satir.miktar),
                birim_fiyat=Decimal(birim_fiyat),
                tutar=tutar,
                matrah=matrah,
                kdv=kdv,
            )
        )
    return sonuc


async def _nakit_hesabi(session: AsyncSession, tenant_id: uuid.UUID) -> Hesap:
    hesap = await session.scalar(
        select(Hesap)
        .where(Hesap.tenant_id == tenant_id, Hesap.tip == "kasa", Hesap.para_birimi == "TRY")
        .order_by(Hesap.created_at, Hesap.id)
        .limit(1)
    )
    if hesap is None:
        raise GecersizIstek("Nakit tahsilat için TL kasa hesabı tanımlı değil")
    return hesap


async def _kart_hesabi(session: AsyncSession, tenant_id: uuid.UUID, hesap_id: uuid.UUID | None) -> Hesap:
    if hesap_id is not None:
        hesap = await session.get(Hesap, hesap_id)
        if hesap is None or hesap.tenant_id != tenant_id:
            raise FisBulunamadi("Kart hesabı bulunamadı")
        if hesap.tip != "banka":
            raise GecersizIstek("Kart tahsilatı banka/POS hesabına yapılmalı")
    else:
        hesap = await session.scalar(
            select(Hesap)
            .where(Hesap.tenant_id == tenant_id, Hesap.tip == "banka", Hesap.para_birimi == "TRY")
            .order_by(Hesap.created_at, Hesap.id)
            .limit(1)
        )
        if hesap is None:
            raise GecersizIstek("Kart tahsilatı için TL banka/POS hesabı tanımlı değil")
    if hesap.para_birimi != "TRY":
        raise GecersizIstek("Perakende tahsilat yalnız TL hesaba yapılabilir")
    return hesap


async def _sonraki_no(session: AsyncSession, tenant_id: uuid.UUID, yil: int) -> str:
    stmt = (
        pg_insert(PerakendeSayac)
        .values(id=uuid.uuid4(), tenant_id=tenant_id, yil=yil, son_no=1)
        .on_conflict_do_update(constraint="uq_perakende_sayaclar_tenant_yil", set_={"son_no": PerakendeSayac.son_no + 1})
        .returning(PerakendeSayac.son_no)
    )
    son_no = (await session.execute(stmt)).scalar_one()
    return f"PRK{yil}{son_no:09d}"


async def _kasa_hareketi(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    hesap: Hesap,
    tutar: Decimal,
    tip: str,
    tarih: datetime,
    aciklama: str,
) -> None:
    session.add(
        HesapHareket(
            tenant_id=tenant_id,
            hesap_id=hesap.id,
            tip=tip,
            tutar=tutar,
            tarih=tarih,
            aciklama=aciklama,
            kur=BIR,
            tutar_tl=tutar,
        )
    )
    await session.flush()


async def _muhasebe_fisi(session: AsyncSession, tenant_id: uuid.UUID, coro) -> None:
    try:
        await coro
    except muhasebe_service.StateError as exc:
        raise Catisma(str(exc)) from exc
    except (muhasebe_service.NotFoundError, ValueError) as exc:
        raise GecersizIstek(str(exc)) from exc


async def _donem_kontrolu(session: AsyncSession, tenant_id: uuid.UUID, tarih: date, mesaj: str) -> None:
    try:
        await muhasebe_service.donem_kontrol(session, tenant_id, tarih, mesaj)
    except muhasebe_service.StateError as exc:
        raise Catisma(str(exc)) from exc


async def fis_olustur(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    data: FisIstek,
    *,
    sifir_fis_izinli: bool = False,
) -> tuple[PerakendeFis, bool]:
    mevcut = await _istemci_fisi(session, tenant_id, data.istemci_id)
    if mevcut is not None:
        return _mevcut_fis(mevcut, data), False
    simdi = datetime.now(timezone.utc)
    await _donem_kontrolu(
        session,
        tenant_id,
        simdi.astimezone(YEREL_SAAT).date(),
        "Dönem kilitli: bugünün dönemi kapatılmış. Satış için önce dönem kilidini açın.",
    )
    await _aktif_depo(session, tenant_id, data.depo_id)
    urunler = await _urunleri_getir(session, tenant_id, {satir.urun_id for satir in data.satirlar})
    await stok_service.urunleri_kilitle(session, tenant_id, urunler.keys())
    mevcut = await _istemci_fisi(session, tenant_id, data.istemci_id)
    if mevcut is not None:
        return _mevcut_fis(mevcut, data), False

    satirlar = _satir_hesaplari(data, urunler)
    toplam = sum((s.tutar for s in satirlar), ZERO)
    if toplam == ZERO and not sifir_fis_izinli:
        raise Yetkisiz("Sıfır tutarlı fiş yalnız yönetici tarafından oluşturulabilir")
    matrah_toplam = sum((s.matrah for s in satirlar), ZERO)
    kdv_toplam = sum((s.kdv for s in satirlar), ZERO)
    fazla = data.odeme.nakit + data.odeme.kart - toplam
    if fazla < 0:
        raise GecersizIstek("Ödeme toplam tutarı karşılamıyor")
    para_ustu = fazla if fazla > 0 else ZERO
    if para_ustu > data.odeme.nakit:
        raise GecersizIstek("Para üstü yalnız nakitten verilebilir")
    nakit_net = data.odeme.nakit - para_ustu
    kart = data.odeme.kart

    stoklu: dict[uuid.UUID, tuple[Urun, Decimal]] = {}
    for satir in satirlar:
        if satir.urun.tip == HIZMET_TIP:
            continue
        onceki = stoklu.get(satir.urun.id, (satir.urun, ZERO))[1]
        stoklu[satir.urun.id] = (satir.urun, onceki + satir.miktar)
    for urun, miktar in stoklu.values():
        bakiye = await stok_service.get_stok(session, urun.id, data.depo_id)
        if bakiye < miktar:
            raise Catisma(f"Stok yetersiz: {urun.ad}")

    nakit_hesap = await _nakit_hesabi(session, tenant_id) if nakit_net > 0 else None
    kart_hesap = await _kart_hesabi(session, tenant_id, data.kart_hesap_id) if kart > 0 else None

    yil = simdi.astimezone(YEREL_SAAT).year
    fis = PerakendeFis(
        tenant_id=tenant_id,
        istemci_id=data.istemci_id,
        no=await _sonraki_no(session, tenant_id, yil),
        kasa_oturum_id=None,
        depo_id=data.depo_id,
        tarih=simdi,
        durum=DURUM_TAMAM,
        toplam_kdv_dahil=toplam,
        kdv_toplam=kdv_toplam,
        matrah_toplam=matrah_toplam,
        nakit=nakit_net,
        kart=kart,
        para_ustu=para_ustu,
        nakit_hesap_id=nakit_hesap.id if nakit_hesap else None,
        kart_hesap_id=kart_hesap.id if kart_hesap else None,
        iade_edilen_fis_id=None,
        olusturan_user_id=user_id,
    )
    fis.satirlar = [
        PerakendeSatir(
            tenant_id=tenant_id,
            sira=i,
            urun_id=satir.urun.id,
            ad=satir.urun.ad,
            barkod=satir.urun.barkod,
            miktar=satir.miktar,
            birim_fiyat_kdv_dahil=satir.birim_fiyat,
            kdv_orani=satir.urun.kdv_orani,
            matrah=satir.matrah,
            kdv=satir.kdv,
            tutar_kdv_dahil=satir.tutar,
        )
        for i, satir in enumerate(satirlar)
    ]
    try:
        async with session.begin_nested():
            session.add(fis)
            await session.flush()
    except IntegrityError:
        mevcut = await _istemci_fisi(session, tenant_id, data.istemci_id)
        if mevcut is None:
            raise Catisma("Fiş kaydedilemedi, tekrar deneyin")
        return _mevcut_fis(mevcut, data), False

    for urun, miktar in stoklu.values():
        await stok_service.add_hareket(
            session,
            tenant_id,
            urun.id,
            miktar,
            HareketTip.cikis,
            kaynak_tip=KAYNAK_SATIS,
            kaynak_id=fis.id,
            aciklama=fis.no,
            depo_id=data.depo_id,
        )
    odemeler: list[tuple[Hesap, Decimal]] = []
    if nakit_hesap is not None:
        await _kasa_hareketi(session, tenant_id, nakit_hesap, nakit_net, "giris", simdi, f"Perakende {fis.no}")
        odemeler.append((nakit_hesap, nakit_net))
    if kart_hesap is not None:
        await _kasa_hareketi(session, tenant_id, kart_hesap, kart, "giris", simdi, f"Perakende {fis.no}")
        odemeler.append((kart_hesap, kart))
    if toplam > ZERO:
        await _muhasebe_fisi(
            session,
            tenant_id,
            oto.perakende_satis_fisi(
                session,
                tenant_id,
                fis.id,
                simdi.astimezone(YEREL_SAAT).date(),
                odemeler,
                matrah_toplam,
                kdv_toplam,
            ),
        )
    return fis, True


async def fiyat_overrideleri(
    session: AsyncSession, tenant_id: uuid.UUID, data: FisIstek
) -> list[FiyatOverride]:
    istenen = [satir for satir in data.satirlar if satir.birim_fiyat_kdv_dahil is not None]
    if not istenen:
        return []
    urunler = await _urunleri_getir(session, tenant_id, {satir.urun_id for satir in istenen})
    sonuc: list[FiyatOverride] = []
    for satir in istenen:
        liste = Decimal(urunler[satir.urun_id].satis_fiyati)
        uygulanan = Decimal(satir.birim_fiyat_kdv_dahil)
        if uygulanan != liste:
            sonuc.append(FiyatOverride(urun_id=satir.urun_id, liste_fiyati=liste, uygulanan_fiyat=uygulanan))
    return sonuc


async def fis_getir(session: AsyncSession, tenant_id: uuid.UUID, fis_id: uuid.UUID) -> PerakendeFis:
    fis = await session.scalar(select(PerakendeFis).where(PerakendeFis.tenant_id == tenant_id, PerakendeFis.id == fis_id))
    if fis is None:
        raise FisBulunamadi("Fiş bulunamadı")
    return fis


async def iade_fis_id(session: AsyncSession, tenant_id: uuid.UUID, fis_id: uuid.UUID) -> uuid.UUID | None:
    return await session.scalar(
        select(PerakendeFis.id).where(
            PerakendeFis.tenant_id == tenant_id, PerakendeFis.iade_edilen_fis_id == fis_id
        )
    )


async def fis_listele(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    tarih_bas: date | None,
    tarih_bit: date | None,
    limit: int,
    offset: int,
) -> list[PerakendeFis]:
    stmt = select(PerakendeFis).where(PerakendeFis.tenant_id == tenant_id)
    bas = _aralik_bas(tarih_bas)
    bit = _aralik_bit(tarih_bit)
    if bas is not None:
        stmt = stmt.where(PerakendeFis.tarih >= bas)
    if bit is not None:
        stmt = stmt.where(PerakendeFis.tarih < bit)
    stmt = stmt.order_by(PerakendeFis.tarih.desc(), PerakendeFis.id).limit(limit).offset(offset)
    return list((await session.scalars(stmt)).all())


async def iade(session: AsyncSession, tenant_id: uuid.UUID, user_id: uuid.UUID, fis_id: uuid.UUID) -> PerakendeFis:
    orijinal = await session.scalar(
        select(PerakendeFis)
        .where(PerakendeFis.tenant_id == tenant_id, PerakendeFis.id == fis_id)
        .with_for_update()
    )
    if orijinal is None:
        raise FisBulunamadi("Fiş bulunamadı")
    if orijinal.durum != DURUM_TAMAM:
        raise Catisma("İade fişi tekrar iade edilemez")
    if await iade_fis_id(session, tenant_id, fis_id) is not None:
        raise Catisma("Fiş zaten iade edilmiş")
    simdi = datetime.now(timezone.utc)
    await _donem_kontrolu(
        session,
        tenant_id,
        simdi.astimezone(YEREL_SAAT).date(),
        "Dönem kilitli: bugünün dönemi kapatılmış. İade için önce dönem kilidini açın.",
    )

    await stok_service.urunleri_kilitle(session, tenant_id, [s.urun_id for s in orijinal.satirlar])
    urunler = await _urunleri_getir(session, tenant_id, {s.urun_id for s in orijinal.satirlar})
    yil = simdi.astimezone(YEREL_SAAT).year
    iade_fis = PerakendeFis(
        tenant_id=tenant_id,
        istemci_id=uuid.uuid4(),
        no=await _sonraki_no(session, tenant_id, yil),
        kasa_oturum_id=None,
        depo_id=orijinal.depo_id,
        tarih=simdi,
        durum=DURUM_IADE,
        toplam_kdv_dahil=orijinal.toplam_kdv_dahil,
        kdv_toplam=orijinal.kdv_toplam,
        matrah_toplam=orijinal.matrah_toplam,
        nakit=orijinal.nakit,
        kart=orijinal.kart,
        para_ustu=ZERO,
        nakit_hesap_id=orijinal.nakit_hesap_id,
        kart_hesap_id=orijinal.kart_hesap_id,
        iade_edilen_fis_id=orijinal.id,
        olusturan_user_id=user_id,
    )
    iade_fis.satirlar = [
        PerakendeSatir(
            tenant_id=tenant_id,
            sira=s.sira,
            urun_id=s.urun_id,
            ad=s.ad,
            barkod=s.barkod,
            miktar=s.miktar,
            birim_fiyat_kdv_dahil=s.birim_fiyat_kdv_dahil,
            kdv_orani=s.kdv_orani,
            matrah=s.matrah,
            kdv=s.kdv,
            tutar_kdv_dahil=s.tutar_kdv_dahil,
        )
        for s in orijinal.satirlar
    ]
    try:
        async with session.begin_nested():
            session.add(iade_fis)
            await session.flush()
    except IntegrityError as exc:
        raise Catisma("Fiş zaten iade edilmiş") from exc

    for satir in orijinal.satirlar:
        if urunler[satir.urun_id].tip == HIZMET_TIP:
            continue
        await stok_service.add_hareket(
            session,
            tenant_id,
            satir.urun_id,
            satir.miktar,
            HareketTip.giris,
            kaynak_tip=KAYNAK_IADE,
            kaynak_id=iade_fis.id,
            aciklama=iade_fis.no,
            depo_id=orijinal.depo_id,
        )
    odemeler: list[tuple[Hesap, Decimal]] = []
    if orijinal.nakit > ZERO:
        hesap = await session.get(Hesap, orijinal.nakit_hesap_id)
        if hesap is None:
            raise FisBulunamadi("Nakit kasa hesabı bulunamadı")
        await _kasa_hareketi(session, tenant_id, hesap, orijinal.nakit, "cikis", simdi, f"İade {iade_fis.no}")
        odemeler.append((hesap, orijinal.nakit))
    if orijinal.kart > ZERO:
        hesap = await session.get(Hesap, orijinal.kart_hesap_id)
        if hesap is None:
            raise FisBulunamadi("Kart hesabı bulunamadı")
        await _kasa_hareketi(session, tenant_id, hesap, orijinal.kart, "cikis", simdi, f"İade {iade_fis.no}")
        odemeler.append((hesap, orijinal.kart))
    if orijinal.toplam_kdv_dahil > ZERO:
        await _muhasebe_fisi(
            session,
            tenant_id,
            oto.perakende_iade_fisi(
                session, tenant_id, orijinal.id, iade_fis.id, simdi.astimezone(YEREL_SAAT).date()
            ),
        )
    return iade_fis


async def _ozet(session: AsyncSession, tenant_id: uuid.UUID, tarih: date, bas: datetime, bit: datetime) -> GunOzeti:
    filtre = (PerakendeFis.tenant_id == tenant_id, PerakendeFis.tarih >= bas, PerakendeFis.tarih < bit)
    toplamlar = (
        await session.execute(
            select(
                PerakendeFis.durum,
                func.count(),
                func.coalesce(func.sum(PerakendeFis.toplam_kdv_dahil), ZERO),
                func.coalesce(func.sum(PerakendeFis.nakit), ZERO),
                func.coalesce(func.sum(PerakendeFis.kart), ZERO),
                func.coalesce(func.sum(PerakendeFis.para_ustu), ZERO),
            )
            .where(*filtre)
            .group_by(PerakendeFis.durum)
        )
    ).all()
    by_durum = {row[0]: row for row in toplamlar}
    satis = by_durum.get(DURUM_TAMAM)
    iade_row = by_durum.get(DURUM_IADE)
    satis_toplam = Decimal(satis[2]) if satis else ZERO
    iade_toplam = Decimal(iade_row[2]) if iade_row else ZERO
    nakit = (Decimal(satis[3]) if satis else ZERO) - (Decimal(iade_row[3]) if iade_row else ZERO)
    kart = (Decimal(satis[4]) if satis else ZERO) - (Decimal(iade_row[4]) if iade_row else ZERO)
    para_ustu = (Decimal(satis[5]) if satis else ZERO) - (Decimal(iade_row[5]) if iade_row else ZERO)

    isaret = case((PerakendeFis.durum == DURUM_IADE, -1), else_=1)
    kdv_rows = (
        await session.execute(
            select(
                PerakendeSatir.kdv_orani,
                func.sum(PerakendeSatir.matrah * isaret),
                func.sum(PerakendeSatir.kdv * isaret),
                func.sum(PerakendeSatir.tutar_kdv_dahil * isaret),
            )
            .join(PerakendeFis, PerakendeFis.id == PerakendeSatir.fis_id)
            .where(*filtre)
            .group_by(PerakendeSatir.kdv_orani)
            .order_by(PerakendeSatir.kdv_orani)
        )
    ).all()
    kirilim = [
        (int(oran), _KdvToplam(matrah=Decimal(m or 0), kdv=Decimal(k or 0), tutar=Decimal(t or 0)))
        for oran, m, k, t in kdv_rows
    ]
    return GunOzeti(
        tarih=tarih,
        fis_sayisi=int(satis[1]) if satis else 0,
        iade_sayisi=int(iade_row[1]) if iade_row else 0,
        satis_toplam=satis_toplam,
        iade_toplam=iade_toplam,
        net_toplam=satis_toplam - iade_toplam,
        nakit=nakit,
        kart=kart,
        para_ustu=para_ustu,
        kdv_kirilim=kirilim,
    )


async def gun_ozeti(session: AsyncSession, tenant_id: uuid.UUID, tarih: date) -> GunOzeti:
    bas, bit = _yerel_gun(tarih)
    return await _ozet(session, tenant_id, tarih, bas, bit)


async def gun_sonu_olustur(
    session: AsyncSession, tenant_id: uuid.UUID, user_id: uuid.UUID, data: GunSonuIstek
) -> GunSonu:
    mevcut = await session.scalar(select(GunSonu.id).where(GunSonu.tenant_id == tenant_id, GunSonu.tarih == data.tarih))
    if mevcut is not None:
        raise Catisma("Bu gün için gün sonu zaten alınmış")
    ozet = await gun_ozeti(session, tenant_id, data.tarih)
    gun = GunSonu(
        tenant_id=tenant_id,
        tarih=data.tarih,
        z_no=data.z_no,
        z_toplam=data.z_toplam,
        z_kdv=data.z_kdv,
        sistem_toplam=ozet.net_toplam,
        fark=data.z_toplam - ozet.net_toplam,
        nakit_sayim=data.nakit_sayim,
        aciklama=data.aciklama,
        olusturan_user_id=user_id,
    )
    try:
        async with session.begin_nested():
            session.add(gun)
            await session.flush()
    except IntegrityError as exc:
        raise Catisma("Bu gün için gün sonu zaten alınmış") from exc
    return gun


async def gun_sonu_listele(session: AsyncSession, tenant_id: uuid.UUID, limit: int, offset: int) -> list[GunSonu]:
    stmt = (
        select(GunSonu)
        .where(GunSonu.tenant_id == tenant_id)
        .order_by(GunSonu.tarih.desc())
        .limit(limit)
        .offset(offset)
    )
    return list((await session.scalars(stmt)).all())
