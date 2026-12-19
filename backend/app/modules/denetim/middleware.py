from __future__ import annotations

import asyncio
import json
import logging
import uuid
from collections import OrderedDict
from dataclasses import dataclass
from time import perf_counter
from typing import Any

import jwt
from starlette.datastructures import Headers
from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.ratelimit import client_ip
from app.core.security import decode_token
from app.modules.denetim import service
from app.modules.denetim.kimlik import (
    BASLANGIC_ANAHTARI,
    ISTEK_ANAHTARI,
    OLAY_ANAHTARI,
    USER_AGENT_UZUNLUK,
    YOL_UZUNLUK,
    ZAMAN_ASIMI_SANIYE,
    bilinen_firma_denemesi,
    bilinmeyen_firma_denemesi,
    metin_temizle as _metin_temizle,
)
from app.modules.denetim.service import KayitGirdisi
from app.modules.musavir.service import MUSAVIR_ACCESS, decode_musavir_token

logger = logging.getLogger("app.denetim")

GOVDE_AYRISTIRMA_LIMITI = 16 * 1024
YAZMA_YONTEMLERI = frozenset({"POST", "PUT", "PATCH", "DELETE"})

LOGIN = "/api/auth/login"
LOGIN_2FA = "/api/auth/login/2fa"
PAROLA_SIFIRLAMA_TALEP = "/api/auth/password-reset/request"
EXPORT_TAM = "/api/disa-aktar/tam"
GOVDESINDEN_TENANT_OLAN_YOLLAR = frozenset({LOGIN, PAROLA_SIFIRLAMA_TALEP})
YANIT_TOKEN_OLAN_YOLLAR = frozenset({LOGIN, LOGIN_2FA})
BILINMEYEN_FIRMA_SAYACI: OrderedDict[str, int] = OrderedDict()
TWOFA_OLAYLARI = {
    "/api/auth/2fa/kurulum": "2fa_kurulum",
    "/api/auth/2fa/etkinlestir": "2fa_etkinlestir",
    "/api/auth/2fa/kapat": "2fa_kapat",
}


@dataclass(frozen=True)
class Kimlik:
    tenant_id: uuid.UUID | None
    kullanici_id: uuid.UUID | None = None
    musavir_id: uuid.UUID | None = None

    @property
    def kimlik_turu(self) -> str:
        if self.kullanici_id is not None:
            return "kullanici"
        if self.musavir_id is not None:
            return "musavir"
        return "anonim"


def _firma_token_tenant(path: str) -> uuid.UUID | None:
    parcalar = path.split("/")
    if len(parcalar) != 6 or parcalar[1:4] != ["api", "musavir", "firmalar"] or parcalar[5] != "token":
        return None
    try:
        return uuid.UUID(parcalar[4])
    except ValueError:
        return None


def olay_belirle(yontem: str, yol: str) -> str | None:
    if yontem == "GET":
        return "veri_disa_aktar" if yol == EXPORT_TAM else None
    if yol == LOGIN:
        return "giris"
    if yol == LOGIN_2FA:
        return "giris_2fa"
    if yol == PAROLA_SIFIRLAMA_TALEP:
        return "parola_sifirlama"
    if yol.startswith("/api/auth/2fa/"):
        return TWOFA_OLAYLARI.get(yol, "2fa")
    if yontem == "POST" and yol == "/api/auth/change-password":
        return "parola_degisimi"
    if yontem == "POST" and yol == "/api/auth/logout-all":
        return "oturum_kapatma"
    if yontem == "POST" and yol == "/api/kullanicilar/davet":
        return "kullanici_davet"
    if yontem == "PATCH" and yol.startswith("/api/kullanicilar/"):
        return "kullanici_guncelle"
    if yontem == "POST" and yol == "/api/musavir-davet":
        return "musavir_davet"
    if yontem == "DELETE" and yol.startswith("/api/musavir-davet/"):
        return "musavir_erisim_iptal"
    if yontem == "POST" and _firma_token_tenant(yol) is not None:
        return "firma_token"
    if yontem in YAZMA_YONTEMLERI:
        return "yazma"
    return None


def _bearer(headers: Headers) -> str | None:
    deger = headers.get("authorization", "")
    if not deger.startswith("Bearer "):
        return None
    return deger[len("Bearer ") :].strip() or None


def _uuid_veya_none(deger: Any) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(deger))
    except (TypeError, ValueError):
        return None


def _tenant_kimlik(token: str | None) -> Kimlik | None:
    if token is None:
        return None
    try:
        payload = decode_token(token, "access")
    except jwt.PyJWTError:
        return None
    tenant_id = _uuid_veya_none(payload.get("tenant_id"))
    if tenant_id is None:
        return None
    if payload.get("kind", "user") == "musavir_tenant":
        return Kimlik(tenant_id, musavir_id=_uuid_veya_none(payload.get("musavir_id")))
    if payload.get("kind", "user") == "user":
        return Kimlik(tenant_id, kullanici_id=_uuid_veya_none(payload.get("sub")))
    return None


def _musavir_id(token: str | None) -> uuid.UUID | None:
    if token is None:
        return None
    try:
        return decode_musavir_token(token, MUSAVIR_ACCESS)
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


def _yanit_token(govde: bytes) -> str | None:
    try:
        veri = json.loads(govde)
    except ValueError:
        return None
    token = veri.get("access_token") if isinstance(veri, dict) else None
    return token if isinstance(token, str) else None


