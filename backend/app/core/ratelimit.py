from __future__ import annotations

import hashlib
import ipaddress
import math
import time
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import HTTPException, Request, Response, status
from fastapi.routing import APIRoute

from app.core.config import get_settings

WINDOW_SECONDS = 60
VARSAYILAN_GUVENILIR_AGLAR = (
    "127.0.0.0/8",
    "::1/128",
    "10.0.0.0/8",
    "172.16.0.0/12",
    "192.168.0.0/16",
)
GOVDE_SINIRI_BAYT = 64 * 1024
HEDEF_ADRES_LIMITI = 3
HEDEF_ADRES_PENCERE_SANIYE = 3600
HEDEF_ADRES_BUCKET = "eposta_hedef"
HESAP_BASARISIZ_MUSAMAHA = 5
HESAP_BASARISIZ_MAKS_BEKLEME = 60
HESAP_BASARISIZ_HAFIZA_SANIYE = 3600
RATE_LIMIT_MESAJI = "Çok fazla istek, lütfen kısa bir süre sonra tekrar deneyin"

_memory: dict[str, tuple[float, int]] = {}
_basarisiz_memory: dict[str, tuple[int, float]] = {}
_redis_client: Any = None
_redis_url: str | None = None


def reset_memory() -> None:
    _memory.clear()
    _basarisiz_memory.clear()


def _guvenilir_proxy_mi(host: str, settings: Any) -> bool:
    try:
        adres = ipaddress.ip_address(host)
    except ValueError:
        return False
    aglar = settings.trusted_proxies or VARSAYILAN_GUVENILIR_AGLAR
    return any(adres in ipaddress.ip_network(ag, strict=False) for ag in aglar)


def client_ip(request: Request) -> str:
    settings = get_settings()
    host = request.client.host if request.client else "unknown"
    proxies = settings.trusted_proxy_count
    if proxies <= 0 or not _guvenilir_proxy_mi(host, settings):
        return host
    forwarded = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
    if len(forwarded) < proxies:
        return host
    return forwarded[-proxies]


def _get_redis() -> Any | None:
    global _redis_client, _redis_url
    url = get_settings().redis_url
    if not url:
        return None
    if _redis_client is None or _redis_url != url:
        import redis.asyncio as aioredis

        _redis_client = aioredis.from_url(url, socket_connect_timeout=0.5, socket_timeout=0.5)
        _redis_url = url
    return _redis_client


async def _hit_redis(key: str, window: int, window_seconds: int) -> int | None:
    client = _get_redis()
    if client is None:
        return None
    try:
        redis_key = f"rl:{key}:{window}"
        count = await client.incr(redis_key)
        if count == 1:
            await client.expire(redis_key, window_seconds * 2)
        return int(count)
    except Exception:
        return None


