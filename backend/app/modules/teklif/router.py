from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import yazma
from app.core.deps import Principal, get_principal, get_tenant_session
from app.modules.fatura_belge.pdf import PDF_MIME
from app.modules.teklif import pdf, service
from app.modules.teklif.schemas import TeklifCreate, TeklifDurum, TeklifGonderIn, TeklifOut, TeklifUpdate

router = APIRouter(prefix="/api/teklif", tags=["teklif"], dependencies=[yazma("fatura")])

_ERRORS = (service.NotFoundError, service.StateError, service.ValidationFailure)


def _http(exc: Exception) -> HTTPException:
    if isinstance(exc, service.NotFoundError):
        return HTTPException(404, str(exc))
    if isinstance(exc, service.StateError):
        return HTTPException(409, str(exc))
    return HTTPException(422, str(exc))


@router.get("", response_model=list[TeklifOut])
async def list_teklif(
    durum: TeklifDurum | None = None,
    cari_id: uuid.UUID | None = None,
    q: str | None = Query(None, max_length=100),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> list[TeklifOut]:
    teklifler = await service.liste(
        session,
        durum=durum.value if durum is not None else None,
        cari_id=cari_id,
        q=q,
        limit=limit,
        offset=offset,
    )
    return await service.gorunumler(session, teklifler)


@router.post("", response_model=TeklifOut, status_code=201)
async def create_teklif(
    body: TeklifCreate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> TeklifOut:
    try:
        teklif = await service.create(session, principal.tenant_id, principal.user_id, body)
        return await service.gorunum(session, teklif)
    except _ERRORS as exc:
        raise _http(exc)


@router.get("/{teklif_id}", response_model=TeklifOut)
async def get_teklif(
    teklif_id: uuid.UUID,
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> TeklifOut:
    try:
        return await service.gorunum(session, await service.load(session, teklif_id))
    except _ERRORS as exc:
        raise _http(exc)


@router.patch("/{teklif_id}", response_model=TeklifOut)
async def update_teklif(
    teklif_id: uuid.UUID,
    body: TeklifUpdate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> TeklifOut:
    try:
        return await service.gorunum(session, await service.update(session, principal.tenant_id, teklif_id, body))
    except _ERRORS as exc:
        raise _http(exc)


@router.post("/{teklif_id}/gonder", response_model=TeklifOut)
async def gonder_teklif(
    teklif_id: uuid.UUID,
    body: TeklifGonderIn | None = None,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> TeklifOut:
    govde = body or TeklifGonderIn()
    try:
        teklif = await service.gonder(
            session,
            principal.tenant_id,
            teklif_id,
            eposta=govde.eposta,
            alici=str(govde.alici) if govde.alici is not None else None,
            mesaj=govde.mesaj,
        )
        return await service.gorunum(session, teklif)
    except _ERRORS as exc:
        raise _http(exc)


@router.post("/{teklif_id}/kabul", response_model=TeklifOut)
async def kabul_teklif(
    teklif_id: uuid.UUID,
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> TeklifOut:
    try:
        return await service.gorunum(session, await service.kabul(session, teklif_id))
    except _ERRORS as exc:
        raise _http(exc)


@router.post("/{teklif_id}/ret", response_model=TeklifOut)
async def ret_teklif(
    teklif_id: uuid.UUID,
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> TeklifOut:
    try:
        return await service.gorunum(session, await service.ret(session, teklif_id))
    except _ERRORS as exc:
        raise _http(exc)


@router.post("/{teklif_id}/faturala", response_model=TeklifOut)
async def faturala_teklif(
    teklif_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> TeklifOut:
    try:
        return await service.gorunum(session, await service.faturala(session, principal.tenant_id, teklif_id))
    except _ERRORS as exc:
        raise _http(exc)


@router.get("/{teklif_id}/pdf")
async def teklif_pdf(
    teklif_id: uuid.UUID,
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> Response:
    try:
        teklif, icerik = await pdf.pdf_olustur(session, teklif_id)
    except _ERRORS as exc:
        raise _http(exc)
    return Response(
        content=icerik,
        media_type=PDF_MIME,
        headers={"Content-Disposition": f'inline; filename="{pdf.ek_dosya_adi(teklif)}"'},
    )
