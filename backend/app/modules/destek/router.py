from __future__ import annotations

import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Principal, get_principal, get_tenant_session
from app.core.email import safe_send
from app.core.ratelimit import enforce
from app.modules.destek import bildirim, service
from app.modules.destek.ayar import get_destek_ayar
from app.modules.destek.models import DestekTalebi
from app.modules.destek.schemas import MesajAc, TalepAc, TalepDetayOut, TalepDurum, TalepOzetOut

router = APIRouter(prefix="/api/destek", tags=["destek"])

FIRMA_BASINA_DAKIKA_TALEP = 5
TALEP_RATE_BUCKET = "destek_talep"
TARAYICI_MAX = 255


def _http(exc: Exception) -> HTTPException:
    if isinstance(exc, service.NotFoundError):
        return HTTPException(404, str(exc))
    return HTTPException(409, str(exc))


def _tarayici(request: Request) -> str:
    return request.headers.get("user-agent", "").replace("\x00", "")[:TARAYICI_MAX]


@router.post("/talepler", response_model=TalepDetayOut, status_code=201)
async def talep_olustur(
    body: TalepAc,
    request: Request,
    background: BackgroundTasks,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> DestekTalebi:
    await enforce(request, TALEP_RATE_BUCKET, FIRMA_BASINA_DAKIKA_TALEP, str(principal.tenant_id))
    talep = await service.talep_ac(session, principal.tenant_id, principal.user_id, body, _tarayici(request))
    adres = get_destek_ayar().support_email
    if adres:
        konu, govde = bildirim.talep_bildirimi(talep, body.metin)
        background.add_task(safe_send, adres, konu, govde)
    return talep


@router.get("/talepler", response_model=list[TalepOzetOut])
async def talepleri_listele(
    durum: TalepDurum | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> list[DestekTalebi]:
    return await service.kullanici_talepleri_listele(
        session, principal.user_id, principal.roles, durum, limit, offset
    )


@router.get("/talepler/{talep_id}", response_model=TalepDetayOut)
async def talep_getir(
    talep_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> DestekTalebi:
    try:
        return await service.kullanici_talebi_getir(
            session, talep_id, principal.user_id, principal.roles
        )
    except service.NotFoundError as exc:
        raise _http(exc)


@router.post("/talepler/{talep_id}/mesajlar", response_model=TalepDetayOut, status_code=201)
async def mesaj_ekle(
    talep_id: uuid.UUID,
    body: MesajAc,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> DestekTalebi:
    try:
        return await service.kullanici_mesaji_ekle(
            session, principal.tenant_id, principal.user_id, principal.roles, talep_id, body
        )
    except (service.NotFoundError, service.StateError) as exc:
        raise _http(exc)


@router.post("/talepler/{talep_id}/kapat", response_model=TalepDetayOut)
async def talep_kapat(
    talep_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> DestekTalebi:
    try:
        return await service.kullanici_talebi_kapat(
            session, talep_id, principal.user_id, principal.roles
        )
    except service.NotFoundError as exc:
        raise _http(exc)
