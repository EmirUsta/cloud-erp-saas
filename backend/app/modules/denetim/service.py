from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_sessionmaker, set_tenant
from app.modules.denetim.models import DenetimKaydi, MusavirDenetimKaydi
from app.modules.denetim.schemas import DenetimFiltre
from app.modules.identity import baglam
from app.modules.identity.models import Tenant, User
from app.modules.musavir.models import MusavirFirma

TR_SAATI = ZoneInfo("Europe/Istanbul")
XLSX_LIMIT = 10_000
SAYFA_BOYUTU_VARSAYILAN = 50
SAYFA_BOYUTU_MAX = 200


@dataclass(frozen=True)
class KayitGirdisi:
    tenant_id: uuid.UUID
    kimlik_turu: str
    olay: str
    ip: str
    user_agent: str
    yontem: str
    yol: str
    durum_kodu: int
    sure_ms: int
    istek_id: uuid.UUID
    kullanici_id: uuid.UUID | None = None
    musavir_id: uuid.UUID | None = None


async def kaydet(girdi: KayitGirdisi) -> None:
    async with get_sessionmaker()() as session:
        async with session.begin():
            await set_tenant(session, girdi.tenant_id)
            session.add(
                DenetimKaydi(
                    tenant_id=girdi.tenant_id,
                    kullanici_id=girdi.kullanici_id,
                    musavir_id=girdi.musavir_id,
                    kimlik_turu=girdi.kimlik_turu,
                    olay=girdi.olay,
                    ip=girdi.ip[:45],
                    user_agent=girdi.user_agent[:255],
                    yontem=girdi.yontem[:8],
                    yol=girdi.yol[:512],
                    durum_kodu=girdi.durum_kodu,
                    sure_ms=max(girdi.sure_ms, 0),
                    istek_id=girdi.istek_id,
                )
            )


async def tenant_id_by_slug(slug: str) -> uuid.UUID | None:
    async with get_sessionmaker()() as session:
        return await session.scalar(select(Tenant.id).where(Tenant.slug == slug))


def _filtreli_sorgu(tenant_id: uuid.UUID, filtre: DenetimFiltre):  # type: ignore[no-untyped-def]
    sorgu = select(DenetimKaydi).where(DenetimKaydi.tenant_id == tenant_id)
    if filtre.baslangic is not None:
        sorgu = sorgu.where(DenetimKaydi.zaman >= _gun_baslangici(filtre.baslangic))
    if filtre.bitis is not None:
        sorgu = sorgu.where(DenetimKaydi.zaman < _gun_baslangici(filtre.bitis + timedelta(days=1)))
    if filtre.kullanici_id is not None:
        sorgu = sorgu.where(
            or_(
                DenetimKaydi.kullanici_id == filtre.kullanici_id,
                DenetimKaydi.musavir_id == filtre.kullanici_id,
            )
        )
    if filtre.yol:
        sorgu = sorgu.where(DenetimKaydi.yol.startswith(filtre.yol, autoescape=True))
    if filtre.olay:
        sorgu = sorgu.where(DenetimKaydi.olay == filtre.olay)
    if filtre.yalnizca_hatalar:
        sorgu = sorgu.where(DenetimKaydi.durum_kodu >= 400)
    return sorgu


def _gun_baslangici(gun: date) -> datetime:
    return datetime.combine(gun, time.min, tzinfo=TR_SAATI)


async def listele(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    filtre: DenetimFiltre,
    sayfa: int,
    boyut: int,
) -> tuple[list[DenetimKaydi], int]:
    sorgu = _filtreli_sorgu(tenant_id, filtre)
    toplam = await session.scalar(select(func.count()).select_from(sorgu.subquery())) or 0
    satirlar = await session.scalars(
        sorgu.order_by(DenetimKaydi.zaman.desc(), DenetimKaydi.id.desc())
        .offset((sayfa - 1) * boyut)
        .limit(boyut)
    )
    return list(satirlar), int(toplam)


