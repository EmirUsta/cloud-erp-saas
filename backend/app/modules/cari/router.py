from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import yazma
from app.core.deps import Principal, get_principal, get_tenant_session
from app.modules.cari.kimlik import kimlik_hatasi
from app.modules.cari.models import Cari
from app.modules.cari.schemas import CariCreate, CariListOut, CariOut, CariTip, CariUpdate
from app.modules.cari_hareket.service import get_bakiyeler

router = APIRouter(prefix="/api/cari", tags=["cari"], dependencies=[yazma("cari")])


async def _get_or_404(session: AsyncSession, cari_id: uuid.UUID) -> Cari:
    cari = await session.get(Cari, cari_id)
    if cari is None:
        raise HTTPException(404, "Cari bulunamadı")
    return cari


@router.post("", response_model=CariOut, status_code=201)
async def create_cari(
    body: CariCreate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> Cari:
    cari = Cari(tenant_id=principal.tenant_id, **body.model_dump())
    session.add(cari)
    try:
        await session.flush()
    except IntegrityError:
        raise HTTPException(409, "vergi_no zaten kayıtlı")
    return cari


def _ilike_deseni(metin: str) -> str:
    kacis = metin.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{kacis}%"


@router.get("", response_model=list[CariListOut])
async def list_cari(
    tip: CariTip | None = None,
    q: str | None = Query(None, max_length=255),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> list[CariListOut]:
    stmt = select(Cari)
    if tip is not None:
        stmt = stmt.where(Cari.tip == tip.value)
    arama = q.strip() if q else ""
    if arama:
        desen = _ilike_deseni(arama)
        stmt = stmt.where(or_(Cari.unvan.ilike(desen, escape="\\"), Cari.vergi_no.ilike(desen, escape="\\")))
    stmt = stmt.order_by(Cari.created_at, Cari.id).limit(limit).offset(offset)
    cariler = list((await session.scalars(stmt)).all())
    bakiyeler = await get_bakiyeler(session, [cari.id for cari in cariler])
    return [
        CariListOut(**CariOut.model_validate(cari).model_dump(), bakiye=str(bakiyeler[cari.id]))
        for cari in cariler
    ]


@router.get("/{cari_id}", response_model=CariOut)
async def get_cari(cari_id: uuid.UUID, session: AsyncSession = Depends(get_tenant_session, scope="function")) -> Cari:
    return await _get_or_404(session, cari_id)


@router.patch("/{cari_id}", response_model=CariOut)
async def update_cari(
    cari_id: uuid.UUID,
    body: CariUpdate,
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> Cari:
    cari = await _get_or_404(session, cari_id)
    degisen = body.model_dump(exclude_unset=True)
    for key, value in degisen.items():
        if key == "ulke" and value is None:
            continue
        setattr(cari, key, value)
    if {"vergi_no", "ad", "soyad"} & degisen.keys():
        hata = kimlik_hatasi(cari.vergi_no, cari.ad, cari.soyad)
        if hata is not None:
            raise HTTPException(422, hata)
    try:
        await session.flush()
    except IntegrityError:
        raise HTTPException(409, "vergi_no zaten kayıtlı")
    return cari


@router.delete("/{cari_id}", status_code=204)
async def delete_cari(cari_id: uuid.UUID, session: AsyncSession = Depends(get_tenant_session, scope="function")) -> Response:
    cari = await _get_or_404(session, cari_id)
    await session.delete(cari)
    return Response(status_code=204)
