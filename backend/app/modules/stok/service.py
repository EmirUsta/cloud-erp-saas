from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import and_, func, select, update
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.efatura.models import FirmaProfili
from app.modules.fatura.models import FaturaSatir
from app.modules.irsaliye.models import Irsaliye, IrsaliyeSatir
from app.modules.stok.models import Depo, StokHareket, Urun
from app.modules.stok.schemas import DepoCreate, DepoUpdate, HareketTip, UrunTip

VARSAYILAN_DEPO_KOD = "MERKEZ"
VARSAYILAN_DEPO_AD = "Merkez Depo"


class DepoError(Exception):
    pass


class DepoNotFound(DepoError):
    pass


class DepoRule(DepoError):
    pass


class HizmetStokYok(DepoError):
    pass


class StokYetersiz(DepoError):
    pass


@dataclass(frozen=True)
class DepoBakiye:
    depo: Depo
    bakiye: Decimal


@dataclass(frozen=True)
class UrunBakiyeSonuc:
    urun_id: uuid.UUID
    bakiye: Decimal


@dataclass(frozen=True)
class TransferSonuc:
    transfer_id: uuid.UUID
    kaynak_bakiye: Decimal
    hedef_bakiye: Decimal


def _signed(miktar: Decimal, tip: HareketTip) -> Decimal:
    if tip is HareketTip.giris:
        return abs(miktar)
    if tip is HareketTip.cikis:
        return -abs(miktar)
    return miktar


async def _varsayilan_getir(session: AsyncSession, tenant_id: uuid.UUID) -> Depo | None:
    return await session.scalar(
        select(Depo).where(Depo.tenant_id == tenant_id, Depo.varsayilan.is_(True))
    )


async def varsayilan_depo(session: AsyncSession, tenant_id: uuid.UUID) -> Depo:
    depo = await _varsayilan_getir(session, tenant_id)
    if depo is not None:
        return depo
    try:
        async with session.begin_nested():
            depo = Depo(
                tenant_id=tenant_id,
                kod=VARSAYILAN_DEPO_KOD,
                ad=VARSAYILAN_DEPO_AD,
                adres=None,
                varsayilan=True,
                aktif=True,
            )
            session.add(depo)
            await session.flush()
    except IntegrityError:
        depo = await _varsayilan_getir(session, tenant_id)
        if depo is None:
            raise
    return depo


async def depo_getir(session: AsyncSession, tenant_id: uuid.UUID, depo_id: uuid.UUID) -> Depo:
    depo = await session.scalar(select(Depo).where(Depo.tenant_id == tenant_id, Depo.id == depo_id))
    if depo is None:
        raise DepoNotFound("Depo not found")
    return depo


async def aktif_depo(session: AsyncSession, tenant_id: uuid.UUID, depo_id: uuid.UUID) -> Depo:
    depo = await depo_getir(session, tenant_id, depo_id)
    if not depo.aktif:
        raise DepoRule("Depo is passive")
    return depo


async def depo_listele(session: AsyncSession, tenant_id: uuid.UUID, aktif: bool | None) -> list[Depo]:
    stmt = select(Depo).where(Depo.tenant_id == tenant_id).order_by(Depo.kod, Depo.id)
    if aktif is not None:
        stmt = stmt.where(Depo.aktif == aktif)
    return list((await session.scalars(stmt)).all())


async def _varsayilani_kaldir(session: AsyncSession, tenant_id: uuid.UUID, haric: uuid.UUID | None = None) -> None:
    stmt = update(Depo).where(Depo.tenant_id == tenant_id, Depo.varsayilan.is_(True)).values(varsayilan=False)
    if haric is not None:
        stmt = stmt.where(Depo.id != haric)
    await session.execute(stmt)
    await session.flush()


