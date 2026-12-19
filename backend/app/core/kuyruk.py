from __future__ import annotations

import base64
import json
import logging
import uuid
from collections.abc import Awaitable, Callable, Mapping
from datetime import timedelta
from typing import Any

from sqlalchemy import Column, DateTime, Integer, MetaData, Table, Text, func, insert, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.db import set_tenant
from app.core.email import DisabledEmailSender, EkDosya, SmtpEmailSender, get_email_sender, tekil_alici

logger = logging.getLogger("app.kuyruk")

STALE_HATA = "işçi yanıt vermedi"
ISLEYICI_HATA_MAKS = 2000


class KaliciIsHatasi(ValueError):
    pass

Oturum = async_sessionmaker[AsyncSession]
_isci_engine: AsyncEngine | None = None
_isci_sessionmaker: Oturum | None = None

Isleyici = Callable[[dict[str, Any], AsyncSession | None], Awaitable[None]]
SonHataIsleyicisi = Callable[[dict[str, Any], AsyncSession | None, str], Awaitable[None]]

ISLEYICILER: dict[str, Isleyici] = {}
SON_HATA_ISLEYICILERI: dict[str, SonHataIsleyicisi] = {}

isler_metadata = MetaData()

ISLER = Table(
    "isler",
    isler_metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("tenant_id", UUID(as_uuid=True), nullable=True),
    Column("tip", Text, nullable=False),
    Column("veri", JSONB, nullable=False),
    Column("durum", Text, nullable=False),
    Column("deneme", Integer, nullable=False),
    Column("en_cok_deneme", Integer, nullable=False),
    Column("calisma_zamani", DateTime(timezone=True), nullable=False),
    Column("son_hata", Text, nullable=True),
    Column("olusturma", DateTime(timezone=True), nullable=False),
    Column("guncelleme", DateTime(timezone=True), nullable=False),
)


def get_isci_sessionmaker() -> Oturum:
    global _isci_engine, _isci_sessionmaker
    if _isci_sessionmaker is None:
        settings = get_settings()
        kwargs: dict = {"pool_pre_ping": True}
        if settings.db_null_pool:
            kwargs = {"poolclass": NullPool}
        _isci_engine = create_async_engine(settings.database_url_worker, **kwargs)
        _isci_sessionmaker = async_sessionmaker(_isci_engine, expire_on_commit=False)
    return _isci_sessionmaker


async def dispose_isci_engine() -> None:
    global _isci_engine, _isci_sessionmaker
    if _isci_engine is not None:
        await _isci_engine.dispose()
    _isci_engine = None
    _isci_sessionmaker = None


def isleyici(tip: str) -> Callable[[Isleyici], Isleyici]:
    def kaydet(fn: Isleyici) -> Isleyici:
        ISLEYICILER[tip] = fn
        return fn

    return kaydet


def son_hata_isleyicisi(tip: str) -> Callable[[SonHataIsleyicisi], SonHataIsleyicisi]:
    def kaydet(fn: SonHataIsleyicisi) -> SonHataIsleyicisi:
        SON_HATA_ISLEYICILERI[tip] = fn
        return fn

    return kaydet


async def is_ekle(
    session: AsyncSession,
    tip: str,
    veri: Mapping[str, Any],
    *,
    tenant_id: uuid.UUID,
    gecikme_sn: int = 0,
) -> uuid.UUID:
    if gecikme_sn < 0:
        raise ValueError("gecikme_sn negatif olamaz")
    is_id = uuid.uuid4()
    await session.execute(
        insert(ISLER).values(
            id=is_id,
            tenant_id=tenant_id,
            tip=tip,
            veri=dict(veri),
            durum="bekliyor",
            deneme=0,
            en_cok_deneme=5,
            calisma_zamani=func.now() + timedelta(seconds=gecikme_sn),
            son_hata=None,
            olusturma=func.now(),
            guncelleme=func.now(),
        )
    )
    return is_id


