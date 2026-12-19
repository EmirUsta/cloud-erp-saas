from __future__ import annotations

import uuid
from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import yalniz_roller, yazma
from app.core.config import get_settings
from app.core.deps import Principal, get_principal, get_tenant_session
from app.core.ratelimit import enforce
from app.core.roller import YONETICI
from app.modules.pazaryeri import service
from app.modules.pazaryeri.models import PazaryeriBaglanti, UrunEsleme
from app.modules.pazaryeri.providers import MOCK_ORTAMLAR, PAZARYERLERI
from app.modules.pazaryeri.schemas import (
    BaglantiCreate,
    BaglantiOut,
    EslemeCreate,
    EslemeOut,
    FaturalaOut,
    SaglayiciOut,
    SenkronIstek,
    SenkronOut,
    SiparisDetayOut,
    SiparisOut,
    TopluFaturalaIstek,
    TopluFaturalaSonuc,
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


SENKRON_DAKIKA_LIMITI = 10

router = APIRouter(
    prefix="/api/pazaryeri",
    tags=["pazaryeri"],
    dependencies=[yazma("fatura")],
    route_class=_GizliGirdiliRoute,
)


def _http(exc: service.PazaryeriError) -> HTTPException:
    if isinstance(exc, service.NotFoundError):
        return HTTPException(404, str(exc))
    if isinstance(exc, service.StateError):
        return HTTPException(409, str(exc))
    if isinstance(exc, service.EslemesizSatirlar):
        return HTTPException(
            422,
            detail={"mesaj": str(exc), "eslemesiz_satirlar": exc.liste},
        )
    return HTTPException(422, str(exc))


def _baglanti_out(row: PazaryeriBaglanti) -> BaglantiOut:
    return BaglantiOut(
        id=row.id,
        pazaryeri=row.pazaryeri,
        ad=row.ad,
        aktif=row.aktif,
        son_senkron=row.son_senkron,
        api_anahtar_maske=service.baglanti_maske(row),
        created_at=row.created_at,
    )


def _esleme_out(row: UrunEsleme) -> EslemeOut:
    return EslemeOut.model_validate(row)


@router.get("/saglayicilar", response_model=list[SaglayiciOut])
async def saglayicilar(_: Principal = Depends(get_principal)) -> list[SaglayiciOut]:
    return [SaglayiciOut(ad=ad, adapter_hazir=ad == "mock") for ad in PAZARYERLERI]


@router.get("/baglantilar", response_model=list[BaglantiOut])
async def baglanti_listele(
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> list[BaglantiOut]:
    return [_baglanti_out(row) for row in await service.baglanti_listele(session)]


@router.post("/baglantilar", response_model=BaglantiOut, status_code=201, dependencies=[yalniz_roller(YONETICI)])
async def baglanti_ekle(
    body: BaglantiCreate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> BaglantiOut:
    if body.pazaryeri == "mock" and get_settings().app_env not in MOCK_ORTAMLAR:
        raise HTTPException(400, "mock pazaryeri yalnızca geliştirme ve test ortamında kullanılabilir")
    if body.pazaryeri != "mock" and body.api_anahtar is None:
        raise HTTPException(422, "api_anahtar gerekli")
    row = await service.baglanti_ekle(session, principal.tenant_id, body)
    return _baglanti_out(row)


@router.delete("/baglantilar/{baglanti_id}", status_code=204, dependencies=[yalniz_roller(YONETICI)])
async def baglanti_sil(
    baglanti_id: uuid.UUID,
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> Response:
    try:
        await service.baglanti_sil(session, baglanti_id)
    except service.PazaryeriError as exc:
        raise _http(exc)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{baglanti_id}/senkron", response_model=SenkronOut)
async def senkron(
    baglanti_id: uuid.UUID,
    request: Request,
    body: SenkronIstek | None = None,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> SenkronOut:
    await enforce(request, "pazaryeri_senkron", SENKRON_DAKIKA_LIMITI, str(principal.tenant_id), ip_bagimsiz=True)
    try:
        return await service.senkron(session, principal.tenant_id, baglanti_id, body or SenkronIstek())
    except service.PazaryeriError as exc:
        raise _http(exc)


@router.get("/siparisler", response_model=list[SiparisOut])
async def siparis_listele(
    durum: str | None = Query(None, pattern="^(yeni|faturalandi|iptal|hata)$"),
    pazaryeri: str | None = Query(None, pattern="^(trendyol|hepsiburada|n11|amazon_tr|mock)$"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> list[SiparisOut]:
    rows = await service.siparis_listele(session, durum=durum, pazaryeri=pazaryeri, limit=limit, offset=offset)
    return [service.siparis_out(row) for row in rows]


@router.get("/siparisler/{siparis_id}", response_model=SiparisDetayOut)
async def siparis_detay(
    siparis_id: uuid.UUID,
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> SiparisDetayOut:
    try:
        row = await service.siparis_getir(session, siparis_id)
    except service.PazaryeriError as exc:
        raise _http(exc)
    base = service.siparis_out(row).model_dump()
    return SiparisDetayOut(**base, ham=row.ham)


@router.post("/siparis/toplu-faturala", response_model=list[TopluFaturalaSonuc])
async def toplu_faturala(
    body: TopluFaturalaIstek,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> list[TopluFaturalaSonuc]:
    return await service.toplu_faturala(session, principal.tenant_id, body.siparis_ids)


@router.post("/siparis/{siparis_id}/faturala", response_model=FaturalaOut)
async def faturala(
    siparis_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> FaturalaOut:
    try:
        return await service.faturala(session, principal.tenant_id, siparis_id)
    except service.PazaryeriError as exc:
        raise _http(exc)


@router.get("/eslemeler", response_model=list[EslemeOut])
async def esleme_listele(
    pazaryeri: str | None = Query(None, pattern="^(trendyol|hepsiburada|n11|amazon_tr|mock)$"),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> list[EslemeOut]:
    return [_esleme_out(row) for row in await service.esleme_listele(session, pazaryeri)]


@router.post("/eslemeler", response_model=EslemeOut, status_code=201)
async def esleme_ekle(
    body: EslemeCreate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> EslemeOut:
    try:
        row = await service.esleme_ekle(session, principal.tenant_id, body)
    except service.PazaryeriError as exc:
        raise _http(exc)
    return _esleme_out(row)


@router.delete("/eslemeler/{esleme_id}", status_code=204)
async def esleme_sil(
    esleme_id: uuid.UUID,
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> Response:
    try:
        await service.esleme_sil(session, esleme_id)
    except service.PazaryeriError as exc:
        raise _http(exc)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