async def depo_olustur(session: AsyncSession, tenant_id: uuid.UUID, data: DepoCreate) -> Depo:
    from app.modules.abonelik.service import limit_kontrol

    await limit_kontrol(session, tenant_id, "depo_olustur")
    mevcut = await _varsayilan_getir(session, tenant_id)
    varsayilan = data.varsayilan or mevcut is None
    if varsayilan and not data.aktif:
        raise DepoRule("Default depo cannot be passive")
    if varsayilan and mevcut is not None:
        await _varsayilani_kaldir(session, tenant_id)
    depo = Depo(
        tenant_id=tenant_id,
        kod=data.kod,
        ad=data.ad,
        adres=data.adres,
        varsayilan=varsayilan,
        aktif=data.aktif,
    )
    session.add(depo)
    await session.flush()
    return depo


async def depo_guncelle(session: AsyncSession, tenant_id: uuid.UUID, depo: Depo, data: DepoUpdate) -> Depo:
    fields = data.model_dump(exclude_unset=True)
    yeni_varsayilan = fields.get("varsayilan") if fields.get("varsayilan") is not None else depo.varsayilan
    yeni_aktif = fields.get("aktif") if fields.get("aktif") is not None else depo.aktif
    if depo.varsayilan and fields.get("varsayilan") is False:
        raise DepoRule("Default depo cannot be unset directly; make another depo default")
    if yeni_varsayilan and not yeni_aktif:
        raise DepoRule("Default depo cannot be passive")
    if yeni_varsayilan and not depo.varsayilan:
        await _varsayilani_kaldir(session, tenant_id, haric=depo.id)
    if fields.get("ad") is not None:
        depo.ad = fields["ad"]
    if "adres" in fields:
        depo.adres = fields["adres"]
    depo.aktif = yeni_aktif
    depo.varsayilan = yeni_varsayilan
    await session.flush()
    return depo


async def depo_kullanimda_mi(session: AsyncSession, depo_id: uuid.UUID) -> bool:
    hareket = await session.scalar(select(StokHareket.id).where(StokHareket.depo_id == depo_id).limit(1))
    if hareket is not None:
        return True
    satir = await session.scalar(select(FaturaSatir.id).where(FaturaSatir.depo_id == depo_id).limit(1))
    if satir is not None:
        return True
    irsaliye = await session.scalar(select(Irsaliye.id).where(Irsaliye.depo_id == depo_id).limit(1))
    return irsaliye is not None


async def depo_sil(session: AsyncSession, tenant_id: uuid.UUID, depo: Depo) -> str:
    if depo.varsayilan:
        raise DepoRule("Default depo cannot be deleted")
    if await depo_kullanimda_mi(session, depo.id):
        depo.aktif = False
        await session.flush()
        return "pasiflestirildi"
    await session.delete(depo)
    await session.flush()
    return "silindi"


SERILESTIRME_SQLSTATE = frozenset({"40P01", "40001"})


def kilit_cakismasi_mi(exc: DBAPIError) -> bool:
    neden: BaseException | None = exc.orig
    while neden is not None:
        if getattr(neden, "sqlstate", None) in SERILESTIRME_SQLSTATE:
            return True
        neden = neden.__cause__
    return False


async def urunleri_kilitle(
    session: AsyncSession, tenant_id: uuid.UUID, urun_ids: Iterable[uuid.UUID | None]
) -> None:
    ids = list({urun_id for urun_id in urun_ids if urun_id is not None})
    if not ids:
        return
    (
        await session.execute(
            select(Urun.id)
            .where(Urun.tenant_id == tenant_id, Urun.id.in_(ids))
            .order_by(Urun.id)
            .with_for_update()
        )
    ).all()


async def add_hareket(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    urun_id: uuid.UUID,
    miktar: Decimal,
    tip: HareketTip | str,
    kaynak_tip: str | None = None,
    kaynak_id: uuid.UUID | None = None,
    aciklama: str | None = None,
    commit: bool = False,
    depo_id: uuid.UUID | None = None,
) -> StokHareket:
    tip_enum = HareketTip(tip)
    urun_tip = await session.scalar(select(Urun.tip).where(Urun.tenant_id == tenant_id, Urun.id == urun_id))
    if urun_tip == UrunTip.hizmet.value:
        raise HizmetStokYok("Hizmet ürünlerinde stok tutulmaz")
    if depo_id is None:
        depo_id = (await varsayilan_depo(session, tenant_id)).id
    else:
        await depo_getir(session, tenant_id, depo_id)
    hareket = StokHareket(
        tenant_id=tenant_id,
        urun_id=urun_id,
        depo_id=depo_id,
        miktar=_signed(Decimal(miktar), tip_enum),
        tip=tip_enum.value,
        kaynak_tip=kaynak_tip,
        kaynak_id=kaynak_id,
        aciklama=aciklama,
    )
    session.add(hareket)
    await session.flush()
    if commit:
        await session.commit()
    return hareket


