from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import yazma
from app.core.deps import Principal, get_principal, get_tenant_session
from app.modules.fatura import service as fatura_service
from app.modules.fatura.schemas import FaturaOut
from app.modules.irsaliye import service
from app.modules.irsaliye.schemas import (
    IrsaliyeCreate,
    IrsaliyeFaturaBirlestir,
    IrsaliyeOut,
    IrsaliyeTip,
    IrsaliyeUpdate,
)

router = APIRouter(prefix="/api/irsaliye", tags=["irsaliye"], dependencies=[yazma("fatura")])

_ERRORS = (service.NotFoundError, service.StateError, service.ValidationFailure)


def _http(exc: Exception) -> HTTPException:
    if isinstance(exc, service.NotFoundError):
        return HTTPException(404, str(exc))
    if isinstance(exc, service.StateError):
        return HTTPException(409, str(exc))
    return HTTPException(422, str(exc))


@router.post("", response_model=IrsaliyeOut, status_code=201)
async def create_irsaliye(
    body: IrsaliyeCreate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> IrsaliyeOut:
    try:
        return await service.gorunum(session, await service.create(session, principal.tenant_id, body))
    except _ERRORS as exc:
        raise _http(exc)


@router.get("", response_model=list[IrsaliyeOut])
async def list_irsaliye(
    tip: IrsaliyeTip | None = None,
    durum: str | None = None,
    cari_id: uuid.UUID | None = None,
    faturalanmamis: bool = False,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> list[IrsaliyeOut]:
    irsaliyeler = await service.rapor_listesi(session, tip, durum, cari_id, faturalanmamis, limit, offset)
    return await service.gorunumler(session, irsaliyeler)


@router.post("/fatura", response_model=FaturaOut, status_code=201)
async def birlestirip_faturala(
    body: IrsaliyeFaturaBirlestir,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
):
    try:
        fatura = await service.faturaya_donustur(session, principal.tenant_id, body.irsaliye_ids)
        return await fatura_service.gorunum(session, fatura)
    except _ERRORS as exc:
        raise _http(exc)


@router.get("/{irsaliye_id}", response_model=IrsaliyeOut)
async def get_irsaliye(
    irsaliye_id: uuid.UUID, session: AsyncSession = Depends(get_tenant_session, scope="function")
) -> IrsaliyeOut:
    try:
        return await service.gorunum(session, await service.load(session, irsaliye_id))
    except _ERRORS as exc:
        raise _http(exc)


@router.get("/{irsaliye_id}/xml")
async def irsaliye_xml(
    irsaliye_id: uuid.UUID, session: AsyncSession = Depends(get_tenant_session, scope="function")
) -> Response:
    try:
        _, xml = await service.build_xml(session, irsaliye_id)
    except _ERRORS as exc:
        raise _http(exc)
    return Response(content=xml, media_type="application/xml")


@router.patch("/{irsaliye_id}", response_model=IrsaliyeOut)
async def update_irsaliye(
    irsaliye_id: uuid.UUID,
    body: IrsaliyeUpdate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> IrsaliyeOut:
    try:
        return await service.gorunum(session, await service.update(session, principal.tenant_id, irsaliye_id, body))
    except _ERRORS as exc:
        raise _http(exc)


@router.post("/{irsaliye_id}/onayla", response_model=IrsaliyeOut)
async def onayla_irsaliye(
    irsaliye_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> IrsaliyeOut:
    try:
        return await service.gorunum(session, await service.onayla(session, principal.tenant_id, irsaliye_id))
    except _ERRORS as exc:
        raise _http(exc)


@router.post("/{irsaliye_id}/iptal", response_model=IrsaliyeOut)
async def iptal_irsaliye(
    irsaliye_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> IrsaliyeOut:
    try:
        return await service.gorunum(session, await service.iptal(session, principal.tenant_id, irsaliye_id))
    except _ERRORS as exc:
        raise _http(exc)


@router.post("/{irsaliye_id}/fatura", response_model=FaturaOut, status_code=201)
async def irsaliyeden_fatura(
    irsaliye_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
):
    try:
        fatura = await service.faturaya_donustur(session, principal.tenant_id, [irsaliye_id])
        return await fatura_service.gorunum(session, fatura)
    except _ERRORS as exc:
        raise _http(exc)
