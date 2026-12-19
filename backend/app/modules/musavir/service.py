from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import jwt
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_sessionmaker, set_tenant
from app.core.security import hash_password, verify_dummy, verify_password
from app.core.zaman import bugun_istanbul
from app.modules.cari_hareket.models import CariHareket
from app.modules.fatura.models import Fatura
from app.modules.hesap.iptal import IPTAL_MESAJI, tenant_iptal_mi
from app.modules.identity import baglam, email_tokens, mfa_service
from app.modules.identity.models import Tenant
from app.modules.musavir.models import Musavir, MusavirFirma
from app.modules.musavir.schemas import OzetFirma, TenantToken

TENANT_TOKEN_MINUTES = 15
MUSAVIR_ACCESS = "musavir_access"


class MusavirError(Exception):
    def __init__(self, status_code: int, detail: str, *, kod: str | None = None) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail
        self.kod = kod


def _encode(payload: dict[str, Any], delta: timedelta) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    body = {**payload, "iat": now, "exp": now + delta}
    return jwt.encode(body, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_musavir_token(token: str, expected_type: str) -> uuid.UUID:
    return _decode(token, expected_type)[0]


async def _guncel_surum(musavir_id: uuid.UUID) -> int | None:
    async with get_sessionmaker()() as session:
        async with session.begin():
            await baglam.musavir_baglami(session, musavir_id)
            return await session.scalar(select(Musavir.token_version).where(Musavir.id == musavir_id))


async def canli_musavir_id(token: str) -> uuid.UUID:
    try:
        musavir_id, payload = _decode(token, MUSAVIR_ACCESS)
        ver = int(payload.get("ver", 0))
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        raise MusavirError(401, "Invalid token")
    if await _guncel_surum(musavir_id) != ver:
        raise MusavirError(401, "Invalid token")
    return musavir_id


def _decode(token: str, expected_type: str) -> tuple[uuid.UUID, dict[str, Any]]:
    settings = get_settings()
    payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    if payload.get("type") != expected_type or payload.get("kind") != "musavir":
        raise jwt.InvalidTokenError("wrong token")
    if "tenant_id" in payload:
        raise jwt.InvalidTokenError("wrong token")
    return uuid.UUID(payload["musavir_id"]), payload


def issue_access_token(musavir_id: uuid.UUID, version: int = 0) -> str:
    settings = get_settings()
    base = {"sub": str(musavir_id), "musavir_id": str(musavir_id), "kind": "musavir"}
    return _encode(
        {**base, "type": MUSAVIR_ACCESS, "ver": version},
        timedelta(minutes=settings.access_token_minutes),
    )


def issue_tenant_token(musavir_id: uuid.UUID, tenant_id: uuid.UUID, version: int) -> TenantToken:
    token = _encode(
        {
            "sub": str(musavir_id),
            "musavir_id": str(musavir_id),
            "tenant_id": str(tenant_id),
            "roles": ["musavir"],
            "kind": "musavir_tenant",
            "type": "access",
            "ver": version,
        },
        timedelta(minutes=TENANT_TOKEN_MINUTES),
    )
    return TenantToken(
        access_token=token, expires_in=TENANT_TOKEN_MINUTES * 60, tenant_id=tenant_id
    )


async def giris_ara(session: AsyncSession, email: str) -> uuid.UUID | None:
    return await session.scalar(text("SELECT musavir_giris_ara(:e)").bindparams(e=email.lower()))


async def _ara_ve_bagla(session: AsyncSession, email: str) -> Musavir | None:
    musavir_id = await giris_ara(session, email)
    if musavir_id is None:
        return None
    await baglam.musavir_baglami(session, musavir_id)
    return await session.scalar(select(Musavir).where(Musavir.id == musavir_id))


def _mevcut_hesap_bilgisi(email: str) -> tuple[str, str, str]:
    return (
        email,
        "Hesabınız zaten kayıtlı",
        "Bu e-posta adresiyle bir müşavir hesabı zaten var. Yeni bir kayıt oluşturulmadı.\n"
        "Bu isteği siz yapmadıysanız hesabınıza giriş yapmayın ve parolanızı sıfırlayın.\n",
    )


async def register(
    session: AsyncSession, email: str, password: str, ad: str
) -> tuple[str, str, str]:
    email = email.lower()
    if await giris_ara(session, email) is not None:
        return _mevcut_hesap_bilgisi(email)
    yeni_id = uuid.uuid4()
    await baglam.musavir_baglami(session, yeni_id)
    musavir = Musavir(
        id=yeni_id, email=email, password_hash=hash_password(password), ad=ad, token_version=0
    )
    try:
        async with session.begin_nested():
            session.add(musavir)
    except IntegrityError:
        return _mevcut_hesap_bilgisi(email)
    raw = await email_tokens.issue(
        session, email_tokens.KIND_MUSAVIR, musavir.id, email_tokens.VERIFY_EMAIL
    )
    return email_tokens.verify_message(musavir.email, raw, prefix="/musavir")


async def login(session: AsyncSession, email: str, password: str) -> tuple[Musavir, str | None]:
    musavir = await _ara_ve_bagla(session, email)
    if musavir is None:
        verify_dummy(password)
        raise MusavirError(401, "Invalid credentials")
    if not verify_password(password, musavir.password_hash):
        raise MusavirError(401, "Invalid credentials")
    _require_verified_for_login(musavir)
    if musavir.totp_aktif:
        istek = mfa_service.MfaIstek(
            tur=mfa_service.TUR_MUSAVIR, sub=musavir.id, ver=musavir.token_version, tenant_id=None
        )
        return musavir, mfa_service.mfa_token_uret(istek)
    return musavir, None


async def erisim_yenile(session: AsyncSession, musavir_id: uuid.UUID) -> str:
    musavir = await get_musavir(session, musavir_id)
    _require_verified_for_login(musavir)
    return issue_access_token(musavir.id, musavir.token_version)


async def logout_all(session: AsyncSession, musavir_id: uuid.UUID) -> None:
    await baglam.musavir_baglami(session, musavir_id)
    await session.execute(
        update(Musavir)
        .where(Musavir.id == musavir_id)
        .values(token_version=Musavir.token_version + 1)
    )


async def get_musavir(session: AsyncSession, musavir_id: uuid.UUID) -> Musavir:
    await baglam.musavir_baglami(session, musavir_id)
    musavir = await session.scalar(select(Musavir).where(Musavir.id == musavir_id))
    if musavir is None:
        raise MusavirError(401, "Invalid token")
    return musavir


def hash_kod(kod: str) -> str:
    return hashlib.sha256(kod.encode()).hexdigest()


def _yeni_kod() -> tuple[str, str, datetime]:
    kod = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + timedelta(days=get_settings().davet_kod_gun)
    return kod, hash_kod(kod), expires


async def davet_et(
    session: AsyncSession, tenant_id: uuid.UUID, user_id: uuid.UUID, email: str
) -> tuple[MusavirFirma, str]:
    email = email.lower()
    kod, kod_hash, expires = _yeni_kod()
    link = await session.scalar(
        select(MusavirFirma).where(MusavirFirma.tenant_id == tenant_id, MusavirFirma.email == email)
    )
    if link is None:
        link = MusavirFirma(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            email=email,
            musavir_id=None,
            durum="davet",
            davet_eden_user_id=user_id,
        )
        session.add(link)
    elif link.durum == "iptal":
        link.durum = "davet"
        link.musavir_id = None
        link.davet_eden_user_id = user_id
        link.kabul_tarihi = None
    else:
        raise MusavirError(409, "Bu kişi zaten davet edilmiş")
    link.kod_hash = kod_hash
    link.kod_son_kullanma = expires
    await session.flush()
    return link, kod


async def firma_musavirleri(session: AsyncSession, tenant_id: uuid.UUID) -> list[MusavirFirma]:
    rows = await session.scalars(
        select(MusavirFirma)
        .where(MusavirFirma.tenant_id == tenant_id, MusavirFirma.durum != "iptal")
        .order_by(MusavirFirma.created_at)
    )
    return list(rows)


async def firma_musavir_adlari(session: AsyncSession, tenant_id: uuid.UUID) -> dict[uuid.UUID, str]:
    rows = await session.execute(
        text("SELECT musavir_id, ad FROM musavir_firma_gorunumu WHERE tenant_id = :t").bindparams(t=tenant_id)
    )
    return {musavir_id: ad for musavir_id, ad in rows.all()}


async def erisim_iptal(session: AsyncSession, tenant_id: uuid.UUID, link_id: uuid.UUID) -> None:
    link = await session.scalar(
        select(MusavirFirma).where(MusavirFirma.id == link_id, MusavirFirma.tenant_id == tenant_id)
    )
    if link is None or link.durum == "iptal":
        raise MusavirError(404, "Bulunamadı")
    link.durum = "iptal"
    link.kod_hash = None
    link.kod_son_kullanma = None


def _require_verified(musavir: Musavir) -> None:
    if musavir.email_verified_at is None:
        raise MusavirError(403, "email not verified")


def _require_verified_for_login(musavir: Musavir) -> None:
    if musavir.email_verified_at is None:
        raise MusavirError(
            403, "E-posta adresiniz doğrulanmadı", kod="eposta_dogrulanmadi"
        )


async def davet_kabul(session: AsyncSession, musavir_id: uuid.UUID, kod: str) -> None:
    _require_verified(await get_musavir(session, musavir_id))
    await baglam.musavir_davet_baglami(session, hash_kod(kod))
    link = await session.scalar(
        select(MusavirFirma)
        .where(
            MusavirFirma.kod_hash == hash_kod(kod),
            MusavirFirma.durum == "davet",
            MusavirFirma.kod_son_kullanma > datetime.now(timezone.utc),
        )
        .with_for_update()
    )
    if link is None:
        raise MusavirError(404, "Invalid invitation code")
    if await tenant_iptal_mi(session, link.tenant_id):
        raise MusavirError(403, IPTAL_MESAJI)
    await baglam.musavir_baglami(session, musavir_id)
    existing = await session.scalar(
        select(MusavirFirma.id).where(
            MusavirFirma.musavir_id == musavir_id,
            MusavirFirma.tenant_id == link.tenant_id,
            MusavirFirma.id != link.id,
        )
    )
    if existing is not None:
        raise MusavirError(404, "Invalid invitation code")
    link.musavir_id = musavir_id
    link.durum = "aktif"
    link.kabul_tarihi = datetime.now(timezone.utc)
    link.kod_hash = None
    link.kod_son_kullanma = None
    await session.flush()


async def aktif_firmalar(
    session: AsyncSession,
    musavir_id: uuid.UUID,
    *,
    limit: int | None = None,
    offset: int = 0,
) -> list[Tenant]:
    await baglam.musavir_baglami(session, musavir_id)
    stmt = (
        select(Tenant)
        .join(MusavirFirma, MusavirFirma.tenant_id == Tenant.id)
        .where(MusavirFirma.musavir_id == musavir_id, MusavirFirma.durum == "aktif")
        .order_by(Tenant.name, Tenant.id)
    )
    if offset:
        stmt = stmt.offset(offset)
    if limit is not None:
        stmt = stmt.limit(limit)
    rows = await session.scalars(stmt)
    return list(rows)


async def tenant_token(
    session: AsyncSession, musavir_id: uuid.UUID, tenant_id: uuid.UUID
) -> TenantToken:
    musavir = await get_musavir(session, musavir_id)
    _require_verified(musavir)
    await baglam.musavir_baglami(session, musavir_id)
    link = await session.scalar(
        select(MusavirFirma.id).where(
            MusavirFirma.musavir_id == musavir_id,
            MusavirFirma.tenant_id == tenant_id,
            MusavirFirma.durum == "aktif",
        )
    )
    if link is None:
        raise MusavirError(403, "No active access to this tenant")
    return issue_tenant_token(musavir_id, tenant_id, musavir.token_version)


async def _firma_ozeti(oturum: AsyncSession, tenant: Tenant, today: date) -> OzetFirma:
    out = OzetFirma(tenant_id=tenant.id, ad=tenant.name, slug=tenant.slug)
    month_start = today.replace(day=1)
    next_month = (month_start + timedelta(days=32)).replace(day=1)
    try:
        async with oturum.begin():
            await set_tenant(oturum, tenant.id)
            borc = func.coalesce(
                func.sum(CariHareket.tutar).filter(CariHareket.tip == "borc"), 0
            )
            alacak = func.coalesce(
                func.sum(CariHareket.tutar).filter(CariHareket.tip == "alacak"), 0
            )
            bakiye_sorgu = select(borc - alacak).where(CariHareket.tenant_id == tenant.id).scalar_subquery()
            taslak_sorgu = (
                select(func.count(Fatura.id))
                .where(Fatura.tenant_id == tenant.id, Fatura.durum == "taslak")
                .scalar_subquery()
            )
            matrah_sorgu = (
                select(func.coalesce(func.sum(Fatura.matrah), 0))
                .where(
                    Fatura.tenant_id == tenant.id,
                    Fatura.tip == "satis",
                    Fatura.durum == "onayli",
                    Fatura.tarih >= month_start,
                    Fatura.tarih < next_month,
                )
                .scalar_subquery()
            )
            satir = (await oturum.execute(select(bakiye_sorgu, taslak_sorgu, matrah_sorgu))).one()
        bakiye, taslak, matrah = satir
        out.cari_bakiye = Decimal(bakiye or 0)
        out.taslak_fatura_sayisi = int(taslak or 0)
        out.ay_onayli_satis_matrah = Decimal(matrah or 0)
    except Exception:
        out.hata = "Ozet alinamadi"
    return out


async def ozet(
    session: AsyncSession,
    musavir_id: uuid.UUID,
    *,
    limit: int | None = None,
    offset: int = 0,
) -> list[OzetFirma]:
    firmalar = await aktif_firmalar(session, musavir_id, limit=limit, offset=offset)
    today = bugun_istanbul()
    if not firmalar:
        return []
    out: list[OzetFirma] = []
    async with get_sessionmaker()() as oturum:
        for t in firmalar:
            out.append(await _firma_ozeti(oturum, t, today))
    return out


async def request_password_reset(session: AsyncSession, email: str) -> tuple[str, str] | None:
    musavir = await _ara_ve_bagla(session, email)
    if musavir is None:
        await email_tokens.fake_issue(session)
        return None
    await baglam.musavir_baglami(session, musavir.id)
    if await email_tokens.yakin_aktif_var(session, email_tokens.KIND_MUSAVIR, musavir.id, email_tokens.RESET_PASSWORD):
        return None
    raw = await email_tokens.issue(
        session, email_tokens.KIND_MUSAVIR, musavir.id, email_tokens.RESET_PASSWORD
    )
    return musavir.email, raw


async def confirm_password_reset(session: AsyncSession, token: str, new_password: str) -> None:
    subject = await email_tokens.consume(
        session, email_tokens.RESET_PASSWORD, token, email_tokens.KIND_MUSAVIR
    )
    if subject is None:
        raise MusavirError(400, "Invalid or expired token")
    await session.execute(
        update(Musavir)
        .where(Musavir.id == subject)
        .values(
            password_hash=hash_password(new_password),
            token_version=Musavir.token_version + 1,
            email_verified_at=func.coalesce(Musavir.email_verified_at, datetime.now(timezone.utc)),
        )
    )


async def request_verification(session: AsyncSession, musavir_id: uuid.UUID) -> tuple[str, str] | None:
    musavir = await get_musavir(session, musavir_id)
    if musavir.email_verified_at is not None:
        return None
    await baglam.musavir_baglami(session, musavir_id)
    raw = await email_tokens.issue(
        session, email_tokens.KIND_MUSAVIR, musavir.id, email_tokens.VERIFY_EMAIL
    )
    return musavir.email, raw


async def yeniden_dogrulama_talebi(session: AsyncSession, email: str) -> tuple[str, str] | None:
    musavir = await _ara_ve_bagla(session, email)
    if musavir is None or musavir.email_verified_at is not None:
        await email_tokens.fake_issue(session)
        return None
    raw = await email_tokens.issue(
        session, email_tokens.KIND_MUSAVIR, musavir.id, email_tokens.VERIFY_EMAIL
    )
    return musavir.email, raw


async def confirm_verification(session: AsyncSession, token: str) -> None:
    subject = await email_tokens.consume(
        session, email_tokens.VERIFY_EMAIL, token, email_tokens.KIND_MUSAVIR
    )
    if subject is None:
        raise MusavirError(400, "Invalid or expired token")
    await session.execute(
        update(Musavir)
        .where(Musavir.id == subject, Musavir.email_verified_at.is_(None))
        .values(email_verified_at=datetime.now(timezone.utc))
    )


async def change_password(
    session: AsyncSession, musavir_id: uuid.UUID, old: str, new: str
) -> str:
    musavir = await get_musavir(session, musavir_id)
    if not verify_password(old, musavir.password_hash):
        raise MusavirError(400, "Invalid current password")
    musavir.password_hash = hash_password(new)
    musavir.token_version = musavir.token_version + 1
    await session.flush()
    return issue_access_token(musavir.id, musavir.token_version)