async def get_stok(session: AsyncSession, urun_id: uuid.UUID, depo_id: uuid.UUID | None = None) -> Decimal:
    stmt = select(func.coalesce(func.sum(StokHareket.miktar), 0)).where(StokHareket.urun_id == urun_id)
    if depo_id is not None:
        stmt = stmt.where(StokHareket.depo_id == depo_id)
    total = await session.scalar(stmt)
    return Decimal(total)


async def depo_bakiyeleri(session: AsyncSession, tenant_id: uuid.UUID, urun_id: uuid.UUID) -> list[DepoBakiye]:
    bakiye = func.coalesce(func.sum(StokHareket.miktar), 0)
    stmt = (
        select(Depo, bakiye.label("bakiye"))
        .outerjoin(
            StokHareket,
            and_(StokHareket.depo_id == Depo.id, StokHareket.urun_id == urun_id),
        )
        .where(Depo.tenant_id == tenant_id)
        .group_by(Depo.id)
        .order_by(Depo.kod, Depo.id)
    )
    return [DepoBakiye(depo=row.Depo, bakiye=Decimal(row.bakiye)) for row in await session.execute(stmt)]


def _sayi(deger: Decimal) -> str:
    return format(deger.normalize(), "f")


async def negatif_stok_izni_var_mi(session: AsyncSession, tenant_id: uuid.UUID) -> bool:
    izin = await session.scalar(select(FirmaProfili.negatif_stok_izni).where(FirmaProfili.tenant_id == tenant_id))
    return bool(izin)


async def stok_kontrol(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    cikislar: Iterable[tuple[uuid.UUID | None, uuid.UUID | None, Decimal]],
) -> None:
    kalemler = [(urun_id, depo_id, Decimal(miktar)) for urun_id, depo_id, miktar in cikislar if urun_id is not None]
    if not kalemler or await negatif_stok_izni_var_mi(session, tenant_id):
        return
    urun_bilgi = {
        row.id: row
        for row in (
            await session.execute(
                select(Urun.id, Urun.ad, Urun.tip).where(
                    Urun.tenant_id == tenant_id, Urun.id.in_({k[0] for k in kalemler})
                )
            )
        ).all()
    }
    istekler: dict[tuple[uuid.UUID, uuid.UUID], Decimal] = {}
    for urun_id, depo_id, miktar in kalemler:
        bilgi = urun_bilgi.get(urun_id)
        if bilgi is None or bilgi.tip != UrunTip.stoklu.value:
            continue
        if depo_id is None:
            depo_id = (await varsayilan_depo(session, tenant_id)).id
        istekler[(urun_id, depo_id)] = istekler.get((urun_id, depo_id), Decimal(0)) + abs(miktar)
    if not istekler:
        return
    bakiyeler = {
        (row.urun_id, row.depo_id): Decimal(row.toplam)
        for row in await session.execute(
            select(StokHareket.urun_id, StokHareket.depo_id, func.sum(StokHareket.miktar).label("toplam"))
            .where(
                StokHareket.tenant_id == tenant_id,
                StokHareket.urun_id.in_({k[0] for k in istekler}),
                StokHareket.depo_id.in_({k[1] for k in istekler}),
            )
            .group_by(StokHareket.urun_id, StokHareket.depo_id)
        )
    }
    for (urun_id, depo_id), istenen in istekler.items():
        mevcut = bakiyeler.get((urun_id, depo_id), Decimal(0))
        if mevcut < istenen:
            raise StokYetersiz(
                f"Stok yetersiz: {urun_bilgi[urun_id].ad} (mevcut {_sayi(mevcut)}, istenen {_sayi(istenen)})"
            )