async def disa_aktar_satirlari(
    session: AsyncSession, tenant_id: uuid.UUID, filtre: DenetimFiltre
) -> list[list[object]]:
    sorgu = _filtreli_sorgu(tenant_id, filtre).order_by(
        DenetimKaydi.zaman.desc(), DenetimKaydi.id.desc()
    ).limit(XLSX_LIMIT)
    satirlar = await session.scalars(sorgu)
    return [
        [
            k.zaman.astimezone(TR_SAATI).strftime("%d.%m.%Y %H:%M:%S"),
            str(k.kullanici_id or ""),
            str(k.musavir_id or ""),
            k.kimlik_turu,
            k.olay,
            k.ip,
            k.yontem,
            k.yol,
            k.durum_kodu,
            k.sure_ms,
            k.user_agent,
            str(k.istek_id),
        ]
        for k in satirlar
    ]


@dataclass(frozen=True)
class MusavirKayitGirdisi:
    musavir_id: uuid.UUID
    olay: str
    ip: str
    user_agent: str
    yontem: str
    yol: str
    durum_kodu: int
    istek_id: uuid.UUID


async def kaydet_musavir(girdi: MusavirKayitGirdisi) -> None:
    async with get_sessionmaker()() as session:
        async with session.begin():
            await baglam.musavir_baglami(session, girdi.musavir_id)
            session.add(
                MusavirDenetimKaydi(
                    musavir_id=girdi.musavir_id,
                    olay=girdi.olay,
                    ip=girdi.ip[:45],
                    user_agent=girdi.user_agent[:255],
                    yontem=girdi.yontem[:8],
                    yol=girdi.yol[:512],
                    durum_kodu=girdi.durum_kodu,
                    istek_id=girdi.istek_id,
                )
            )


async def musavir_listele(
    session: AsyncSession, musavir_id: uuid.UUID, sayfa: int, boyut: int
) -> tuple[list[MusavirDenetimKaydi], int]:
    await baglam.musavir_baglami(session, musavir_id)
    sorgu = select(MusavirDenetimKaydi).where(MusavirDenetimKaydi.musavir_id == musavir_id)
    toplam = await session.scalar(select(func.count()).select_from(sorgu.subquery())) or 0
    satirlar = await session.scalars(
        sorgu.order_by(MusavirDenetimKaydi.zaman.desc(), MusavirDenetimKaydi.id.desc())
        .offset((sayfa - 1) * boyut)
        .limit(boyut)
    )
    return list(satirlar), int(toplam)


async def musavir_id_by_email(email: str) -> uuid.UUID | None:
    async with get_sessionmaker()() as session:
        return await session.scalar(text("SELECT musavir_giris_ara(:e)"), {"e": email.lower()})


async def kullanici_id_oturumda(session: AsyncSession, tenant_id: uuid.UUID, email: str) -> uuid.UUID | None:
    return await session.scalar(
        select(User.id).where(User.tenant_id == tenant_id, User.email == email.lower())
    )


async def davet_firma_tenant_id(session: AsyncSession, kod_hash: str) -> uuid.UUID | None:
    await baglam.musavir_davet_baglami(session, kod_hash)
    return await session.scalar(
        select(MusavirFirma.tenant_id).where(
            MusavirFirma.kod_hash == kod_hash, MusavirFirma.durum == "davet"
        )
    )


async def sifirlama_kullanicisi(session: AsyncSession) -> tuple[uuid.UUID, uuid.UUID] | None:
    satir = (
        await session.execute(
            text(
                "SELECT u.id, u.tenant_id FROM users u "
                "WHERE u.id = NULLIF(current_setting('app.email_subject_user_id', true), '')::uuid"
            )
        )
    ).first()
    return None if satir is None else (satir[0], satir[1])


async def musavir_baglamindan_id(session: AsyncSession) -> uuid.UUID | None:
    return await session.scalar(
        text("SELECT NULLIF(current_setting('app.musavir_id', true), '')::uuid")
    )
