from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import yazma
from app.core.deps import Principal, get_principal, get_tenant_session
from app.core.zaman import bugun_istanbul
from app.modules.cari.models import Cari
from app.modules.cari_hareket import service
from app.modules.cari_hareket.models import CariHareket
from app.modules.cari_hareket.schemas import BakiyeOut, CariHareketOut, DovizBakiyeOut
from app.modules.cari_hareket.service import get_bakiye

router = APIRouter(tags=["cari-hareket"], dependencies=[yazma("yalniz_okuma")])


@router.get("/api/cari-hareket", response_model=list[CariHareketOut])
async def list_hareket(
    cari_id: uuid.UUID | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> list[CariHareket]:
    stmt = (
        select(CariHareket)
        .order_by(CariHareket.tarih, CariHareket.created_at, CariHareket.id)
        .limit(limit)
        .offset(offset)
    )
    if cari_id is not None:
        stmt = stmt.where(CariHareket.cari_id == cari_id)
    return list((await session.scalars(stmt)).all())


@router.get("/api/cari-hareket/bakiye/{cari_id}", response_model=BakiyeOut)
async def bakiye(cari_id: uuid.UUID, session: AsyncSession = Depends(get_tenant_session, scope="function")) -> BakiyeOut:
    if await session.get(Cari, cari_id) is None:
        raise HTTPException(404, "Cari bulunamadı")
    return BakiyeOut(cari_id=cari_id, bakiye=await get_bakiye(session, cari_id))


@router.get("/api/cari/{cari_id}/doviz-bakiye", response_model=DovizBakiyeOut)
async def doviz_bakiye(
    cari_id: uuid.UUID,
    tarih: date | None = None,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> DovizBakiyeOut:
    if await session.get(Cari, cari_id) is None:
        raise HTTPException(404, "Cari bulunamadı")
    sonuc = await service.get_doviz_bakiye(
        session, principal.tenant_id, cari_id, tarih or bugun_istanbul()
    )
    return DovizBakiyeOut(
        cari_id=sonuc.cari_id,
        tarih=sonuc.tarih,
        tl_bakiye=sonuc.tl_bakiye,
        toplam_kur_farki=sonuc.toplam_kur_farki,
        eksik_kurlar=sonuc.eksik_kurlar,
        bakiyeler=[
            {
                "para_birimi": s.para_birimi,
                "doviz_bakiye": s.doviz_bakiye,
                "kayitli_tl": s.kayitli_tl,
                "kur": s.kur,
                "kur_kaynak": s.kur_kaynak,
                "kur_tarihi": s.kur_tarihi,
                "guncel_tl": s.guncel_tl,
                "kur_farki": s.kur_farki,
            }
            for s in sonuc.bakiyeler
        ],
    )
