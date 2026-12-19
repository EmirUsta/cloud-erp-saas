from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import yazma
from app.core.deps import Principal, get_principal, get_tenant_session
from app.modules.fatura import service
from app.modules.fatura.models import Fatura
from app.modules.fatura.schemas import FaturaCreate, FaturaOut, FaturaTip, FaturaUpdate

router = APIRouter(prefix="/api/fatura", tags=["fatura"], dependencies=[yazma("fatura")])


def _http(exc: Exception) -> HTTPException:
    if isinstance(exc, service.NotFoundError):
        return HTTPException(404, str(exc))
    if isinstance(exc, service.StateError):
        return HTTPException(409, str(exc))
    return HTTPException(422, str(exc))


_ERRORS = (service.NotFoundError, service.StateError, service.ValidationFailure)


@router.post("", response_model=FaturaOut, status_code=201)
async def create_fatura(
    body: FaturaCreate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> FaturaOut:
    try:
        fatura = await service.create(session, principal.tenant_id, body)
        return await service.gorunum(session, fatura)
    except _ERRORS as exc:
        raise _http(exc)


@router.get("", response_model=list[FaturaOut])
async def list_fatura(
    tip: FaturaTip | None = None,
    durum: str | None = None,
    cari_id: uuid.UUID | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> list[FaturaOut]:
    stmt = select(Fatura).order_by(Fatura.created_at, Fatura.id).limit(limit).offset(offset)
    if tip is not None:
        stmt = stmt.where(Fatura.tip == tip.value)
    if durum is not None:
        stmt = stmt.where(Fatura.durum == durum)
    if cari_id is not None:
        stmt = stmt.where(Fatura.cari_id == cari_id)
    faturalar = list((await session.scalars(stmt)).all())
    return await service.gorunumler(session, faturalar)


@router.get("/{fatura_id}", response_model=FaturaOut)
async def get_fatura(fatura_id: uuid.UUID, session: AsyncSession = Depends(get_tenant_session, scope="function")) -> FaturaOut:
    try:
        return await service.gorunum(session, await service.load(session, fatura_id))
    except _ERRORS as exc:
        raise _http(exc)


@router.patch("/{fatura_id}", response_model=FaturaOut)
async def update_fatura(
    fatura_id: uuid.UUID,
    body: FaturaUpdate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> FaturaOut:
    try:
        return await service.gorunum(session, await service.update(session, principal.tenant_id, fatura_id, body))
    except _ERRORS as exc:
        raise _http(exc)


@router.delete("/{fatura_id}", status_code=204)
async def delete_fatura(fatura_id: uuid.UUID, session: AsyncSession = Depends(get_tenant_session, scope="function")) -> Response:
    try:
        await service.delete(session, fatura_id)
    except _ERRORS as exc:
        raise _http(exc)
    return Response(status_code=204)


@router.post("/{fatura_id}/onayla", response_model=FaturaOut)
async def onayla_fatura(
    fatura_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> FaturaOut:
    try:
        return await service.gorunum(session, await service.onayla(session, principal.tenant_id, fatura_id))
    except _ERRORS as exc:
        raise _http(exc)


@router.post("/{fatura_id}/iptal", response_model=FaturaOut)
async def iptal_fatura(
    fatura_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> FaturaOut:
    try:
        return await service.gorunum(session, await service.iptal(session, principal.tenant_id, fatura_id))
    except _ERRORS as exc:
        raise _http(exc)
