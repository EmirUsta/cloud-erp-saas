from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import yazma
from app.core.deps import Principal, get_principal, get_tenant_session
from app.modules.hatirlatma import saat, tahsilat_service as service
from app.modules.hatirlatma.tahsilat_schemas import GonderIstek, HatirlatmaKaydi, HatirlatmaOnizleme, VadesiGecenListe

router = APIRouter(prefix="/api/hatirlatma/tahsilat", tags=["hatirlatma"], dependencies=[yazma("cari")])


@router.get("/vadesi-gecenler", response_model=VadesiGecenListe)
async def vadesi_gecenler(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> VadesiGecenListe:
    return await service.liste(session, saat.bugun(), limit, offset)


@router.get("/onizleme/{cari_id}", response_model=HatirlatmaOnizleme)
async def onizleme(
    cari_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> HatirlatmaOnizleme:
    return await service.onizleme(session, saat.bugun(), cari_id)


@router.post("/gonder/{cari_id}", response_model=HatirlatmaKaydi, status_code=201)
async def gonder(
    cari_id: uuid.UUID,
    istek: GonderIstek,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> HatirlatmaKaydi:
    return await service.gonder(
        session, principal.tenant_id, principal.user_id, saat.bugun(), cari_id, istek.kanal
    )