def _govde_slug(govde: bytes) -> str | None:
    if len(govde) > GOVDE_AYRISTIRMA_LIMITI:
        return None
    try:
        veri = json.loads(govde)
    except ValueError:
        return None
    slug = veri.get("tenant_slug") if isinstance(veri, dict) else None
    return slug if isinstance(slug, str) and slug else None


async def _kimlik_coz(
    yol: str,
    olay: str,
    headers: Headers,
    durum: int,
    yanit: bytes,
    govde: bytes,
    ip: str,
) -> Kimlik | None:
    if yol in GOVDESINDEN_TENANT_OLAN_YOLLAR:
        slug = _govde_slug(govde)
        if slug is None:
            return None
        tenant_id = await service.tenant_id_by_slug(slug)
        if tenant_id is None:
            bilinmeyen_firma_denemesi(ip, slug, BILINMEYEN_FIRMA_SAYACI)
            return None
        bilinen_firma_denemesi(ip, BILINMEYEN_FIRMA_SAYACI)
        token = _yanit_token(yanit) if yol == LOGIN and durum == 200 else None
        kimlik = _tenant_kimlik(token)
        kullanici_id = kimlik.kullanici_id if kimlik and kimlik.tenant_id == tenant_id else None
        return Kimlik(tenant_id, kullanici_id=kullanici_id)
    if yol == LOGIN_2FA:
        if durum != 200:
            return None
        return _tenant_kimlik(_yanit_token(yanit))
    token = _bearer(headers)
    if olay == "firma_token":
        return Kimlik(_firma_token_tenant(yol), musavir_id=_musavir_id(token))
    return _tenant_kimlik(token)


def _istek_id(headers: Headers) -> uuid.UUID:
    try:
        return uuid.UUID(headers.get("x-request-id", ""))
    except ValueError:
        return uuid.uuid4()


async def _govdeyi_tamponla(receive: Receive) -> tuple[bytes, Receive]:
    parcalar: list[bytes] = []
    while True:
        mesaj = await receive()
        if mesaj["type"] != "http.request":
            break
        parcalar.append(mesaj.get("body", b""))
        if not mesaj.get("more_body", False):
            break
    govde = b"".join(parcalar)
    gonderildi = False

    async def yeniden_receive() -> Message:
        nonlocal gonderildi
        if not gonderildi:
            gonderildi = True
            return {"type": "http.request", "body": govde, "more_body": False}
        return {"type": "http.disconnect"}

    return govde, yeniden_receive


class DenetimMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        baslangic = perf_counter()
        yontem: str = scope["method"]
        yol: str = scope["path"]
        headers = Headers(scope=scope)
        istek_id = _istek_id(headers)
        scope[ISTEK_ANAHTARI] = istek_id
        scope[BASLANGIC_ANAHTARI] = baslangic
        olay = olay_belirle(yontem, yol)
        durum = 500
        yanit = bytearray()
        govde = b""
        if olay is not None and yol in GOVDESINDEN_TENANT_OLAN_YOLLAR and yontem == "POST":
            govde, receive = await _govdeyi_tamponla(receive)
        yanit_yakala = olay is not None and yol in YANIT_TOKEN_OLAN_YOLLAR

        async def gonder(mesaj: Message) -> None:
            nonlocal durum
            if mesaj["type"] == "http.response.start":
                durum = int(mesaj["status"])
                mesaj = {
                    **mesaj,
                    "headers": [*mesaj.get("headers", []), (b"x-request-id", str(istek_id).encode())],
                }
            elif yanit_yakala and mesaj["type"] == "http.response.body":
                yanit.extend(mesaj.get("body", b""))
            await send(mesaj)

        try:
            await self.app(scope, receive, gonder)
        except BaseException:
            durum = 500
            raise
        finally:
            if olay is not None:
                await self._kaydet(
                    Request(scope),
                    olay=scope.get(OLAY_ANAHTARI, olay),
                    yontem=yontem,
                    yol=yol,
                    headers=headers,
                    durum=durum,
                    yanit=bytes(yanit),
                    govde=govde,
                    istek_id=istek_id,
                    sure_ms=int((perf_counter() - baslangic) * 1000),
                )

    async def _kaydet(
        self,
        request: Request,
        *,
        olay: str,
        yontem: str,
        yol: str,
        headers: Headers,
        durum: int,
        yanit: bytes,
        govde: bytes,
        istek_id: uuid.UUID,
        sure_ms: int,
    ) -> None:
        try:
            kimlik = await _kimlik_coz(yol, olay, headers, durum, yanit, govde, client_ip(request))
            if kimlik is None or kimlik.tenant_id is None:
                return
            girdi = KayitGirdisi(
                tenant_id=kimlik.tenant_id,
                kullanici_id=kimlik.kullanici_id,
                musavir_id=kimlik.musavir_id,
                kimlik_turu=kimlik.kimlik_turu,
                olay=olay,
                ip=client_ip(request),
                user_agent=_metin_temizle(headers.get("user-agent", ""), USER_AGENT_UZUNLUK),
                yontem=yontem,
                yol=_metin_temizle(yol, YOL_UZUNLUK),
                durum_kodu=durum,
                sure_ms=sure_ms,
                istek_id=istek_id,
            )
            await asyncio.wait_for(service.kaydet(girdi), ZAMAN_ASIMI_SANIYE)
        except Exception:
            logger.exception("denetim kaydi yazilamadi: %s %s", yontem, yol)