async def hizmet_urun_ids(
    session: AsyncSession, tenant_id: uuid.UUID, urun_ids: Iterable[uuid.UUID | None]
) -> set[uuid.UUID]:
    ids = {urun_id for urun_id in urun_ids if urun_id is not None}
    if not ids:
        return set()
    rows = await session.scalars(
        select(Urun.id).where(Urun.tenant_id == tenant_id, Urun.id.in_(ids), Urun.tip == UrunTip.hizmet.value)
    )
    return set(rows.all())


async def urun_barkoddan(session: AsyncSession, tenant_id: uuid.UUID, barkod: str) -> Urun | None:
    return await session.scalar(
        select(Urun).where(Urun.tenant_id == tenant_id, Urun.barkod == barkod, Urun.aktif.is_(True))
    )


async def tipi_kilitli_mi(session: AsyncSession, urun_id: uuid.UUID) -> bool:
    sorgular = (
        select(StokHareket.id).where(StokHareket.urun_id == urun_id),
        select(FaturaSatir.id).where(FaturaSatir.urun_id == urun_id),
        select(IrsaliyeSatir.id).where(IrsaliyeSatir.urun_id == urun_id),
    )
    for sorgu in sorgular:
        if await session.scalar(sorgu.limit(1)) is not None:
            return True
    return False


async def urun_bakiyeleri(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    depo_id: uuid.UUID | None = None,
    urun_ids: list[uuid.UUID] | None = None,
    aktif: bool | None = None,
    limit: int | None = None,
    offset: int = 0,
) -> list[UrunBakiyeSonuc]:
    hareket = select(StokHareket.urun_id, func.sum(StokHareket.miktar).label("toplam")).where(
        StokHareket.tenant_id == tenant_id
    )
    if depo_id is not None:
        hareket = hareket.where(StokHareket.depo_id == depo_id)
    hareket_toplam = hareket.group_by(StokHareket.urun_id).subquery()
    stmt = (
        select(Urun.id, func.coalesce(hareket_toplam.c.toplam, 0).label("bakiye"))
        .outerjoin(hareket_toplam, hareket_toplam.c.urun_id == Urun.id)
        .where(Urun.tenant_id == tenant_id, Urun.tip == UrunTip.stoklu.value)
        .order_by(Urun.created_at, Urun.id)
    )
    if urun_ids:
        stmt = stmt.where(Urun.id.in_(urun_ids))
    if aktif is not None:
        stmt = stmt.where(Urun.aktif == aktif)
    if limit is not None:
        stmt = stmt.limit(limit)
    if offset:
        stmt = stmt.offset(offset)
    return [UrunBakiyeSonuc(urun_id=row.id, bakiye=Decimal(row.bakiye)) for row in await session.execute(stmt)]


async def transfer(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    urun_id: uuid.UUID,
    kaynak_depo_id: uuid.UUID,
    hedef_depo_id: uuid.UUID,
    miktar: Decimal,
    aciklama: str | None = None,
) -> TransferSonuc:
    if kaynak_depo_id == hedef_depo_id:
        raise DepoRule("Source and target depo must differ")
    kaynak = await aktif_depo(session, tenant_id, kaynak_depo_id)
    hedef = await aktif_depo(session, tenant_id, hedef_depo_id)
    transfer_id = uuid.uuid4()
    await add_hareket(
        session,
        tenant_id,
        urun_id,
        miktar,
        HareketTip.cikis,
        kaynak_tip="transfer",
        kaynak_id=transfer_id,
        aciklama=aciklama,
        depo_id=kaynak.id,
    )
    await add_hareket(
        session,
        tenant_id,
        urun_id,
        miktar,
        HareketTip.giris,
        kaynak_tip="transfer",
        kaynak_id=transfer_id,
        aciklama=aciklama,
        depo_id=hedef.id,
    )
    return TransferSonuc(
        transfer_id=transfer_id,
        kaynak_bakiye=await get_stok(session, urun_id, kaynak.id),
        hedef_bakiye=await get_stok(session, urun_id, hedef.id),
    )
