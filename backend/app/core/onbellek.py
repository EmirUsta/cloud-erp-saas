from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from pydantic import BaseModel

from app.core.config import get_settings

TTL_SECONDS = 60
DEVRE_SURESI_SANIYE = 30
logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

_redis_client: Any = None
_redis_url: str | None = None
_devre_acik_bitis: float = 0.0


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


def etkin() -> bool:
    return bool(get_settings().redis_url)


def _devre_acik() -> bool:
    return time.monotonic() < _devre_acik_bitis


def _devre_ac(islem: str) -> None:
    global _devre_acik_bitis
    if _devre_acik():
        return
    _devre_acik_bitis = time.monotonic() + DEVRE_SURESI_SANIYE
    logger.warning("onbellek devre açıldı (%s); Redis %d sn atlanacak", islem, DEVRE_SURESI_SANIYE)


def _surum_anahtari(tenant_id: uuid.UUID | str) -> str:
    return f"onb:{tenant_id}:surum"


def _anahtar(tenant_id: uuid.UUID | str, surum: int, ad: str) -> str:
    return f"onb:{tenant_id}:v{surum}:{ad}"


async def getir_veya_hesapla(
    tenant_id: uuid.UUID | str,
    ad: str,
    model: type[T],
    hesapla: Callable[[], Awaitable[T]],
) -> T:
    client = _get_redis()
    if client is None or _devre_acik():
        return await hesapla()
    try:
        surum = int(await client.get(_surum_anahtari(tenant_id)) or 0)
        anahtar = _anahtar(tenant_id, surum, ad)
        ham = await client.get(anahtar)
    except Exception:
        _devre_ac("okuma")
        return await hesapla()
    if ham is not None:
        try:
            return model.model_validate_json(ham)
        except ValueError:
            logger.warning("onbellek bozuk kayıt, yeniden hesaplanıyor: %s", anahtar)
    sonuc = await hesapla()
    if not _devre_acik():
        try:
            await client.set(anahtar, sonuc.model_dump_json(), ex=TTL_SECONDS)
        except Exception:
            _devre_ac("yazma")
    return sonuc


async def gecersiz_kil(tenant_id: uuid.UUID | str) -> None:
    if _devre_acik():
        return
    try:
        client = _get_redis()
        if client is None:
            return
        await client.incr(_surum_anahtari(tenant_id))
    except Exception:
        _devre_ac("geçersizleştirme")
