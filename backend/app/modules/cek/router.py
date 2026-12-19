from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import yazma
from app.core.deps import Principal, get_principal, get_tenant_session
from app.modules.cek import service
from app.modules.cek.models import CekHareket, CekSenet
from app.modules.cek.schemas import (
    CekCreate,
    CekDetayOut,
    CekDurum,
    CekHareketOut,
    CekOut,
    CekTur,
    CiroIstek,
    IslemIstek,
    OdeIstek,
    TahsilIstek,
    VadeKalemOut,
    VadeRaporuOut,
    VadeToplamOut,
)
from app.modules.muhasebe import service as muhasebe_service

router = APIRouter(prefix="/api/cek", tags=["cek"], dependencies=[yazma("cek")])


def _detay(cek: CekSenet, hareketler: list[CekHareket]) -> CekDetayOut:
    return CekDetayOut(
        **CekOut.model_validate(cek).model_dump(),
        hareketler=[CekHareketOut.model_validate(h) for h in hareketler],
    )


async def _detay_yanit(session: AsyncSession, cek_id: uuid.UUID) -> CekDetayOut:
    cek, hareketler = await service.detay(session, cek_id)
    return _detay(cek, hareketler)


def _hata(exc: Exception) -> HTTPException:
    if isinstance(exc, service.NotFoundError):
        return HTTPException(404, str(exc))
    if isinstance(exc, (service.StateError, muhasebe_service.StateError)):
        return HTTPException(409, str(exc))
    return HTTPException(422, str(exc))


@router.post("", response_model=CekDetayOut, status_code=201)
async def create_cek(
    body: CekCreate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> CekDetayOut:
    try:
        cek = await service.olustur(session, principal.tenant_id, body)
    except (service.NotFoundError, service.StateError, muhasebe_service.StateError, ValueError) as exc:
        raise _hata(exc)
    return await _detay_yanit(session, cek.id)


@router.get("", response_model=list[CekOut])
async def list_cek(
    tur: CekTur | None = None,
    durum: CekDurum | None = None,
    vade_bas: date | None = None,
    vade_bit: date | None = None,
    cari_id: uuid.UUID | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> list[CekSenet]:
    return await service.listele(
        session,
        tur=tur.value if tur else None,
        durum=durum.value if durum else None,
        vade_bas=vade_bas,
        vade_bit=vade_bit,
        cari_id=cari_id,
        limit=limit,
        offset=offset,
    )


@router.get("/vade-raporu", response_model=VadeRaporuOut)
async def vade_raporu(
    gun: int = Query(30, ge=0, le=3650),
    limit: int = Query(500, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> VadeRaporuOut:
    bugun, bit, cekler, toplamlar = await service.vade_raporu(session, gun)
    return VadeRaporuOut(
        gun=gun,
        bas=bugun,
        bit=bit,
        kalemler=[
            VadeKalemOut(
                id=c.id,
                tur=c.tur,
                no=c.no,
                vade=c.vade,
                tutar=c.tutar,
                durum=c.durum,
                cari_id=c.cari_id,
                gecikmis=c.vade < bugun,
            )
            for c in cekler[offset : offset + limit]
        ],
        toplamlar=[VadeToplamOut(tur=tur, adet=adet, toplam=toplam) for tur, adet, toplam in toplamlar],
    )


@router.get("/{cek_id}", response_model=CekDetayOut)
async def get_cek(cek_id: uuid.UUID, session: AsyncSession = Depends(get_tenant_session, scope="function")) -> CekDetayOut:
    try:
        return await _detay_yanit(session, cek_id)
    except service.NotFoundError as exc:
        raise _hata(exc)


@router.post("/{cek_id}/tahsil", response_model=CekDetayOut)
async def tahsil(
    cek_id: uuid.UUID,
    body: TahsilIstek,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> CekDetayOut:
    try:
        await service.tahsil(session, principal.tenant_id, cek_id, body.hesap_id, body.tarih)
    except (service.NotFoundError, service.StateError, muhasebe_service.StateError, ValueError) as exc:
        raise _hata(exc)
    return await _detay_yanit(session, cek_id)


@router.post("/{cek_id}/ciro", response_model=CekDetayOut)
async def ciro(
    cek_id: uuid.UUID,
    body: CiroIstek,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> CekDetayOut:
    try:
        await service.ciro(session, principal.tenant_id, cek_id, body.cari_id, body.tarih)
    except (service.NotFoundError, service.StateError, muhasebe_service.StateError, ValueError) as exc:
        raise _hata(exc)
    return await _detay_yanit(session, cek_id)


@router.post("/{cek_id}/karsiliksiz", response_model=CekDetayOut)
async def karsiliksiz(
    cek_id: uuid.UUID,
    body: IslemIstek | None = None,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> CekDetayOut:
    try:
        await service.karsiliksiz(session, principal.tenant_id, cek_id, body.tarih if body else None)
    except (service.NotFoundError, service.StateError, muhasebe_service.StateError, ValueError) as exc:
        raise _hata(exc)
    return await _detay_yanit(session, cek_id)


@router.post("/{cek_id}/ode", response_model=CekDetayOut)
async def ode(
    cek_id: uuid.UUID,
    body: OdeIstek,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> CekDetayOut:
    try:
        await service.ode(session, principal.tenant_id, cek_id, body.hesap_id, body.tarih)
    except (service.NotFoundError, service.StateError, muhasebe_service.StateError, ValueError) as exc:
        raise _hata(exc)
    return await _detay_yanit(session, cek_id)


@router.post("/{cek_id}/iptal", response_model=CekDetayOut)
async def iptal(
    cek_id: uuid.UUID,
    body: IslemIstek | None = None,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> CekDetayOut:
    try:
        await service.iptal(session, principal.tenant_id, cek_id, body.tarih if body else None)
    except (service.NotFoundError, service.StateError, muhasebe_service.StateError, ValueError) as exc:
        raise _hata(exc)
    return await _detay_yanit(session, cek_id)
