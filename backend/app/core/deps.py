from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, replace
from typing import Any

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import onbellek
from app.core.db import get_sessionmaker, set_tenant
from app.core.security import decode_token
from app.modules.identity.models import User

bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Principal:
    user_id: uuid.UUID
    tenant_id: uuid.UUID
    roles: list[str]
    kind: str = "user"


SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


async def get_principal(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> Principal:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    try:
        payload = decode_token(creds.credentials, "access")
        principal = Principal(
            user_id=uuid.UUID(payload["sub"]),
            tenant_id=uuid.UUID(payload["tenant_id"]),
            roles=list(payload.get("roles", [])),
            kind=str(payload.get("kind", "user")),
        )
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token")
    if principal.kind == "user":
        principal = await _canli_kullanici(payload, principal)
        from app.modules.hesap.iptal import iptal_yazma_kontrolu

        await iptal_yazma_kontrolu(request, principal.tenant_id)
    if (
        "musavir" in principal.roles or principal.kind == "musavir_tenant"
    ) and request.method not in SAFE_METHODS:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Read-only access")
    if principal.kind == "musavir_tenant":
        await _require_active_link(payload, principal)
    return principal


async def _canli_kullanici(payload: dict[str, Any], principal: Principal) -> Principal:
    async with get_sessionmaker()() as session:
        async with session.begin():
            await set_tenant(session, principal.tenant_id)
            user = await session.scalar(
                select(User).where(User.id == principal.user_id, User.tenant_id == principal.tenant_id)
            )
    if user is None or not user.is_active or payload.get("ver", 0) != user.token_version:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Oturum geçersiz, lütfen tekrar giriş yapın")
    return replace(principal, roles=[r.name for r in user.roles])


async def _require_active_link(payload: dict[str, Any], principal: Principal) -> None:
    from app.modules.identity import baglam
    from app.modules.musavir.models import Musavir, MusavirFirma

    try:
        musavir_id = uuid.UUID(payload["musavir_id"])
        ver = int(payload.get("ver", 0))
    except (KeyError, ValueError, TypeError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token")
    async with get_sessionmaker()() as session:
        async with session.begin():
            await set_tenant(session, principal.tenant_id)
            await baglam.musavir_baglami(session, musavir_id)
            satir = (
                await session.execute(
                    select(Musavir.token_version, MusavirFirma.id)
                    .select_from(Musavir)
                    .outerjoin(
                        MusavirFirma,
                        and_(
                            MusavirFirma.musavir_id == Musavir.id,
                            MusavirFirma.tenant_id == principal.tenant_id,
                            MusavirFirma.durum == "aktif",
                        ),
                    )
                    .where(Musavir.id == musavir_id)
                )
            ).first()
    if satir is None or satir[0] != ver:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token")
    if satir[1] is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Access revoked")


async def get_tenant_session(
    request: Request,
    principal: Principal = Depends(get_principal),
) -> AsyncIterator[AsyncSession]:
    async with get_sessionmaker()() as session:
        async with session.begin():
            await set_tenant(session, principal.tenant_id)
            yield session
    if request.method not in SAFE_METHODS:
        await onbellek.gecersiz_kil(principal.tenant_id)
