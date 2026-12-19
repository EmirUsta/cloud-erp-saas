from __future__ import annotations

import uuid

from fastapi import HTTPException, Request, status
from sqlalchemy import Column, DateTime, MetaData, String, Table, select
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_sessionmaker

IPTAL_MESAJI = "Hesap iptal edildi; verilerinizi dışa aktarabilirsiniz"
OKUMA_YONTEMLERI = frozenset({"GET", "HEAD", "OPTIONS"})
MUAF_YOLLAR = frozenset(
    {
        "/api/hesap/iptal",
        "/api/hesap/iptal-geri-al",
        "/api/auth/logout-all",
        "/api/auth/change-password",
    }
)
MUAF_ONEKLER = ("/api/destek/",)

TENANT_IPTAL = Table(
    "tenants",
    MetaData(),
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("iptal_tarihi", DateTime(timezone=True)),
    Column("silinme_planlanan", DateTime(timezone=True)),
    Column("iptal_gerekce", String(500)),
)


async def tenant_iptal_mi(session: AsyncSession, tenant_id: uuid.UUID) -> bool:
    iptal_tarihi = await session.scalar(
        select(TENANT_IPTAL.c.iptal_tarihi).where(TENANT_IPTAL.c.id == tenant_id)
    )
    return iptal_tarihi is not None


async def iptal_yazma_kontrolu(request: Request, tenant_id: uuid.UUID) -> None:
    if (
        request.method in OKUMA_YONTEMLERI
        or request.url.path in MUAF_YOLLAR
        or request.url.path.startswith(MUAF_ONEKLER)
    ):
        return
    async with get_sessionmaker()() as session:
        iptal_tarihi = await session.scalar(
            select(TENANT_IPTAL.c.iptal_tarihi).where(TENANT_IPTAL.c.id == tenant_id)
        )
    if iptal_tarihi is not None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, IPTAL_MESAJI)
