from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import set_tenant
from app.core.roller import ROLLER, YONETICI
from app.core.security import hash_password
from app.modules.hesap.iptal import IPTAL_MESAJI, tenant_iptal_mi
from app.modules.identity import email_tokens
from app.modules.identity.models import KullaniciDavet, Role, Tenant, User
from app.modules.identity.service import IdentityError

DAVET_KOD_GUC = "app.davet_kod_hash"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def rol_adi(user: User) -> str | None:
    return next((r.name for r in user.roles if r.name in ROLLER), None)


async def kullanicilar(session: AsyncSession, tenant_id: uuid.UUID) -> list[User]:
    rows = await session.scalars(
        select(User).where(User.tenant_id == tenant_id).order_by(User.created_at, User.email)
    )
    return list(rows)


async def davet_et(
    session: AsyncSession, tenant_id: uuid.UUID, actor_id: uuid.UUID, email: str, rol: str
) -> tuple[KullaniciDavet, str]:
    email = email.lower()
    now = _now()
    if await session.scalar(select(User.id).where(User.tenant_id == tenant_id, User.email == email)) is not None:
        raise IdentityError(409, "Bu e-posta adresiyle bir kullanıcı zaten var")
    await session.execute(
        update(KullaniciDavet)
        .where(
            KullaniciDavet.tenant_id == tenant_id,
            KullaniciDavet.email == email,
            KullaniciDavet.kullanildi_at.is_(None),
            KullaniciDavet.son_kullanma > now,
        )
        .values(son_kullanma=now)
    )
    raw = secrets.token_urlsafe(32)
    davet = KullaniciDavet(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        email=email,
        rol=rol,
        kod_hash=email_tokens.hash_token(raw),
        son_kullanma=now + timedelta(days=get_settings().davet_kod_gun),
        davet_eden_user_id=actor_id,
    )
    session.add(davet)
    await session.flush()
    return davet, raw


async def davet_kabul(
    session: AsyncSession, kod: str, ad: str, parola: str
) -> tuple[str, str, str]:
    now = _now()
    kod_hash = email_tokens.hash_token(kod)
    await session.execute(
        text("SELECT set_config(:ad, :h, true)"), {"ad": DAVET_KOD_GUC, "h": kod_hash}
    )
    davet = await session.scalar(
        select(KullaniciDavet)
        .where(
            KullaniciDavet.kod_hash == kod_hash,
            KullaniciDavet.kullanildi_at.is_(None),
            KullaniciDavet.son_kullanma > now,
        )
        .with_for_update()
    )
    if davet is None:
        raise IdentityError(400, "Geçersiz veya süresi dolmuş davet kodu")
    await set_tenant(session, davet.tenant_id)
    if await tenant_iptal_mi(session, davet.tenant_id):
        raise IdentityError(403, IPTAL_MESAJI)
    from app.modules.abonelik.service import limit_kontrol

    await limit_kontrol(session, davet.tenant_id, "kullanici_davet")
    if await session.scalar(select(User.id).where(User.tenant_id == davet.tenant_id, User.email == davet.email)) is not None:
        raise IdentityError(409, "Bu e-posta adresiyle bir kullanıcı zaten var")
    role = await session.scalar(
        select(Role).where(Role.tenant_id == davet.tenant_id, Role.name == davet.rol)
    )
    if role is None:
        raise IdentityError(422, "Rol bulunamadı")
    user = User(
        id=uuid.uuid4(),
        tenant_id=davet.tenant_id,
        email=davet.email,
        password_hash=hash_password(parola),
        full_name=ad,
        token_version=0,
        roles=[role],
    )
    session.add(user)
    davet.kullanildi_at = now
    slug = await session.scalar(select(Tenant.slug).where(Tenant.id == davet.tenant_id))
    await session.flush()
    raw = await email_tokens.issue(session, email_tokens.KIND_USER, user.id, email_tokens.VERIFY_EMAIL)
    return slug or "", user.email, raw


async def guncelle(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    rol: str | None,
    is_active: bool | None,
) -> User:
    aktif_yoneticiler = set(
        await session.scalars(
            select(User.id)
            .where(
                User.tenant_id == tenant_id,
                User.is_active.is_(True),
                User.roles.any(Role.name == YONETICI),
            )
            .with_for_update()
        )
    )
    user = await session.scalar(
        select(User).where(User.id == user_id, User.tenant_id == tenant_id).with_for_update()
    )
    if user is None:
        raise IdentityError(404, "Kullanıcı bulunamadı")
    mevcut_rol = rol_adi(user)
    yeni_rol = rol if rol is not None else mevcut_rol
    yeni_aktif = is_active if is_active is not None else user.is_active
    son_yonetici_mi = user.id in aktif_yoneticiler and len(aktif_yoneticiler) <= 1
    if son_yonetici_mi and (yeni_rol != YONETICI or not yeni_aktif):
        raise IdentityError(409, "Firmadaki son yönetici pasifleştirilemez veya rolü düşürülemez")
    if yeni_rol != mevcut_rol:
        role = await session.scalar(
            select(Role).where(Role.tenant_id == tenant_id, Role.name == yeni_rol)
        )
        if role is None:
            raise IdentityError(422, "Rol bulunamadı")
        user.roles = [role]
    if yeni_aktif != user.is_active:
        user.is_active = yeni_aktif
        if not yeni_aktif:
            user.token_version = user.token_version + 1
    await session.flush()
    return user
