from __future__ import annotations

import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import secretbox, totp
from app.core.config import get_settings
from app.core.db import set_tenant
from app.core.security import verify_password
from app.modules.identity import baglam
from app.modules.identity.models import MfaKurtarmaKodu, User
from app.modules.musavir.models import Musavir

TUR_KULLANICI = "user"
TUR_MUSAVIR = "musavir"
MFA_TOKEN_TIP = "mfa"
MFA_TOKEN_DAKIKA = 5
KURTARMA_ADET = 10
KURTARMA_ALFABE = "abcdefghjkmnpqrstuvwxyz23456789"
AKTIF_DEGIL = "İki aşamalı doğrulama açık değil"
ZATEN_AKTIF = "İki aşamalı doğrulama zaten açık"


class MfaError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


@dataclass(frozen=True)
class MfaIstek:
    tur: str
    sub: uuid.UUID
    ver: int
    tenant_id: uuid.UUID | None


def _model(tur: str) -> type[User] | type[Musavir]:
    return User if tur == TUR_KULLANICI else Musavir


async def ozne_getir(
    session: AsyncSession, tur: str, sub: uuid.UUID, tenant_id: uuid.UUID | None = None
) -> User | Musavir:
    if tur == TUR_KULLANICI:
        row = await session.scalar(select(User).where(User.id == sub, User.tenant_id == tenant_id))
    else:
        await baglam.musavir_baglami(session, sub)
        row = await session.scalar(select(Musavir).where(Musavir.id == sub))
    if row is None:
        raise MfaError(404, "Kullanıcı bulunamadı")
    return row


def _parola_kontrol(row: User | Musavir, parola: str) -> None:
    if not verify_password(parola, row.password_hash):
        raise MfaError(400, "Invalid current password")


def _kurtarma_normalize(kod: str) -> str:
    return re.sub(r"[\s-]", "", kod).lower()


def _kod_totp_mi(kod: str) -> bool:
    return len(kod) == totp.DIGITS and kod.isascii() and kod.isdigit()


def _yeni_kurtarma_kodlari() -> list[str]:
    kodlar = []
    for _ in range(KURTARMA_ADET):
        ham = "".join(secrets.choice(KURTARMA_ALFABE) for _ in range(10))
        kodlar.append(f"{ham[:5]}-{ham[5:]}")
    return kodlar


async def _kurtarma_yenile(session: AsyncSession, tur: str, row_id: uuid.UUID) -> list[str]:
    await session.execute(
        delete(MfaKurtarmaKodu).where(
            MfaKurtarmaKodu.subject_kind == tur, MfaKurtarmaKodu.subject_id == row_id
        )
    )
    kodlar = _yeni_kurtarma_kodlari()
    session.add_all(
        [
            MfaKurtarmaKodu(
                subject_kind=tur,
                subject_id=row_id,
                code_hash=secretbox.kurtarma_hash(_kurtarma_normalize(kod)),
            )
            for kod in kodlar
        ]
    )
    return kodlar


async def kurulum(session: AsyncSession, tur: str, row: User | Musavir, parola: str) -> tuple[str, str]:
    _parola_kontrol(row, parola)
    if row.totp_aktif:
        raise MfaError(409, ZATEN_AKTIF)
    secret = totp.yeni_gizli_anahtar()
    row.totp_secret_enc = secretbox.sifrele(secret)
    row.totp_son_adim = None
    await session.flush()
    return secret, totp.otpauth_uri(secret, row.email, get_settings().urun_adi)


async def etkinlestir(session: AsyncSession, tur: str, row: User | Musavir, kod: str) -> list[str]:
    if row.totp_aktif:
        raise MfaError(409, ZATEN_AKTIF)
    if not row.totp_secret_enc:
        raise MfaError(400, "Önce kurulumu başlatın")
    adim = totp.dogrula(secretbox.coz(row.totp_secret_enc), kod.strip(), None)
    if adim is None:
        raise MfaError(400, "Invalid verification code")
    row.totp_aktif = True
    row.totp_son_adim = adim
    kodlar = await _kurtarma_yenile(session, tur, row.id)
    await session.flush()
    return kodlar


