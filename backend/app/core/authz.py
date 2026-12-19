from __future__ import annotations

import re
from typing import Any

from fastapi import Depends, HTTPException, Request, status

from app.core.deps import SAFE_METHODS, Principal, get_principal
from app.core.roller import MUHASEBE, SATIS, YONETICI

YETKI_YOK = "Bu işlem için yetkiniz yok"

_MUHASEBE_VE_USTU = frozenset({YONETICI, MUHASEBE})
_TICARI = frozenset({YONETICI, MUHASEBE, SATIS})

YAZMA_IZINLERI: dict[str, frozenset[str]] = {
    "yalniz_okuma": frozenset(),
    "cari": _TICARI,
    "fatura": _TICARI,
    "kasa_tahsilat": _TICARI,
    "efatura_gonder": _TICARI,
    "stok": _MUHASEBE_VE_USTU,
    "kasa": _MUHASEBE_VE_USTU,
    "banka": _MUHASEBE_VE_USTU,
    "cek": _MUHASEBE_VE_USTU,
    "doviz": _MUHASEBE_VE_USTU,
    "goc": _MUHASEBE_VE_USTU,
    "muhasebe": _MUHASEBE_VE_USTU,
    "efatura": _MUHASEBE_VE_USTU,
}

KILIT_MUAF_MODULLER: frozenset[str] = frozenset({"kasa_tahsilat"})

KILIT_MUAF_YOLLAR: tuple[re.Pattern[str], ...] = (
    re.compile(r"^/api/kasa/odeme$"),
    re.compile(r"^/api/banka/satirlar/(toplu-onayla|[^/]+/onayla)$"),
    re.compile(r"^/api/abonelik(/|$)"),
    re.compile(r"^/api/hesap(/|$)"),
    re.compile(r"^/api/disa-aktar(/|$)"),
    re.compile(r"^/api/destek(/|$)"),
    re.compile(r"^/api/kvkk(/|$)"),
    re.compile(r"^/api/auth(/|$)"),
    re.compile(r"^/api/dev(/|$)"),
    re.compile(r"^/api/musavir/auth(/|$)"),
    re.compile(r"^/api/musavir/davetler(/|$)"),
    re.compile(r"^/api/musavir/firmalar/[^/]+/token$"),
)


def _kilit_muaf(modul: str | None, yol: str) -> bool:
    if modul in KILIT_MUAF_MODULLER:
        return True
    return any(desen.match(yol) for desen in KILIT_MUAF_YOLLAR)


async def _abonelik_kilit_kontrolu(request: Request, principal: Principal, modul: str | None) -> None:
    if request.method in SAFE_METHODS or _kilit_muaf(modul, request.url.path):
        return
    from app.core.db import get_sessionmaker, set_tenant
    from app.modules.abonelik.service import KILIT_MESAJI, yazma_kilitli_mi

    async with get_sessionmaker()() as session:
        await set_tenant(session, principal.tenant_id)
        kilitli = await yazma_kilitli_mi(session, principal.tenant_id)
    if kilitli:
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, KILIT_MESAJI)


def _yazma_kontrolu(modul: str, izinli: frozenset[str]) -> Any:
    async def _kontrol(request: Request, principal: Principal = Depends(get_principal)) -> Principal:
        if request.method in SAFE_METHODS:
            return principal
        if izinli.isdisjoint(principal.roles):
            raise HTTPException(status.HTTP_403_FORBIDDEN, YETKI_YOK)
        await _abonelik_kilit_kontrolu(request, principal, modul)
        return principal

    return _kontrol


def yazma(modul: str) -> Any:
    return Depends(_yazma_kontrolu(modul, YAZMA_IZINLERI[modul]))


def yalniz_roller(*roller: str) -> Any:
    izinli = frozenset(roller)

    async def _kontrol(request: Request, principal: Principal = Depends(get_principal)) -> Principal:
        if izinli.isdisjoint(principal.roles):
            raise HTTPException(status.HTTP_403_FORBIDDEN, YETKI_YOK)
        await _abonelik_kilit_kontrolu(request, principal, None)
        return principal

    return Depends(_kontrol)
