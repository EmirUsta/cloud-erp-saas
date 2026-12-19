from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import yalniz_roller
from app.core.config import get_settings
from app.core.deps import Principal, get_principal, get_tenant_session
from app.core.ratelimit import enforce
from app.core.roller import YONETICI
from app.core.security import verify_password
from app.modules.hesap import service
from app.modules.hesap.schemas import HesapDurumOut, IptalIstek
from app.modules.identity.models import User

router = APIRouter(prefix="/api/hesap", tags=["hesap"])


@router.get("/durum", response_model=HesapDurumOut)
async def durum(
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> HesapDurumOut:
    return await service.durum(session, principal.tenant_id)


@router.post("/iptal", response_model=HesapDurumOut, dependencies=[yalniz_roller(YONETICI)])
async def iptal(
    request: Request,
    body: IptalIstek,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> HesapDurumOut:
    await enforce(request, "hesap_iptal", get_settings().rate_limit_login_per_min, str(principal.user_id))
    user = await session.get(User, principal.user_id)
    if user is None or not verify_password(body.parola, user.password_hash):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Parola hatalı")
    return await service.iptal_et(session, principal.tenant_id, body.gerekce)


@router.post("/iptal-geri-al", response_model=HesapDurumOut, dependencies=[yalniz_roller(YONETICI)])
async def iptal_geri_al(
    request: Request,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> HesapDurumOut:
    await enforce(request, "hesap_geri_al", get_settings().rate_limit_login_per_min, str(principal.user_id))
    return await service.geri_al(session, principal.tenant_id)
