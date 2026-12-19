from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import set_tenant
from app.modules.identity import baglam
from app.modules.identity.models import Oturum

KULLANICI = "kullanici"
MUSAVIR = "musavir"
CEREZ_AD = "erp_refresh"
CEREZ_YOL = "/api/auth"
CSRF_AD = "erp_csrf"
CSRF_YOL = "/"
CSRF_BASLIK = "X-CSRF-Token"
OTURUM_GUC = "app.oturum_token_hash"
CSRF_HATA_MESAJI = "Güvenlik doğrulaması başarısız"
ROTASYON = "rotasyon"
YARIS_PENCERESI = timedelta(seconds=20)
YENILEME_YARISI_MESAJI = "Oturum yenileniyor, tekrar deneyin"
YENILEME_YARISI_KOD = "yenileme_yarisi"
OTURUM_MUTLAK_GUN = 30


class OturumHatasi(Exception):
    pass


class OturumYarisi(Exception):
    pass


def yenileme_yarisi_yaniti() -> JSONResponse:
    return JSONResponse(
        status_code=409,
        content={"detail": YENILEME_YARISI_MESAJI, "kod": YENILEME_YARISI_KOD},
    )


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _simdi() -> datetime:
    return datetime.now(timezone.utc)


def _bitis() -> datetime:
    return _simdi() + timedelta(days=get_settings().refresh_gun)


async def _guc(session: AsyncSession, ad: str, deger: str) -> None:
    await session.execute(text("SELECT set_config(:ad, :d, true)"), {"ad": ad, "d": deger})


async def _satir_bul(session: AsyncSession, raw: str) -> Oturum | None:
    await _guc(session, OTURUM_GUC, _hash(raw))
    return await session.scalar(
        select(Oturum).where(Oturum.token_hash == _hash(raw)).with_for_update()
    )


async def _baglam(session: AsyncSession, satir: Oturum) -> None:
    if satir.tenant_id is not None:
        await set_tenant(session, satir.tenant_id)
    if satir.sahip_tur == MUSAVIR:
        await baglam.musavir_baglami(session, satir.sahip_id)


async def oturum_ac(
    session: AsyncSession,
    *,
    sahip_tur: str,
    sahip_id: uuid.UUID,
    tenant_id: uuid.UUID | None,
    ip: str | None,
    user_agent: str | None,
) -> str:
    if tenant_id is not None:
        await set_tenant(session, tenant_id)
    raw = secrets.token_urlsafe(48)
    simdi = _simdi()
    session.add(
        Oturum(
            id=uuid.uuid4(),
            sahip_tur=sahip_tur,
            sahip_id=sahip_id,
            tenant_id=tenant_id,
            aile_id=uuid.uuid4(),
            token_hash=_hash(raw),
            olusturma=simdi,
            son_kullanim=simdi,
            bitis=simdi + timedelta(days=get_settings().refresh_gun),
            ip=ip,
            user_agent=(user_agent or "")[:512] or None,
        )
    )
    await session.flush()
    return raw


async def _yaris_penceresinde(session: AsyncSession, eski: Oturum, simdi: datetime) -> bool:
    if eski.iptal_nedeni != ROTASYON or eski.halef_id is None:
        return False
    halef = await session.scalar(select(Oturum).where(Oturum.id == eski.halef_id))
    return (
        halef is not None
        and halef.iptal_zamani is None
        and halef.bitis > simdi
        and simdi - halef.olusturma <= YARIS_PENCERESI
    )


async def oturum_yenile(session: AsyncSession, refresh: str) -> tuple[str, Oturum]:
    satir = await _satir_bul(session, refresh)
    if satir is None:
        raise OturumHatasi("Oturum bulunamadı")
    await _baglam(session, satir)
    simdi = _simdi()
    if satir.iptal_zamani is not None:
        if await _yaris_penceresinde(session, satir, simdi):
            raise OturumYarisi()
        await aile_kapat(session, satir.aile_id)
        raise OturumHatasi("Yeniden kullanılmış token; oturum ailesi iptal edildi")
    if satir.bitis <= simdi:
        raise OturumHatasi("Oturum süresi doldu")
    ilk = await session.scalar(select(func.min(Oturum.olusturma)).where(Oturum.aile_id == satir.aile_id))
    if ilk is None or simdi - ilk >= timedelta(days=OTURUM_MUTLAK_GUN):
        await aile_kapat(session, satir.aile_id)
        raise OturumHatasi("Oturum ailesinin mutlak ömrü doldu")
    satir.iptal_zamani = simdi
    satir.iptal_nedeni = ROTASYON
    satir.son_kullanim = simdi
    yeni_raw = secrets.token_urlsafe(48)
    yeni = Oturum(
        id=uuid.uuid4(),
        sahip_tur=satir.sahip_tur,
        sahip_id=satir.sahip_id,
        tenant_id=satir.tenant_id,
        aile_id=satir.aile_id,
        token_hash=_hash(yeni_raw),
        olusturma=simdi,
        son_kullanim=simdi,
        bitis=_bitis(),
        ip=satir.ip,
        user_agent=satir.user_agent,
    )
    session.add(yeni)
    await session.flush()
    satir.halef_id = yeni.id
    return yeni_raw, yeni


async def oturum_kapat(session: AsyncSession, refresh: str) -> None:
    satir = await _satir_bul(session, refresh)
    if satir is None:
        return
    await _baglam(session, satir)
    await aile_kapat(session, satir.aile_id)


async def aile_kapat(session: AsyncSession, aile_id: uuid.UUID) -> None:
    await session.execute(
        update(Oturum)
        .where(Oturum.aile_id == aile_id, Oturum.iptal_zamani.is_(None))
        .values(iptal_zamani=_simdi())
    )


async def tumunu_kapat(session: AsyncSession, sahip_tur: str, sahip_id: uuid.UUID) -> None:
    await session.execute(
        update(Oturum)
        .where(
            Oturum.sahip_tur == sahip_tur,
            Oturum.sahip_id == sahip_id,
            Oturum.iptal_zamani.is_(None),
        )
        .values(iptal_zamani=_simdi())
    )


def cerez_yaz(response: Response, refresh: str, *, ad: str, yol: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=ad,
        value=refresh,
        max_age=settings.refresh_gun * 86400,
        path=yol,
        httponly=True,
        samesite="strict",
        secure=settings.cerez_secure,
    )


def cerez_sil(response: Response, *, ad: str, yol: str) -> None:
    response.delete_cookie(
        key=ad,
        path=yol,
        httponly=True,
        samesite="strict",
        secure=get_settings().cerez_secure,
    )


def csrf_cerezi_yaz(response: Response, *, ad: str = CSRF_AD) -> None:
    settings = get_settings()
    response.set_cookie(
        key=ad,
        value=secrets.token_urlsafe(32),
        max_age=settings.refresh_gun * 86400,
        path=CSRF_YOL,
        httponly=False,
        samesite="strict",
        secure=settings.cerez_secure,
    )


def csrf_dogrula(request: Request, *, ad: str = CSRF_AD) -> None:
    baslik = request.headers.get(CSRF_BASLIK)
    cerez = request.cookies.get(ad)
    if not baslik or not cerez or not secrets.compare_digest(baslik.encode(), cerez.encode()):
        raise HTTPException(403, CSRF_HATA_MESAJI)
