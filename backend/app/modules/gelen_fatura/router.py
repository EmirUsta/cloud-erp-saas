from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import yazma
from app.core.deps import Principal, get_principal, get_tenant_session
from app.modules.gelen_fatura import service
from app.modules.gelen_fatura.arsiv import MAX_DOSYA_BAYT
from app.modules.gelen_fatura.errors import GelenFaturaHata
from app.modules.gelen_fatura.models import DURUM_AKTARILDI, DURUM_ONIZLEME, DURUM_REDDEDILDI
from app.modules.gelen_fatura.schemas import AktarIstek, AktarYanit, GelenFaturaOzet, OnizlemeIcerik, OnizlemeYanit

router = APIRouter(prefix="/api/gelen-fatura", tags=["gelen-fatura"], dependencies=[yazma("fatura")])

DURUMLAR = (DURUM_ONIZLEME, DURUM_AKTARILDI, DURUM_REDDEDILDI)


def _http(exc: GelenFaturaHata) -> HTTPException:
    if exc.gelen_fatura_id is None:
        return HTTPException(exc.status, exc.mesaj)
    return HTTPException(exc.status, {"mesaj": exc.mesaj, "gelen_fatura_id": str(exc.gelen_fatura_id)})


@router.post("/onizle", response_model=OnizlemeYanit)
async def onizle(
    dosya: UploadFile = File(...),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> OnizlemeYanit:
    icerik = await dosya.read(MAX_DOSYA_BAYT + 1)
    try:
        return await service.onizle(session, principal.tenant_id, dosya.filename or "fatura.xml", icerik)
    except GelenFaturaHata as exc:
        raise _http(exc)


@router.get("", response_model=list[GelenFaturaOzet])
async def listele(
    durum: str | None = Query(default=None, pattern="^(onizleme|aktarildi|reddedildi)$"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> list[GelenFaturaOzet]:
    return await service.listele(session, durum, limit, offset)


@router.get("/{gelen_id}", response_model=OnizlemeIcerik)
async def goster(
    gelen_id: uuid.UUID,
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> OnizlemeIcerik:
    try:
        return await service.goster(session, gelen_id)
    except GelenFaturaHata as exc:
        raise _http(exc)


@router.post("/{gelen_id}/aktar", response_model=AktarYanit, status_code=201)
async def aktar(
    gelen_id: uuid.UUID,
    body: AktarIstek | None = None,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> AktarYanit:
    try:
        return await service.aktar(session, principal.tenant_id, gelen_id, body or AktarIstek())
    except GelenFaturaHata as exc:
        raise _http(exc)
