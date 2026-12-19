from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import yazma
from app.core.deps import Principal, get_principal, get_tenant_session
from app.modules.doviz.errors import DovizError, TcmbHatasi
from app.modules.kasa import service
from app.modules.kasa.models import Hesap, HesapHareket
from app.modules.kasa.schemas import (
    HesapBakiyeOut,
    HesapCreate,
    HesapHareketOut,
    HesapListOut,
    HesapOut,
    HesapUpdate,
    OdemeIstek,
)
from app.modules.muhasebe import service as muhasebe_service

router = APIRouter(prefix="/api/kasa", tags=["kasa"])


async def _get_or_404(session: AsyncSession, hesap_id: uuid.UUID) -> Hesap:
    hesap = await session.get(Hesap, hesap_id)
    if hesap is None:
        raise HTTPException(404, "Hesap bulunamadı")
    return hesap


@router.post("/hesaplar", response_model=HesapOut, status_code=201, dependencies=[yazma("kasa")])
async def create_hesap(
    body: HesapCreate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> Hesap:
    hesap = Hesap(tenant_id=principal.tenant_id, **body.model_dump(mode="json"))
    session.add(hesap)
    await session.flush()
    return hesap


@router.get("/hesaplar", response_model=list[HesapListOut])
async def list_hesap(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> list[HesapListOut]:
    stmt = select(Hesap).order_by(Hesap.created_at, Hesap.id).limit(limit).offset(offset)
    hesaplar = list((await session.scalars(stmt)).all())
    bakiyeler = await service.get_hesap_bakiyeler(session, [hesap.id for hesap in hesaplar])
    return [
        HesapListOut(**HesapOut.model_validate(hesap).model_dump(), bakiye=str(bakiyeler[hesap.id]))
        for hesap in hesaplar
    ]


@router.get("/hesaplar/{hesap_id}", response_model=HesapOut)
async def get_hesap(hesap_id: uuid.UUID, session: AsyncSession = Depends(get_tenant_session, scope="function")) -> Hesap:
    return await _get_or_404(session, hesap_id)


@router.patch("/hesaplar/{hesap_id}", response_model=HesapOut, dependencies=[yazma("kasa")])
async def update_hesap(
    hesap_id: uuid.UUID,
    body: HesapUpdate,
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> Hesap:
    hesap = await _get_or_404(session, hesap_id)
    degisiklik = body.model_dump(exclude_unset=True, mode="json")
    if "para_birimi" in degisiklik and degisiklik["para_birimi"] != hesap.para_birimi:
        var = await session.scalar(select(HesapHareket.id).where(HesapHareket.hesap_id == hesap_id).limit(1))
        if var is not None:
            raise HTTPException(409, "Hareketi olan hesabın para birimi değiştirilemez")
    for key, value in degisiklik.items():
        setattr(hesap, key, value)
    await session.flush()
    return hesap


@router.delete("/hesaplar/{hesap_id}", status_code=204, dependencies=[yazma("kasa")])
async def delete_hesap(hesap_id: uuid.UUID, session: AsyncSession = Depends(get_tenant_session, scope="function")) -> Response:
    hesap = await _get_or_404(session, hesap_id)
    await session.delete(hesap)
    try:
        await session.flush()
    except IntegrityError:
        raise HTTPException(409, "Hesapta hareket var")
    return Response(status_code=204)


@router.get("/hesaplar/{hesap_id}/bakiye", response_model=HesapBakiyeOut)
async def hesap_bakiye(
    hesap_id: uuid.UUID, session: AsyncSession = Depends(get_tenant_session, scope="function")
) -> HesapBakiyeOut:
    await _get_or_404(session, hesap_id)
    return HesapBakiyeOut(hesap_id=hesap_id, bakiye=await service.get_hesap_bakiye(session, hesap_id))


@router.get("/hareketler", response_model=list[HesapHareketOut])
async def list_hareket(
    hesap_id: uuid.UUID | None = None,
    cari_id: uuid.UUID | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> list[HesapHareket]:
    stmt = (
        select(HesapHareket)
        .order_by(HesapHareket.tarih, HesapHareket.created_at, HesapHareket.id)
        .limit(limit)
        .offset(offset)
    )
    if hesap_id is not None:
        stmt = stmt.where(HesapHareket.hesap_id == hesap_id)
    if cari_id is not None:
        stmt = stmt.where(HesapHareket.cari_id == cari_id)
    return list((await session.scalars(stmt)).all())


@router.post("/tahsilat", response_model=HesapHareketOut, status_code=201, dependencies=[yazma("kasa_tahsilat")])
async def post_tahsilat(
    body: OdemeIstek,
    response: Response,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> HesapHareket:
    try:
        hareket, yeni_kayit = await service.tahsilat_kaydet(
            session,
            principal.tenant_id,
            body.hesap_id,
            body.cari_id,
            body.tutar,
            body.tarih,
            body.aciklama,
            kur=body.kur,
            istemci_id=body.istemci_id,
        )
        if not yeni_kayit:
            response.status_code = 200
        return hareket
    except service.NotFoundError as exc:
        raise HTTPException(404, str(exc))
    except muhasebe_service.StateError as exc:
        raise HTTPException(409, str(exc))
    except TcmbHatasi as exc:
        raise HTTPException(502, str(exc))
    except DovizError as exc:
        raise HTTPException(422, str(exc))
    except ValueError as exc:
        raise HTTPException(422, str(exc))


@router.post("/odeme", response_model=HesapHareketOut, status_code=201, dependencies=[yazma("kasa")])
async def post_odeme(
    body: OdemeIstek,
    response: Response,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> HesapHareket:
    try:
        hareket, yeni_kayit = await service.odeme_kaydet(
            session,
            principal.tenant_id,
            body.hesap_id,
            body.cari_id,
            body.tutar,
            body.tarih,
            body.aciklama,
            kur=body.kur,
            istemci_id=body.istemci_id,
        )
        if not yeni_kayit:
            response.status_code = 200
        return hareket
    except service.NotFoundError as exc:
        raise HTTPException(404, str(exc))
    except muhasebe_service.StateError as exc:
        raise HTTPException(409, str(exc))
    except TcmbHatasi as exc:
        raise HTTPException(502, str(exc))
    except DovizError as exc:
        raise HTTPException(422, str(exc))
    except ValueError as exc:
        raise HTTPException(422, str(exc))
