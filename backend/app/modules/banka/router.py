from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import yazma
from app.core.deps import Principal, get_principal, get_tenant_session
from app.modules.banka import service
from app.modules.banka.models import EkstreIcerik, EkstreSatir
from app.modules.banka.parser import ParseError, parse_file
from app.modules.banka.schemas import (
    EkstreSonuc,
    IcerikOut,
    OnaylaIstek,
    SatirOut,
    TopluOnaylaIstek,
    TopluSonuc,
    TopluSonucSatir,
)

router = APIRouter(prefix="/api/banka", tags=["banka"], dependencies=[yazma("banka")])

MAX_UPLOAD = 5 * 1024 * 1024
DURUMLAR = {"bekliyor", "eslesti", "yok_sayildi"}


def _http(exc: Exception) -> HTTPException:
    if isinstance(exc, service.NotFoundError):
        return HTTPException(404, str(exc))
    if isinstance(exc, service.StateError | service.DuplicateFileError):
        return HTTPException(409, str(exc))
    return HTTPException(422, str(exc))


@router.post("/ekstre/{hesap_id}", response_model=EkstreSonuc, status_code=201)
async def ekstre_yukle(
    hesap_id: uuid.UUID,
    dosya: UploadFile = File(...),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> EkstreSonuc:
    data = await dosya.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "Dosya çok büyük")
    try:
        rows = parse_file(dosya.filename or "", data)
    except ParseError as exc:
        raise HTTPException(422, str(exc))
    try:
        icerik, eklenen, atlanan, onerili = await service.ekstre_yukle(
            session, principal.tenant_id, hesap_id, dosya.filename or "ekstre", data, rows
        )
    except (service.NotFoundError, service.DuplicateFileError) as exc:
        raise _http(exc)
    return EkstreSonuc(
        icerik=IcerikOut.model_validate(icerik),
        toplam_satir=len(rows),
        eklenen=eklenen,
        mukerrer_atlanan=atlanan,
        onerili=onerili,
    )


@router.get("/ekstre", response_model=list[IcerikOut])
async def list_ekstre(
    hesap_id: uuid.UUID | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> list[EkstreIcerik]:
    stmt = (
        select(EkstreIcerik)
        .order_by(EkstreIcerik.created_at.desc(), EkstreIcerik.id)
        .limit(limit)
        .offset(offset)
    )
    if hesap_id is not None:
        stmt = stmt.where(EkstreIcerik.hesap_id == hesap_id)
    return list((await session.scalars(stmt)).all())


@router.get("/satirlar", response_model=list[SatirOut])
async def list_satir(
    hesap_id: uuid.UUID | None = None,
    durum: str | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> list[EkstreSatir]:
    if durum is not None and durum not in DURUMLAR:
        raise HTTPException(422, "Geçersiz durum")
    stmt = (
        select(EkstreSatir)
        .order_by(EkstreSatir.tarih, EkstreSatir.created_at, EkstreSatir.id)
        .limit(limit)
        .offset(offset)
    )
    if hesap_id is not None:
        stmt = stmt.where(EkstreSatir.hesap_id == hesap_id)
    if durum is not None:
        stmt = stmt.where(EkstreSatir.durum == durum)
    return list((await session.scalars(stmt)).all())


@router.post("/satirlar/toplu-onayla", response_model=TopluSonuc)
async def toplu_onayla(
    body: TopluOnaylaIstek,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> TopluSonuc:
    sonuc = await service.toplu_onayla(session, principal.tenant_id, body.esik, body.hesap_id)
    satirlar = [
        TopluSonucSatir(
            satir_id=sid,
            basarili=satir is not None,
            hata=hata,
            kasa_hareket_id=satir.kasa_hareket_id if satir is not None else None,
        )
        for sid, satir, hata in sonuc
    ]
    ok = sum(1 for s in satirlar if s.basarili)
    return TopluSonuc(esik=body.esik, onaylanan=ok, basarisiz=len(satirlar) - ok, sonuclar=satirlar)


@router.post("/satirlar/{satir_id}/onayla", response_model=SatirOut)
async def onayla(
    satir_id: uuid.UUID,
    body: OnaylaIstek,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> EkstreSatir:
    try:
        return await service.onayla(session, principal.tenant_id, satir_id, body.cari_id, body.fatura_id)
    except (
        service.NotFoundError,
        service.StateError,
        service.ValidationFailure,
    ) as exc:
        raise _http(exc)


@router.post("/satirlar/{satir_id}/yoksay", response_model=SatirOut)
async def yoksay(
    satir_id: uuid.UUID, session: AsyncSession = Depends(get_tenant_session, scope="function")
) -> EkstreSatir:
    try:
        return await service.yoksay(session, satir_id)
    except (service.NotFoundError, service.StateError) as exc:
        raise _http(exc)
