from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import yalniz_roller
from app.core.config import get_settings
from app.core.deps import Principal, get_principal, get_tenant_session
from app.core.ratelimit import enforce
from app.core.roller import YONETICI
from app.modules.identity import kullanici_service
from app.modules.identity.kullanici_schemas import (
    DavetCreate,
    DavetOlusturOut,
    KullaniciGuncelle,
    KullaniciOut,
)
from app.modules.identity.models import User
from app.modules.identity.service import IdentityError

router = APIRouter(
    prefix="/api/kullanicilar",
    tags=["kullanicilar"],
    dependencies=[yalniz_roller(YONETICI)],
)


def _http(exc: IdentityError) -> HTTPException:
    return HTTPException(exc.status_code, exc.detail)


def _cikti(user: User) -> KullaniciOut:
    return KullaniciOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        rol=kullanici_service.rol_adi(user),
        is_active=user.is_active,
        email_verified=user.email_verified_at is not None,
        iki_asamali_aktif=user.totp_aktif,
        created_at=user.created_at,
    )


@router.get("", response_model=list[KullaniciOut])
async def listele(
    limit: int = Query(500, ge=1, le=500),
    offset: int = Query(0, ge=0),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session),
) -> list[KullaniciOut]:
    kullanicilar = sorted(
        await kullanici_service.kullanicilar(session, principal.tenant_id),
        key=lambda u: (u.created_at, u.email, u.id),
    )
    return [_cikti(u) for u in kullanicilar[offset : offset + limit]]


@router.post("/davet", response_model=DavetOlusturOut, status_code=201)
async def davet(
    request: Request,
    body: DavetCreate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session),
) -> DavetOlusturOut:
    await enforce(request, "kullanici_davet", get_settings().rate_limit_davet_per_min)
    from app.modules.abonelik.service import limit_kontrol

    await limit_kontrol(session, principal.tenant_id, "kullanici_davet")
    try:
        kayit, kod = await kullanici_service.davet_et(
            session, principal.tenant_id, principal.user_id, body.email, body.rol
        )
    except IdentityError as exc:
        raise _http(exc)
    return DavetOlusturOut(
        email=kayit.email, rol=body.rol, kod=kod, kod_son_kullanma=kayit.son_kullanma
    )


@router.patch("/{user_id}", response_model=KullaniciOut)
async def guncelle(
    user_id: uuid.UUID,
    body: KullaniciGuncelle,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session),
) -> KullaniciOut:
    try:
        user = await kullanici_service.guncelle(
            session, principal.tenant_id, user_id, body.rol, body.is_active
        )
    except IdentityError as exc:
        raise _http(exc)
    return _cikti(user)
