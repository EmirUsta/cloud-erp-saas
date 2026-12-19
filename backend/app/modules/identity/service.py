from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import NullPool

from app.core import oturum
from app.core.config import get_settings
from app.core.db import set_tenant
from app.core.roller import ROLLER, YONETICI
from app.core.security import create_access_token, hash_password, verify_dummy, verify_password
from app.modules.identity import email_tokens, mfa_service
from app.modules.identity.models import Role, Tenant, User
from app.modules.identity.schemas import RegisterRequest

EPOSTA_DOGRULANMADI = "eposta_dogrulanmadi"
EPOSTA_DOGRULANMADI_MESAJI = "E-posta adresiniz doğrulanmadı"
SLUG_KULLANILAMIYOR_MESAJI = "Bu firma kısa adı kullanılamıyor, başka bir ad deneyin."
GELISTIRME_ORTAMLARI = ("development", "test")


class IdentityError(Exception):
    def __init__(self, status_code: int, detail: str, kod: str | None = None) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail
        self.kod = kod


@dataclass(frozen=True)
class GirisSonucu:
    access_token: str | None = None
    refresh_token: str | None = None
    mfa_token: str | None = None


def erisim_jetonu(user: User) -> str:
    return create_access_token(
        user_id=user.id,
        tenant_id=user.tenant_id,
        roles=[r.name for r in user.roles],
        version=user.token_version,
    )


def _dogrulanmis_olmali(user: User) -> None:
    if user.email_verified_at is None:
        raise IdentityError(403, EPOSTA_DOGRULANMADI_MESAJI, kod=EPOSTA_DOGRULANMADI)


async def _oturum_baslat(
    session: AsyncSession, user: User, *, ip: str | None, user_agent: str | None
) -> GirisSonucu:
    refresh = await oturum.oturum_ac(
        session,
        sahip_tur=oturum.KULLANICI,
        sahip_id=user.id,
        tenant_id=user.tenant_id,
        ip=ip,
        user_agent=user_agent,
    )
    return GirisSonucu(access_token=erisim_jetonu(user), refresh_token=refresh)


def kayit_bilgilendirme_mesaji(to: str) -> tuple[str, str, str]:
    return (
        to,
        "Yeni firma kaydı talebi",
        "Bu e-posta adresiyle yeni bir firma kaydı açılmak istendi. "
        "Bu talep size ait değilse bu e-postayı yok sayabilirsiniz.\n",
    )


async def register_user(session: AsyncSession, data: RegisterRequest) -> User | None:
    existing = await session.scalar(select(Tenant.id).where(Tenant.slug == data.tenant_slug))
    if existing is not None:
        raise IdentityError(409, SLUG_KULLANILAMIYOR_MESAJI)
    email = data.email.lower()
    if await session.scalar(select(func.kayitli_eposta_var(email))):
        return None
    tenant = Tenant(id=uuid.uuid4(), slug=data.tenant_slug, name=data.tenant_name)
    session.add(tenant)
    try:
        await session.flush()
    except IntegrityError:
        raise IdentityError(409, SLUG_KULLANILAMIYOR_MESAJI)
    await set_tenant(session, tenant.id)
    roles = {name: Role(tenant_id=tenant.id, name=name) for name in ROLLER}
    user = User(
        tenant_id=tenant.id,
        email=email,
        password_hash=hash_password(data.password),
        token_version=0,
        full_name=data.full_name,
        roles=[roles[YONETICI]],
    )
    session.add_all([*roles.values(), user])
    await session.flush()
    return user


async def login(
    session: AsyncSession,
    slug: str,
    email: str,
    password: str,
    *,
    ip: str | None,
    user_agent: str | None,
) -> GirisSonucu:
    tenant_id = await session.scalar(select(Tenant.id).where(Tenant.slug == slug))
    user = None
    if tenant_id is not None:
        await set_tenant(session, tenant_id)
        user = await session.scalar(
            select(User).where(User.tenant_id == tenant_id, User.email == email.lower())
        )
    if user is None:
        verify_dummy(password)
        raise IdentityError(401, "Invalid credentials")
    if not verify_password(password, user.password_hash) or not user.is_active:
        raise IdentityError(401, "Invalid credentials")
    _dogrulanmis_olmali(user)
    if user.totp_aktif:
        istek = mfa_service.MfaIstek(
            tur=mfa_service.TUR_KULLANICI,
            sub=user.id,
            ver=user.token_version,
            tenant_id=user.tenant_id,
        )
        return GirisSonucu(mfa_token=mfa_service.mfa_token_uret(istek))
    return await _oturum_baslat(session, user, ip=ip, user_agent=user_agent)


async def mfa_giris_tamamla(
    session: AsyncSession, user: User, *, ip: str | None, user_agent: str | None
) -> GirisSonucu:
    _dogrulanmis_olmali(user)
    return await _oturum_baslat(session, user, ip=ip, user_agent=user_agent)


async def refresh(session: AsyncSession, raw: str) -> GirisSonucu:
    try:
        yeni_raw, satir = await oturum.oturum_yenile(session, raw)
    except oturum.OturumHatasi:
        raise IdentityError(401, "Invalid refresh token")
    if satir.sahip_tur != oturum.KULLANICI or satir.tenant_id is None:
        await oturum.aile_kapat(session, satir.aile_id)
        raise IdentityError(401, "Invalid refresh token")
    user = await session.scalar(
        select(User).where(User.id == satir.sahip_id, User.tenant_id == satir.tenant_id)
    )
    if user is None or not user.is_active:
        await oturum.aile_kapat(session, satir.aile_id)
        raise IdentityError(401, "Invalid refresh token")
    if user.email_verified_at is None:
        await oturum.aile_kapat(session, satir.aile_id)
        raise IdentityError(403, EPOSTA_DOGRULANMADI_MESAJI, kod=EPOSTA_DOGRULANMADI)
    return GirisSonucu(access_token=erisim_jetonu(user), refresh_token=yeni_raw)


