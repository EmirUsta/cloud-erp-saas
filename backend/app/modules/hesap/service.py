from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.hesap.iptal import TENANT_IPTAL
from app.modules.hesap.schemas import HesapDurumOut

IPTAL_SURESI = timedelta(days=30)


async def durum(session: AsyncSession, tenant_id: uuid.UUID) -> HesapDurumOut:
    satir = (
        await session.execute(
            select(TENANT_IPTAL.c.iptal_tarihi, TENANT_IPTAL.c.silinme_planlanan).where(
                TENANT_IPTAL.c.id == tenant_id
            )
        )
    ).one_or_none()
    if satir is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Firma bulunamadı")
    return HesapDurumOut(
        iptal=satir.iptal_tarihi is not None,
        iptal_tarihi=satir.iptal_tarihi,
        silinme_planlanan=satir.silinme_planlanan,
    )


async def iptal_et(
    session: AsyncSession, tenant_id: uuid.UUID, gerekce: str | None
) -> HesapDurumOut:
    mevcut = await durum(session, tenant_id)
    if mevcut.iptal:
        raise HTTPException(status.HTTP_409_CONFLICT, "Hesap zaten iptal edilmiş")
    simdi = datetime.now(timezone.utc)
    await session.execute(
        update(TENANT_IPTAL)
        .where(TENANT_IPTAL.c.id == tenant_id)
        .values(
            iptal_tarihi=simdi,
            silinme_planlanan=simdi + IPTAL_SURESI,
            iptal_gerekce=gerekce or None,
        )
    )
    return await durum(session, tenant_id)


async def geri_al(session: AsyncSession, tenant_id: uuid.UUID) -> HesapDurumOut:
    mevcut = await durum(session, tenant_id)
    if not mevcut.iptal:
        raise HTTPException(status.HTTP_409_CONFLICT, "Hesap iptal edilmiş değil")
    simdi = datetime.now(timezone.utc)
    if mevcut.silinme_planlanan is None or mevcut.silinme_planlanan <= simdi:
        raise HTTPException(status.HTTP_409_CONFLICT, "Geri alma süresi doldu")
    await session.execute(
        update(TENANT_IPTAL)
        .where(TENANT_IPTAL.c.id == tenant_id)
        .values(iptal_tarihi=None, silinme_planlanan=None, iptal_gerekce=None)
    )
    return await durum(session, tenant_id)
