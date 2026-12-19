from __future__ import annotations

import uuid
from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import yazma, yalniz_roller
from app.core.deps import Principal, get_principal, get_tenant_session
from app.core.ratelimit import enforce
from app.core.roller import YONETICI
from app.modules.efatura import service
from app.modules.efatura.models import EfaturaEntegratorAyari, EfaturaGonderim, FirmaProfili
from app.modules.efatura.providers import ProviderError
from app.modules.efatura.schemas import (
    EntegratorIn,
    EntegratorOut,
    EntegratorTestOut,
    FirmaProfiliOut,
    GonderimOut,
)


class _GizliGirdiliRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        asil = super().get_route_handler()

        async def isleyici(request: Request) -> Response:
            try:
                return await asil(request)
            except RequestValidationError as exc:
                temiz = [{k: v for k, v in hata.items() if k != "input"} for hata in exc.errors()]
                raise RequestValidationError(temiz) from None

        return isleyici


router = APIRouter(prefix="/api/efatura", tags=["efatura"])
entegrator_router = APIRouter(
    prefix="/entegrator",
    route_class=_GizliGirdiliRoute,
    dependencies=[yalniz_roller(YONETICI)],
)

GONDER_DAKIKA_LIMITI = 30


def _http(exc: Exception) -> HTTPException:
    if isinstance(exc, service.NotFoundError):
        return HTTPException(404, str(exc))
    if isinstance(exc, service.ConflictError):
        return HTTPException(409, str(exc))
    return HTTPException(422, str(exc))


_ERRORS = (service.NotFoundError, service.ConflictError, service.ValidationFailure)


def _entegrator_out(ayar: EfaturaEntegratorAyari) -> EntegratorOut:
    son4 = ayar.api_anahtar_son4
    return EntegratorOut(
        saglayici=ayar.saglayici,
        ortam=ayar.ortam,
        etiket=ayar.etiket,
        aktif=ayar.aktif,
        anahtar_kayitli=ayar.api_anahtar_sifreli is not None,
        anahtar_maske=f"****{son4}" if son4 else None,
        guncelleme=ayar.guncelleme,
    )


@router.get("/firma-profili", response_model=FirmaProfiliOut)
async def get_firma_profili(session: AsyncSession = Depends(get_tenant_session, scope="function")) -> FirmaProfili:
    profil = await service.get_profil(session)
    if profil is None:
        raise HTTPException(404, "Firma profili tanımlı değil")
    return profil


class FirmaProfiliKismi(BaseModel):
    unvan: str | None = None
    vkn: str | None = None
    vergi_dairesi: str | None = None
    adres: str | None = None
    il: str | None = None
    ilce: str | None = None
    posta_kodu: str | None = None
    ulke: str | None = None
    email: str | None = None
    telefon: str | None = None
    ad: str | None = None
    soyad: str | None = None
    negatif_stok_izni: bool | None = None


@router.put("/firma-profili", response_model=FirmaProfiliOut, dependencies=[yazma("efatura")])
async def put_firma_profili(
    body: FirmaProfiliKismi,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> FirmaProfili:
    try:
        return await service.put_profil(session, principal.tenant_id, body.model_dump(exclude_unset=True))
    except service.ValidationFailure as exc:
        raise _http(exc)


@entegrator_router.get("", response_model=EntegratorOut)
async def get_entegrator(session: AsyncSession = Depends(get_tenant_session, scope="function")) -> EntegratorOut:
    ayar = await service.entegrator_ayari(session)
    if ayar is None:
        raise HTTPException(404, "e-Fatura entegratör ayarı yapılmamış")
    return _entegrator_out(ayar)


@entegrator_router.put("", response_model=EntegratorOut)
async def put_entegrator(
    body: EntegratorIn,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> EntegratorOut:
    try:
        ayar = await service.put_entegrator(session, principal.tenant_id, body)
    except _ERRORS as exc:
        raise _http(exc)
    return _entegrator_out(ayar)


@entegrator_router.post("/test", response_model=EntegratorTestOut)
async def test_entegrator(session: AsyncSession = Depends(get_tenant_session, scope="function")) -> EntegratorTestOut:
    try:
        basarili, mesaj = await service.entegrator_test(session)
    except _ERRORS as exc:
        raise _http(exc)
    return EntegratorTestOut(basarili=basarili, mesaj=mesaj)


router.include_router(entegrator_router)


@router.post("/fatura/{fatura_id}/gonder", response_model=GonderimOut, status_code=201, dependencies=[yazma("efatura_gonder")])
async def gonder(
    fatura_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> EfaturaGonderim:
    await enforce(request, "efatura_gonder", GONDER_DAKIKA_LIMITI, str(principal.tenant_id), ip_bagimsiz=True)
    try:
        return await service.gonder(session, principal.tenant_id, fatura_id)
    except ProviderError as exc:
        raise HTTPException(503, str(exc))
    except _ERRORS as exc:
        raise _http(exc)


@router.get("/fatura/{fatura_id}/gonderimler", response_model=list[GonderimOut])
async def gonderimler(
    fatura_id: uuid.UUID, session: AsyncSession = Depends(get_tenant_session, scope="function")
) -> list[EfaturaGonderim]:
    try:
        return await service.list_gonderimler(session, fatura_id)
    except _ERRORS as exc:
        raise _http(exc)


@router.get("/fatura/{fatura_id}/xml")
async def fatura_xml(fatura_id: uuid.UUID, session: AsyncSession = Depends(get_tenant_session, scope="function")) -> Response:
    try:
        _, xml = await service.build_xml(session, fatura_id)
    except _ERRORS as exc:
        raise _http(exc)
    return Response(content=xml, media_type="application/xml")


@router.post("/gonderim/{gonderim_id}/durum-guncelle", response_model=GonderimOut, dependencies=[yazma("efatura")])
async def durum_guncelle(
    gonderim_id: uuid.UUID,
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> EfaturaGonderim:
    try:
        provider = await service.gonderim_saglayicisi(session)
        return await service.durum_guncelle(session, gonderim_id, provider)
    except ProviderError as exc:
        raise HTTPException(503, str(exc))
    except _ERRORS as exc:
        raise _http(exc)