async def logout(session: AsyncSession, raw: str) -> None:
    await oturum.oturum_kapat(session, raw)


async def get_user(session: AsyncSession, user_id: uuid.UUID, tenant_id: uuid.UUID) -> User:
    await set_tenant(session, tenant_id)
    user = await session.scalar(
        select(User).where(User.id == user_id, User.tenant_id == tenant_id)
    )
    if user is None:
        raise IdentityError(404, "Kullanıcı bulunamadı")
    return user


async def logout_all(session: AsyncSession, user_id: uuid.UUID, tenant_id: uuid.UUID) -> None:
    await set_tenant(session, tenant_id)
    await session.execute(
        update(User)
        .where(User.id == user_id, User.tenant_id == tenant_id)
        .values(token_version=User.token_version + 1)
    )
    await oturum.tumunu_kapat(session, oturum.KULLANICI, user_id)


async def request_password_reset(
    session: AsyncSession, slug: str, email: str
) -> tuple[str, str] | None:
    tenant_id = await session.scalar(select(Tenant.id).where(Tenant.slug == slug))
    user = None
    if tenant_id is not None:
        await set_tenant(session, tenant_id)
        user = await session.scalar(
            select(User).where(User.tenant_id == tenant_id, User.email == email.lower())
        )
    if user is None or not user.is_active:
        await email_tokens.fake_issue(session)
        return None
    if await email_tokens.yakin_aktif_var(session, email_tokens.KIND_USER, user.id, email_tokens.RESET_PASSWORD):
        return None
    raw = await email_tokens.issue(session, email_tokens.KIND_USER, user.id, email_tokens.RESET_PASSWORD)
    return user.email, raw


async def confirm_password_reset(session: AsyncSession, token: str, new_password: str) -> None:
    subject = await email_tokens.consume(
        session, email_tokens.RESET_PASSWORD, token, email_tokens.KIND_USER
    )
    if subject is None:
        raise IdentityError(400, "Invalid or expired token")
    now = datetime.now(timezone.utc)
    await session.execute(
        update(User)
        .where(User.id == subject)
        .values(
            password_hash=hash_password(new_password),
            token_version=User.token_version + 1,
            email_verified_at=func.coalesce(User.email_verified_at, now),
        )
    )
    tenant_id = await session.scalar(select(User.tenant_id).where(User.id == subject))
    if tenant_id is not None:
        await set_tenant(session, tenant_id)
        await oturum.tumunu_kapat(session, oturum.KULLANICI, subject)


async def request_verification(
    session: AsyncSession, user_id: uuid.UUID, tenant_id: uuid.UUID
) -> tuple[str, str] | None:
    user = await get_user(session, user_id, tenant_id)
    if user.email_verified_at is not None:
        return None
    raw = await email_tokens.issue(session, email_tokens.KIND_USER, user.id, email_tokens.VERIFY_EMAIL)
    return user.email, raw


async def yeniden_dogrulama_talebi(
    session: AsyncSession, slug: str, email: str
) -> tuple[str, str] | None:
    tenant_id = await session.scalar(select(Tenant.id).where(Tenant.slug == slug))
    user = None
    if tenant_id is not None:
        await set_tenant(session, tenant_id)
        user = await session.scalar(
            select(User).where(User.tenant_id == tenant_id, User.email == email.lower())
        )
    if user is None or not user.is_active or user.email_verified_at is not None:
        await email_tokens.fake_issue(session)
        return None
    raw = await email_tokens.issue(session, email_tokens.KIND_USER, user.id, email_tokens.VERIFY_EMAIL)
    return user.email, raw


async def confirm_verification(session: AsyncSession, token: str) -> None:
    subject = await email_tokens.consume(
        session, email_tokens.VERIFY_EMAIL, token, email_tokens.KIND_USER
    )
    if subject is None:
        raise IdentityError(400, "Invalid or expired token")
    await session.execute(
        update(User)
        .where(User.id == subject, User.email_verified_at.is_(None))
        .values(email_verified_at=datetime.now(timezone.utc))
    )


async def change_password(
    session: AsyncSession,
    user_id: uuid.UUID,
    tenant_id: uuid.UUID,
    old: str,
    new: str,
    *,
    ip: str | None,
    user_agent: str | None,
) -> GirisSonucu:
    user = await get_user(session, user_id, tenant_id)
    if not verify_password(old, user.password_hash):
        raise IdentityError(400, "Invalid current password")
    user.password_hash = hash_password(new)
    user.token_version = user.token_version + 1
    await session.flush()
    await oturum.tumunu_kapat(session, oturum.KULLANICI, user.id)
    return await _oturum_baslat(session, user, ip=ip, user_agent=user_agent)


async def gelistirme_eposta_dogrula(email: str) -> None:
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE users SET email_verified_at = now() "
                    "WHERE email = :e AND email_verified_at IS NULL"
                ),
                {"e": email.lower()},
            )
    finally:
        await engine.dispose()