async def _calistir_isleyici(satir: Mapping[str, Any], sessionmaker: Oturum) -> tuple[str, bool] | None:
    fn = ISLEYICILER.get(satir["tip"])
    veri = satir["veri"] if isinstance(satir["veri"], dict) else json.loads(satir["veri"])
    veri = {**veri, "_is_id": str(satir["id"])}
    try:
        if fn is None:
            raise LookupError(f"bilinmeyen iş tipi: {satir['tip']}")
        if satir["tenant_id"] is None:
            await fn(veri, None)
        else:
            async with sessionmaker() as session:
                async with session.begin():
                    await set_tenant(session, satir["tenant_id"])
                    await fn(veri, session)
    except Exception as exc:
        logger.exception("iş başarısız (id=%s tip=%s)", satir["id"], satir["tip"])
        return (str(exc) or type(exc).__name__)[:ISLEYICI_HATA_MAKS], isinstance(exc, KaliciIsHatasi)
    return None


async def _bitir(is_id: uuid.UUID, sonuc: str, hata: str | None, sessionmaker: Oturum) -> str | None:
    async with sessionmaker() as session:
        async with session.begin():
            return (
                await session.execute(
                    text("SELECT is_bitir(:id, :sonuc, :hata)"), {"id": is_id, "sonuc": sonuc, "hata": hata}
                )
            ).scalar_one()


async def _son_hata_bildir(satir: Mapping[str, Any], hata: str, sessionmaker: Oturum) -> None:
    fn = SON_HATA_ISLEYICILERI.get(satir["tip"])
    if fn is None:
        return
    veri = satir["veri"] if isinstance(satir["veri"], dict) else json.loads(satir["veri"])
    try:
        if satir["tenant_id"] is None:
            await fn(veri, None, hata)
        else:
            async with sessionmaker() as session:
                async with session.begin():
                    await set_tenant(session, satir["tenant_id"])
                    await fn(veri, session, hata)
    except Exception:
        logger.exception("son hata işleyicisi başarısız (id=%s tip=%s)", satir["id"], satir["tip"])


async def bir_tur_calistir(limit: int = 10, sessionmaker: Oturum | None = None) -> int:
    sm = sessionmaker or get_isci_sessionmaker()
    async with sm() as session:
        async with session.begin():
            satirlar = (
                await session.execute(
                    text("SELECT id, tenant_id, tip, veri, durum FROM is_al(:limit)"), {"limit": limit}
                )
            ).mappings().all()

    for satir in satirlar:
        if satir["durum"] == "hata":
            await _son_hata_bildir(satir, STALE_HATA, sm)
            continue
        sonuc = await _calistir_isleyici(satir, sm)
        if sonuc is None:
            await _bitir(satir["id"], "tamam", None, sm)
            continue
        hata, kalici = sonuc
        yeni = await _bitir(satir["id"], "kalici_hata" if kalici else "basarisiz", hata, sm)
        if yeni == "hata":
            await _son_hata_bildir(satir, hata, sm)
    return len(satirlar)


async def _is_isaretle(is_id: str) -> bool:
    async with get_isci_sessionmaker()() as oturum:
        async with oturum.begin():
            return bool(
                (await oturum.execute(text("SELECT is_isaretle(:id)"), {"id": uuid.UUID(is_id)})).scalar_one()
            )


@isleyici("eposta_gonder")
async def _eposta_gonder(veri: dict[str, Any], session: AsyncSession | None) -> None:
    alici = tekil_alici(veri.get("alici"))
    if alici is None:
        raise KaliciIsHatasi("Geçersiz alıcı adresi")
    sender = get_email_sender()
    if isinstance(sender, DisabledEmailSender):
        raise RuntimeError("E-posta servisi yapılandırılmamış")
    if veri.get("html"):
        raise RuntimeError("html gövde desteklenmiyor")
    ekler = [
        EkDosya(ad=ek["ad"], icerik=base64.b64decode(ek["icerik_b64"]), mime=ek["mime"])
        for ek in veri.get("ekler") or []
    ]
    is_id = veri.get("_is_id")
    mesaj_kimligi: str | None = None
    if is_id is not None:
        if not await _is_isaretle(is_id):
            logger.warning("e-posta önceki denemede gönderime başlamış, yeniden gönderilmedi (is=%s)", is_id)
            return
        mesaj_kimligi = f"<{is_id}@{get_settings().alan_adi}>"
    if isinstance(sender, SmtpEmailSender):
        await sender.send(alici, veri["konu"], veri["metin"], ekler=ekler, message_id=mesaj_kimligi)
    else:
        await sender.send(alici, veri["konu"], veri["metin"], ekler=ekler)
