from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import yazma
from app.core.deps import Principal, get_principal, get_tenant_session
from app.core.email import EmailSender, get_email_sender
from app.core.ratelimit import enforce
from app.modules.fatura import service as fatura_service
from app.modules.fatura_belge import service
from app.modules.fatura_belge.pdf import PDF_MIME
from app.modules.fatura_belge.schemas import GonderIn, GonderimOut, get_ayar

router = APIRouter(prefix="/api/fatura", tags=["fatura-belge"], dependencies=[yazma("fatura")])

_ERRORS = (fatura_service.NotFoundError, fatura_service.StateError, fatura_service.ValidationFailure)


def _http(exc: Exception) -> HTTPException:
    if isinstance(exc, fatura_service.NotFoundError):
        return HTTPException(404, str(exc))
    if isinstance(exc, fatura_service.StateError):
        return HTTPException(409, str(exc))
    return HTTPException(422, str(exc))


@router.get("/{fatura_id}/pdf")
async def fatura_pdf(
    fatura_id: uuid.UUID,
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> Response:
    try:
        fatura, icerik = await service.pdf_olustur(session, fatura_id)
    except _ERRORS as exc:
        raise _http(exc)
    return Response(
        icerik,
        media_type=PDF_MIME,
        headers={"Content-Disposition": f'attachment; filename="{service.ek_dosya_adi(fatura)}"'},
    )


@router.post("/{fatura_id}/gonder", response_model=GonderimOut, status_code=201)
async def fatura_gonder(
    fatura_id: uuid.UUID,
    body: GonderIn,
    request: Request,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
    sender: EmailSender = Depends(get_email_sender),
) -> GonderimOut:
    tenant = str(principal.tenant_id)
    await enforce(request, "fatura_gonder", get_ayar().gonder_dakika_limiti, tenant, ip_bagimsiz=True)
    gunluk = await service.gunluk_gonder_limiti(session, principal.tenant_id)
    await enforce(request, "fatura_gonder", gunluk, tenant, ip_bagimsiz=True, window_seconds=service.GUN_SANIYE)
    try:
        kayit = await service.gonder(
            session, principal.tenant_id, principal.user_id, fatura_id, body, sender
        )
    except _ERRORS as exc:
        raise _http(exc)
    return (await service.gonderim_ciktilari(session, [kayit]))[0]


@router.get("/{fatura_id}/gonderimler", response_model=list[GonderimOut])
async def fatura_gonderimleri(
    fatura_id: uuid.UUID,
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> list[GonderimOut]:
    try:
        kayitlar = await service.gonderimler(session, fatura_id)
    except _ERRORS as exc:
        raise _http(exc)
    return await service.gonderim_ciktilari(session, kayitlar)
