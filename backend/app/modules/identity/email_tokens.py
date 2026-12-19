from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.identity import baglam
from app.modules.identity.models import EmailToken

VERIFY_EMAIL = "verify_email"
RESET_PASSWORD = "reset_password"
KIND_USER = "user"
KIND_MUSAVIR = "musavir"
YENI_TOKEN_BEKLEME = timedelta(minutes=10)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


async def issue(session: AsyncSession, kind: str, subject_id: uuid.UUID, purpose: str) -> str:
    now = _now()
    await session.execute(
        update(EmailToken)
        .where(
            EmailToken.subject_kind == kind,
            EmailToken.subject_id == subject_id,
            EmailToken.purpose == purpose,
            EmailToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    raw = secrets.token_urlsafe(32)
    session.add(
        EmailToken(
            id=uuid.uuid4(),
            subject_kind=kind,
            subject_id=subject_id,
            purpose=purpose,
            token_hash=hash_token(raw),
            expires_at=now + timedelta(minutes=get_settings().email_token_minutes),
        )
    )
    await session.flush()
    return raw


async def yakin_aktif_var(session: AsyncSession, kind: str, subject_id: uuid.UUID, purpose: str) -> bool:
    now = _now()
    row = await session.scalar(
        select(EmailToken.id)
        .where(
            EmailToken.subject_kind == kind,
            EmailToken.subject_id == subject_id,
            EmailToken.purpose == purpose,
            EmailToken.used_at.is_(None),
            EmailToken.expires_at > now,
            EmailToken.created_at > func.now() - YENI_TOKEN_BEKLEME,
        )
        .limit(1)
    )
    return row is not None


async def consume(session: AsyncSession, purpose: str, raw: str, kind: str) -> uuid.UUID | None:
    now = _now()
    token_hash = hash_token(raw)
    await baglam.guc_ayarla(session, baglam.EMAIL_TOKEN_GUC, token_hash)
    row = (
        await session.execute(
            update(EmailToken)
            .where(
                EmailToken.token_hash == token_hash,
                EmailToken.purpose == purpose,
                EmailToken.subject_kind == kind,
                EmailToken.used_at.is_(None),
                EmailToken.expires_at > now,
            )
            .values(used_at=now)
            .returning(EmailToken.subject_id)
        )
    ).first()
    if row is None:
        return None
    if kind == KIND_USER:
        await baglam.guc_ayarla(session, baglam.EMAIL_SUBJECT_USER_GUC, str(row[0]))
    elif kind == KIND_MUSAVIR:
        await baglam.musavir_baglami(session, row[0])
    return row[0]


async def fake_issue(session: AsyncSession) -> None:
    await session.execute(
        update(EmailToken)
        .where(EmailToken.subject_id == uuid.uuid4(), EmailToken.used_at.is_(None))
        .values(used_at=_now())
    )
    await session.execute(
        select(EmailToken.id).where(
            EmailToken.token_hash == hash_token(secrets.token_urlsafe(32))
        )
    )


def link(path: str, raw: str) -> str:
    return f"{get_settings().frontend_base_url.rstrip('/')}{path}?token={raw}"


def verify_message(to: str, raw: str, prefix: str = "") -> tuple[str, str, str]:
    url = link(f"{prefix}/verify-email", raw)
    return to, "E-posta adresinizi doğrulayın", f"E-posta adresinizi doğrulamak için bağlantıya tıklayın:\n{url}\n"


def reset_message(to: str, raw: str, prefix: str = "") -> tuple[str, str, str]:
    url = link(f"{prefix}/reset-password", raw)
    return to, "Parola sıfırlama", f"Parolanızı sıfırlamak için bağlantıya tıklayın:\n{url}\nBu isteği siz yapmadıysanız yok sayın.\n"
