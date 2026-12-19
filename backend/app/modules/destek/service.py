from __future__ import annotations

import uuid

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.roller import YONETICI
from app.modules.destek.models import DestekMesaji, DestekTalebi
from app.modules.destek.schemas import MesajAc, TalepAc, TalepDurum

GONDEREN_KULLANICI = "kullanici"
GONDEREN_DESTEK = "destek"


class NotFoundError(Exception):
    pass


class StateError(Exception):
    pass


async def _yukle(session: AsyncSession, talep_id: uuid.UUID) -> DestekTalebi:
    talep = await session.scalar(
        select(DestekTalebi)
        .where(DestekTalebi.id == talep_id)
        .options(selectinload(DestekTalebi.mesajlar))
        .execution_options(populate_existing=True)
    )
    if talep is None:
        raise NotFoundError("Destek talebi bulunamadı")
    return talep


def _acik_mi(talep: DestekTalebi) -> None:
    if talep.durum == TalepDurum.kapali.value:
        raise StateError("Kapalı talebe mesaj eklenemez")


def _erisim_kontrol(talep: DestekTalebi, user_id: uuid.UUID, roles: list[str]) -> None:
    if YONETICI not in roles and talep.olusturan_user_id != user_id:
        raise NotFoundError("Destek talebi bulunamadı")


async def talep_ac(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    body: TalepAc,
    tarayici: str,
) -> DestekTalebi:
    talep = DestekTalebi(
        tenant_id=tenant_id,
        olusturan_user_id=user_id,
        konu=body.konu,
        kategori=body.kategori.value,
        oncelik=body.oncelik.value,
        durum=TalepDurum.acik.value,
        sayfa_yolu=body.sayfa_yolu,
        tarayici=tarayici,
    )
    talep.mesajlar.append(
        DestekMesaji(
            tenant_id=tenant_id,
            gonderen_tur=GONDEREN_KULLANICI,
            gonderen_user_id=user_id,
            metin=body.metin,
        )
    )
    session.add(talep)
    await session.flush()
    return await _yukle(session, talep.id)


def _liste_sorgusu(durum: TalepDurum | None) -> Select[tuple[DestekTalebi]]:
    sorgu = select(DestekTalebi).order_by(DestekTalebi.guncelleme_zamani.desc(), DestekTalebi.id)
    if durum is not None:
        sorgu = sorgu.where(DestekTalebi.durum == durum.value)
    return sorgu


async def talepleri_listele(
    session: AsyncSession,
    durum: TalepDurum | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[DestekTalebi]:
    result = await session.scalars(_liste_sorgusu(durum).limit(limit).offset(offset))
    return list(result)


async def kullanici_talepleri_listele(
    session: AsyncSession,
    user_id: uuid.UUID,
    roles: list[str],
    durum: TalepDurum | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[DestekTalebi]:
    sorgu = _liste_sorgusu(durum)
    if YONETICI not in roles:
        sorgu = sorgu.where(DestekTalebi.olusturan_user_id == user_id)
    result = await session.scalars(sorgu.limit(limit).offset(offset))
    return list(result)


async def talep_getir(session: AsyncSession, talep_id: uuid.UUID) -> DestekTalebi:
    return await _yukle(session, talep_id)


async def kullanici_talebi_getir(
    session: AsyncSession,
    talep_id: uuid.UUID,
    user_id: uuid.UUID,
    roles: list[str],
) -> DestekTalebi:
    talep = await _yukle(session, talep_id)
    _erisim_kontrol(talep, user_id, roles)
    return talep


async def kullanici_mesaji_ekle(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    roles: list[str],
    talep_id: uuid.UUID,
    body: MesajAc,
) -> DestekTalebi:
    talep = await _yukle(session, talep_id)
    _erisim_kontrol(talep, user_id, roles)
    _acik_mi(talep)
    session.add(
        DestekMesaji(
            tenant_id=tenant_id,
            talep_id=talep.id,
            gonderen_tur=GONDEREN_KULLANICI,
            gonderen_user_id=user_id,
            metin=body.metin,
        )
    )
    talep.durum = TalepDurum.acik.value
    talep.guncelleme_zamani = func.now()
    await session.flush()
    return await _yukle(session, talep_id)


async def destek_yaniti_ekle(
    session: AsyncSession,
    talep_id: uuid.UUID,
    body: MesajAc,
) -> DestekTalebi:
    talep = await _yukle(session, talep_id)
    _acik_mi(talep)
    session.add(
        DestekMesaji(
            tenant_id=talep.tenant_id,
            talep_id=talep.id,
            gonderen_tur=GONDEREN_DESTEK,
            gonderen_user_id=None,
            metin=body.metin,
        )
    )
    talep.durum = TalepDurum.yanitlandi.value
    talep.guncelleme_zamani = func.now()
    await session.flush()
    return await _yukle(session, talep_id)


async def talep_kapat(session: AsyncSession, talep_id: uuid.UUID) -> DestekTalebi:
    talep = await _yukle(session, talep_id)
    if talep.durum != TalepDurum.kapali.value:
        talep.durum = TalepDurum.kapali.value
        talep.guncelleme_zamani = func.now()
        await session.flush()
    return await _yukle(session, talep_id)


async def kullanici_talebi_kapat(
    session: AsyncSession,
    talep_id: uuid.UUID,
    user_id: uuid.UUID,
    roles: list[str],
) -> DestekTalebi:
    talep = await _yukle(session, talep_id)
    _erisim_kontrol(talep, user_id, roles)
    return await talep_kapat(session, talep_id)