async def kod_tuket(session: AsyncSession, tur: str, row: User | Musavir, kod: str) -> bool:
    temiz = kod.strip()
    if not row.totp_aktif or not row.totp_secret_enc:
        return False
    if _kod_totp_mi(temiz):
        adim = totp.dogrula(secretbox.coz(row.totp_secret_enc), temiz, row.totp_son_adim)
        if adim is None:
            return False
        sonuc = await session.execute(
            update(_model(tur))
            .where(
                _model(tur).id == row.id,
                (_model(tur).totp_son_adim.is_(None)) | (_model(tur).totp_son_adim < adim),
            )
            .values(totp_son_adim=adim)
            .execution_options(synchronize_session=False)
        )
        return sonuc.rowcount == 1
    sonuc = await session.execute(
        update(MfaKurtarmaKodu)
        .where(
            MfaKurtarmaKodu.subject_kind == tur,
            MfaKurtarmaKodu.subject_id == row.id,
            MfaKurtarmaKodu.code_hash == secretbox.kurtarma_hash(_kurtarma_normalize(temiz)),
            MfaKurtarmaKodu.used_at.is_(None),
        )
        .values(used_at=datetime.now(timezone.utc))
        .execution_options(synchronize_session=False)
    )
    return sonuc.rowcount == 1


async def kapat(session: AsyncSession, tur: str, row: User | Musavir, parola: str, kod: str) -> None:
    _parola_kontrol(row, parola)
    if not row.totp_aktif:
        raise MfaError(409, AKTIF_DEGIL)
    if not await kod_tuket(session, tur, row, kod):
        raise MfaError(400, "Invalid verification code")
    row.totp_aktif = False
    row.totp_secret_enc = None
    row.totp_son_adim = None
    await session.execute(
        delete(MfaKurtarmaKodu).where(
            MfaKurtarmaKodu.subject_kind == tur, MfaKurtarmaKodu.subject_id == row.id
        )
    )
    await session.flush()


def mfa_token_uret(istek: MfaIstek) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": str(istek.sub),
        "tur": istek.tur,
        "ver": istek.ver,
        "type": MFA_TOKEN_TIP,
        "iat": now,
        "exp": now + timedelta(minutes=MFA_TOKEN_DAKIKA),
    }
    if istek.tenant_id is not None:
        payload["tenant_id"] = str(istek.tenant_id)
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def mfa_token_coz(token: str) -> MfaIstek:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        if payload.get("type") != MFA_TOKEN_TIP:
            raise jwt.InvalidTokenError("wrong token type")
        tur = payload["tur"]
        if tur not in (TUR_KULLANICI, TUR_MUSAVIR):
            raise jwt.InvalidTokenError("unknown subject")
        tenant_raw = payload.get("tenant_id")
        return MfaIstek(
            tur=tur,
            sub=uuid.UUID(payload["sub"]),
            ver=int(payload["ver"]),
            tenant_id=uuid.UUID(tenant_raw) if tenant_raw else None,
        )
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        raise MfaError(401, "Invalid MFA token")


async def giris_dogrula(session: AsyncSession, token: str, kod: str) -> tuple[MfaIstek, User | Musavir]:
    istek = mfa_token_coz(token)
    if istek.tur == TUR_KULLANICI and istek.tenant_id is None:
        raise MfaError(401, "Invalid MFA token")
    if istek.tur == TUR_KULLANICI:
        await set_tenant(session, istek.tenant_id)
    try:
        row = await ozne_getir(session, istek.tur, istek.sub, istek.tenant_id)
    except MfaError:
        raise MfaError(401, "Invalid MFA token")
    if istek.ver != row.token_version or not row.totp_aktif:
        raise MfaError(401, "Invalid MFA token")
    if istek.tur == TUR_KULLANICI and not row.is_active:
        raise MfaError(401, "Invalid MFA token")
    if not await kod_tuket(session, istek.tur, row, kod):
        raise MfaError(401, "Invalid verification code")
    await session.flush()
    return istek, row
