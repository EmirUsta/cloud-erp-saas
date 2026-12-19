from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Principal, get_principal, get_tenant_session
from app.modules.hatirlatma import saat, service
from app.modules.hatirlatma.tahsilat_router import router as tahsilat_router
from app.modules.hatirlatma.schemas import AnahtarIstek, ErteleIstek, HatirlatmaListe, TercihSonuc

kisisel_router = APIRouter(prefix="/api/hatirlatmalar", tags=["hatirlatma"])


@kisisel_router.get("", response_model=HatirlatmaListe)
async def listele(
    gun: int = Query(7, ge=0, le=90),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> HatirlatmaListe:
    return await service.liste(session, principal.tenant_id, principal.user_id, saat.bugun(), gun)


@kisisel_router.post("/ertele", response_model=TercihSonuc)
async def ertele(
    istek: ErteleIstek,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> TercihSonuc:
    return await service.ertele(
        session, principal.tenant_id, principal.user_id, saat.bugun(), istek.anahtar, istek.gun
    )


@kisisel_router.post("/gizle", response_model=TercihSonuc)
async def gizle(
    istek: AnahtarIstek,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> TercihSonuc:
    return await service.gizle(session, principal.tenant_id, principal.user_id, istek.anahtar)


@kisisel_router.delete("/tercih/{anahtar}", status_code=status.HTTP_204_NO_CONTENT)
async def tercihi_kaldir(
    anahtar: str,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> Response:
    await service.tercihi_kaldir(session, principal.user_id, anahtar)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


router = APIRouter()
router.include_router(kisisel_router)
router.include_router(tahsilat_router)