def _hit_memory(key: str, now: float, window_seconds: int) -> int:
    if len(_memory) > 10000:
        for stale in [k for k, (bitis, _) in _memory.items() if bitis <= now]:
            _memory.pop(stale, None)
    bitis = (int(now // window_seconds) + 1) * window_seconds
    stored = _memory.get(key)
    count = stored[1] + 1 if stored and stored[0] == bitis else 1
    _memory[key] = (bitis, count)
    return count


HESAP_LOGIN_PER_MIN = 20
MFA_BASARISIZ_LIMITI = 5
MFA_BASARISIZ_PENCERE_SANIYE = 300


def _anahtar(bucket: str, kimlik: str, window_seconds: int) -> str:
    digest = hashlib.sha256(kimlik.encode()).hexdigest()
    pencere_adi = bucket if window_seconds == WINDOW_SECONDS else f"{bucket}@{window_seconds}s"
    return f"{pencere_adi}:{digest}"


def _hesap_kimligi(subject: str) -> str:
    if not subject:
        raise ValueError("ip_bagimsiz kullanılırken subject zorunlu")
    return f"*|{subject.lower()}"


def _retry_saniye(window: int, window_seconds: int, now: float) -> int:
    return max(1, int((window + 1) * window_seconds - now))


def _rate_limit_hatasi(retry_after: int) -> HTTPException:
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        RATE_LIMIT_MESAJI,
        headers={"Retry-After": str(retry_after)},
    )


async def enforce(
    request: Request,
    bucket: str,
    limit: int,
    subject: str = "",
    *,
    ip_bagimsiz: bool = False,
    window_seconds: int = WINDOW_SECONDS,
) -> None:
    if not get_settings().rate_limit_enabled:
        return
    if window_seconds <= 0:
        raise ValueError("window_seconds pozitif olmalı")
    if ip_bagimsiz:
        kimlik = _hesap_kimligi(subject)
    else:
        kimlik = f"{client_ip(request)}|{subject.lower()}"
    key = _anahtar(bucket, kimlik, window_seconds)
    now = time.time()
    window = int(now // window_seconds)
    count = await _hit_redis(key, window, window_seconds)
    if count is None:
        count = _hit_memory(key, now, window_seconds)
    if count > limit:
        raise _rate_limit_hatasi(_retry_saniye(window, window_seconds, now))


async def deneme_al(
    bucket: str,
    subject: str,
    limit: int,
    *,
    window_seconds: int = WINDOW_SECONDS,
) -> None:
    if not get_settings().rate_limit_enabled:
        return
    if window_seconds <= 0:
        raise ValueError("window_seconds pozitif olmalı")
    key = _anahtar(bucket, _hesap_kimligi(subject), window_seconds)
    now = time.time()
    window = int(now // window_seconds)
    count = await _hit_redis(key, window, window_seconds)
    if count is None:
        count = _hit_memory(key, now, window_seconds)
    if count > limit:
        raise _rate_limit_hatasi(_retry_saniye(window, window_seconds, now))


async def sifirla(bucket: str, subject: str, *, window_seconds: int = WINDOW_SECONDS) -> None:
    if not get_settings().rate_limit_enabled:
        return
    key = _anahtar(bucket, _hesap_kimligi(subject), window_seconds)
    window = int(time.time() // window_seconds)
    client = _get_redis()
    if client is not None:
        try:
            await client.delete(f"rl:{key}:{window}")
        except Exception:
            pass
    _memory.pop(key, None)


async def hedef_adres_izni(email: str) -> bool:
    if not get_settings().rate_limit_enabled:
        return True
    key = _anahtar(HEDEF_ADRES_BUCKET, _hesap_kimligi(email), HEDEF_ADRES_PENCERE_SANIYE)
    now = time.time()
    window = int(now // HEDEF_ADRES_PENCERE_SANIYE)
    count = await _hit_redis(key, window, HEDEF_ADRES_PENCERE_SANIYE)
    if count is None:
        count = _hit_memory(key, now, HEDEF_ADRES_PENCERE_SANIYE)
    return count <= HEDEF_ADRES_LIMITI


def _basarisiz_anahtar(bucket: str, subject: str) -> str:
    return _anahtar(f"{bucket}_basarisiz", _hesap_kimligi(subject), HESAP_BASARISIZ_HAFIZA_SANIYE)


async def _basarisiz_oku(key: str) -> tuple[int, float]:
    now = time.time()
    client = _get_redis()
    if client is not None:
        try:
            sayi, son = await client.mget(f"rl:{key}:n", f"rl:{key}:t")
            if sayi is None or son is None:
                return 0, 0.0
            return int(sayi), float(son)
        except Exception:
            pass
    sayi_son = _basarisiz_memory.get(key)
    if sayi_son is None or now - sayi_son[1] > HESAP_BASARISIZ_HAFIZA_SANIYE:
        return 0, 0.0
    return sayi_son


async def hesap_gecikme_kontrol(bucket: str, subject: str) -> None:
    if not get_settings().rate_limit_enabled:
        return
    key = _basarisiz_anahtar(bucket, subject)
    sayi, son = await _basarisiz_oku(key)
    if sayi < HESAP_BASARISIZ_MUSAMAHA:
        return
    bekleme = min(HESAP_BASARISIZ_MAKS_BEKLEME, 2 ** (sayi - HESAP_BASARISIZ_MUSAMAHA + 1))
    kalan = son + bekleme - time.time()
    if kalan > 0:
        raise _rate_limit_hatasi(max(1, math.ceil(kalan)))


async def hesap_basarisiz_kaydet(bucket: str, subject: str) -> None:
    if not get_settings().rate_limit_enabled:
        return
    key = _basarisiz_anahtar(bucket, subject)
    now = time.time()
    client = _get_redis()
    if client is not None:
        try:
            sayi = await client.incr(f"rl:{key}:n")
            await client.set(f"rl:{key}:t", repr(now), ex=HESAP_BASARISIZ_HAFIZA_SANIYE)
            await client.expire(f"rl:{key}:n", HESAP_BASARISIZ_HAFIZA_SANIYE)
            return
        except Exception:
            pass
    onceki, _ = await _basarisiz_oku(key)
    _basarisiz_memory[key] = (onceki + 1, now)


async def hesap_basarisiz_sifirla(bucket: str, subject: str) -> None:
    if not get_settings().rate_limit_enabled:
        return
    key = _basarisiz_anahtar(bucket, subject)
    client = _get_redis()
    if client is not None:
        try:
            await client.delete(f"rl:{key}:n", f"rl:{key}:t")
        except Exception:
            pass
    _basarisiz_memory.pop(key, None)


def _govde_kontrol(request: Request, sinir: int) -> None:
    ham = request.headers.get("content-length")
    if ham is not None:
        try:
            uzunluk = int(ham)
        except ValueError:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Geçersiz Content-Length")
        if uzunluk > sinir:
            raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "İstek gövdesi çok büyük")


class GovdeSinirliRota(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Awaitable[Response]]:
        orijinal = super().get_route_handler()

        async def sinirli(request: Request) -> Response:
            _govde_kontrol(request, GOVDE_SINIRI_BAYT)
            govde = await request.body()
            if len(govde) > GOVDE_SINIRI_BAYT:
                raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "İstek gövdesi çok büyük")
            return await orijinal(request)

        return sinirli
