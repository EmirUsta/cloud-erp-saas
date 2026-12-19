from __future__ import annotations

import asyncio
import logging
import unicodedata
import uuid
from time import perf_counter

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ratelimit import client_ip
from app.core.totp import DIGITS
from app.modules.denetim import service
from app.modules.denetim.service import KayitGirdisi, MusavirKayitGirdisi

logger = logging.getLogger("app.denetim")

OLAY_ANAHTARI = "denetim.olay"
ISTEK_ANAHTARI = "denetim.istek_id"
BASLANGIC_ANAHTARI = "denetim.baslangic"
ZAMAN_ASIMI_SANIYE = 5.0
USER_AGENT_UZUNLUK = 255
YOL_UZUNLUK = 512
BILINMEYEN_FIRMA_UYARI_ESIGI = 3
BILINMEYEN_FIRMA_IZLEME_BOYUTU = 10_000


def metin_temizle(deger: str, uzunluk: int) -> str:
    temiz = "".join(karakter for karakter in deger if unicodedata.category(karakter) != "Cc")
    return temiz[:uzunluk]


def olay_adi_ayarla(request: Request, olay: str) -> None:
    request.scope[OLAY_ANAHTARI] = olay


def kurtarma_kodu_mu(kod: str) -> bool:
    return not (len(kod) == DIGITS and kod.isascii() and kod.isdigit())


def _istek_id(request: Request) -> uuid.UUID:
    kayitli = request.scope.get(ISTEK_ANAHTARI)
    if isinstance(kayitli, uuid.UUID):
        return kayitli
    try:
        return uuid.UUID(request.headers.get("x-request-id", ""))
    except ValueError:
        return uuid.uuid4()


def _sure_ms(request: Request) -> int:
    baslangic = request.scope.get(BASLANGIC_ANAHTARI)
    if not isinstance(baslangic, float):
        return 0
    return max(int((perf_counter() - baslangic) * 1000), 0)


async def firma_olayi_yaz(
    request: Request,
    tenant_id: uuid.UUID,
    olay: str,
    *,
    kullanici_id: uuid.UUID | None = None,
    musavir_id: uuid.UUID | None = None,
    durum_kodu: int = 200,
) -> None:
    try:
        kimlik_turu = "kullanici" if kullanici_id is not None else "musavir" if musavir_id else "anonim"
        girdi = KayitGirdisi(
            tenant_id=tenant_id,
            kullanici_id=kullanici_id,
            musavir_id=musavir_id,
            kimlik_turu=kimlik_turu,
            olay=olay,
            ip=client_ip(request),
            user_agent=metin_temizle(request.headers.get("user-agent", ""), USER_AGENT_UZUNLUK),
            yontem=request.method,
            yol=metin_temizle(request.url.path, YOL_UZUNLUK),
            durum_kodu=durum_kodu,
            sure_ms=_sure_ms(request),
            istek_id=_istek_id(request),
        )
        await asyncio.wait_for(service.kaydet(girdi), ZAMAN_ASIMI_SANIYE)
    except Exception:
        logger.exception("denetim kaydi yazilamadi: %s %s", olay, request.url.path)


async def musavir_olayi_yaz(
    request: Request,
    musavir_id: uuid.UUID | None,
    olay: str,
    durum_kodu: int = 200,
) -> None:
    if musavir_id is None:
        return
    try:
        girdi = MusavirKayitGirdisi(
            musavir_id=musavir_id,
            olay=olay,
            ip=client_ip(request),
            user_agent=metin_temizle(request.headers.get("user-agent", ""), USER_AGENT_UZUNLUK),
            yontem=request.method,
            yol=metin_temizle(request.url.path, YOL_UZUNLUK),
            durum_kodu=durum_kodu,
            istek_id=_istek_id(request),
        )
        await asyncio.wait_for(service.kaydet_musavir(girdi), ZAMAN_ASIMI_SANIYE)
    except Exception:
        logger.exception("musavir denetim kaydi yazilamadi: %s %s", olay, request.url.path)


async def musavir_id_bul(email: str) -> uuid.UUID | None:
    try:
        return await service.musavir_id_by_email(email)
    except Exception:
        logger.exception("musavir denetim kimligi bulunamadi")
        return None


async def davet_firma_bul(session: AsyncSession, kod_hash: str) -> uuid.UUID | None:
    try:
        return await service.davet_firma_tenant_id(session, kod_hash)
    except Exception:
        logger.exception("musavir davet firmasi bulunamadi")
        return None


async def kullanici_davet_kabul_yaz(
    request: Request, session: AsyncSession, slug: str, email: str
) -> None:
    try:
        tenant_id = await service.tenant_id_by_slug(slug)
        if tenant_id is None:
            return
        kullanici_id = await service.kullanici_id_oturumda(session, tenant_id, email)
    except Exception:
        logger.exception("davet kabul denetim kimligi okunamadi")
        return
    await firma_olayi_yaz(
        request, tenant_id, "kullanici_davet_kabul", kullanici_id=kullanici_id, durum_kodu=201
    )


async def parola_sifirlama_onay_yaz(request: Request, session: AsyncSession) -> None:
    try:
        satir = await service.sifirlama_kullanicisi(session)
    except Exception:
        logger.exception("parola sifirlama denetim kimligi okunamadi")
        return
    if satir is None:
        return
    kullanici_id, tenant_id = satir
    await firma_olayi_yaz(
        request, tenant_id, "parola_sifirlama_onay", kullanici_id=kullanici_id, durum_kodu=204
    )


async def eposta_dogrulama_onay_yaz(request: Request, session: AsyncSession) -> None:
    try:
        satir = await service.sifirlama_kullanicisi(session)
    except Exception:
        logger.exception("e-posta dogrulama denetim kimligi okunamadi")
        return
    if satir is None:
        return
    kullanici_id, tenant_id = satir
    await firma_olayi_yaz(
        request, tenant_id, "eposta_dogrulama_onay", kullanici_id=kullanici_id, durum_kodu=204
    )


async def musavir_baglam_id(session: AsyncSession) -> uuid.UUID | None:
    try:
        return await service.musavir_baglamindan_id(session)
    except Exception:
        logger.exception("musavir baglam kimligi okunamadi")
        return None


def bilinmeyen_firma_denemesi(ip: str, slug: str, sayac: dict[str, int]) -> None:
    adet = sayac.pop(ip, 0) + 1
    sayac[ip] = adet
    while len(sayac) > BILINMEYEN_FIRMA_IZLEME_BOYUTU:
        sayac.pop(next(iter(sayac)))
    if adet >= BILINMEYEN_FIRMA_UYARI_ESIGI:
        logger.warning(
            "ardisik bilinmeyen firma girisi: ip=%s adet=%d slug=%s",
            ip,
            adet,
            metin_temizle(slug, 64),
        )


def bilinen_firma_denemesi(ip: str, sayac: dict[str, int]) -> None:
    sayac.pop(ip, None)
