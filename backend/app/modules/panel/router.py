from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import yazma
from app.core.deps import Principal, get_principal, get_tenant_session
from app.modules.panel import service
from app.modules.panel.schemas import KurulumDurumu, PanelOzet

router = APIRouter(prefix="/api/panel", tags=["panel"], dependencies=[yazma("yalniz_okuma")])


@router.get("/ozet", response_model=PanelOzet)
async def panel_ozet(session: AsyncSession = Depends(get_tenant_session, scope="function")) -> PanelOzet:
    return await service.ozet(session)


@router.get("/kurulum", response_model=KurulumDurumu)
async def panel_kurulum(
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> KurulumDurumu:
    return await service.kurulum_durumu(session, principal.tenant_id)
