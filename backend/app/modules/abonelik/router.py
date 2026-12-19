from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import yalniz_roller
from app.core.config import get_settings
from app.core.deps import Principal, get_principal, get_tenant_session
from app.core.roller import YONETICI
from app.modules.abonelik import service
from app.modules.abonelik.provider import MockProvider
from app.modules.abonelik.schemas import (
    AbonelikOut,
    DegistirIstek,
    DegistirOut,
    OdemeBildirimiIstek,
    OdemeBildirimiOut,
    OdemeBilgisiOut,
    OdemeIstek,
    OdemeOut,
    PlanListesiOut,
)

MOCK_ORTAMLAR = frozenset({"development", "test"})

router = APIRouter(prefix="/api/abonelik", tags=["abonelik"])


@router.get("", response_model=AbonelikOut)
async def durum(
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> AbonelikOut:
    return await service.abonelik_getir(session, principal.tenant_id)


@router.get("/planlar", response_model=PlanListesiOut)
async def plan_listesi(_: Principal = Depends(get_principal)) -> PlanListesiOut:
    return service.plan_listesi()


@router.post("/degistir", response_model=DegistirOut, dependencies=[yalniz_roller(YONETICI)])
async def degistir(
    body: DegistirIstek,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> DegistirOut:
    return await service.degistir(session, principal.tenant_id, body.plan)


@router.post("/odeme", response_model=OdemeOut, dependencies=[yalniz_roller(YONETICI)])
async def odeme(
    body: OdemeIstek,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> OdemeOut:
    if get_settings().app_env not in MOCK_ORTAMLAR:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bulunamadı")
    return await service.odeme(
        session, principal.tenant_id, body.basarili, MockProvider(basarili=body.basarili)
    )


@router.get("/odeme-bilgisi", response_model=OdemeBilgisiOut)
async def odeme_bilgisi(
    plan: Literal["baslangic", "profesyonel"] | None = Query(default=None),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> OdemeBilgisiOut:
    return await service.odeme_bilgisi(session, principal.tenant_id, plan)


@router.post(
    "/odeme-bildirimi",
    response_model=OdemeBildirimiOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[yalniz_roller(YONETICI)],
)
async def odeme_bildirimi(
    body: OdemeBildirimiIstek,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> OdemeBildirimiOut:
    kayit = await service.odeme_bildirimi_olustur(session, principal.tenant_id, body)
    return OdemeBildirimiOut.model_validate(kayit, from_attributes=True)


@router.get(
    "/odeme-bildirimleri",
    response_model=list[OdemeBildirimiOut],
    dependencies=[yalniz_roller(YONETICI)],
)
async def odeme_bildirimleri(
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> list[OdemeBildirimiOut]:
    kayitlar = await service.odeme_bildirimleri_listele(session, principal.tenant_id)
    return [OdemeBildirimiOut.model_validate(k, from_attributes=True) for k in kayitlar]
