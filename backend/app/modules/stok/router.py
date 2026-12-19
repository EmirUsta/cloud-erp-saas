from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import yazma
from app.core.deps import Principal, get_principal, get_tenant_session
from app.modules.stok import service
from app.modules.stok.models import Depo, StokHareket, Urun
from app.modules.stok.schemas import (
    BakiyeOut,
    DepoBakiyeOut,
    DepoCreate,
    DepoOut,
    DepoSilSonuc,
    DepoUpdate,
    DuzeltmeCreate,
    HareketOut,
    HareketTip,
    TransferCreate,
    TransferOut,
    UrunBakiyeOut,
    UrunCreate,
    UrunOut,
    UrunTip,
    UrunUpdate,
)

router = APIRouter(prefix="/api/stok", tags=["stok"], dependencies=[yazma("stok")])


async def _get_or_404(session: AsyncSession, urun_id: uuid.UUID) -> Urun:
    urun = await session.get(Urun, urun_id)
    if urun is None:
        raise HTTPException(404, "Urun not found")
    return urun


def _tekillik_hatasi(exc: IntegrityError) -> HTTPException:
    if "uq_urunler_tenant_barkod" in str(exc.orig):
        return HTTPException(409, "barkod zaten kayıtlı")
    return HTTPException(409, "kod already exists")


def _ilike_deseni(metin: str) -> str:
    kacis = metin.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{kacis}%"


async def _depo_or_404(session: AsyncSession, tenant_id: uuid.UUID, depo_id: uuid.UUID) -> Depo:
    try:
        return await service.depo_getir(session, tenant_id, depo_id)
    except service.DepoNotFound:
        raise HTTPException(404, "Depo not found")


@router.post("/duzeltme", response_model=HareketOut, status_code=201)
async def duzeltme(
    body: DuzeltmeCreate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> StokHareket:
    if body.miktar == 0:
        raise HTTPException(422, "miktar must not be zero")
    await _get_or_404(session, body.urun_id)
    try:
        if body.depo_id is not None:
            await service.aktif_depo(session, principal.tenant_id, body.depo_id)
        return await service.add_hareket(
            session,
            principal.tenant_id,
            body.urun_id,
            body.miktar,
            HareketTip.duzeltme,
            kaynak_tip="manuel",
            aciklama=body.aciklama,
            depo_id=body.depo_id,
        )
    except service.DepoError as exc:
        raise HTTPException(422, str(exc))


@router.post("/transfer", response_model=TransferOut, status_code=201)
async def transfer(
    body: TransferCreate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> TransferOut:
    await _get_or_404(session, body.urun_id)
    try:
        sonuc = await service.transfer(
            session,
            principal.tenant_id,
            body.urun_id,
            body.kaynak_depo_id,
            body.hedef_depo_id,
            body.miktar,
            body.aciklama,
        )
    except service.DepoError as exc:
        raise HTTPException(422, str(exc))
    return TransferOut(
        transfer_id=sonuc.transfer_id,
        urun_id=body.urun_id,
        kaynak_depo_id=body.kaynak_depo_id,
        hedef_depo_id=body.hedef_depo_id,
        miktar=body.miktar,
        kaynak_bakiye=sonuc.kaynak_bakiye,
        hedef_bakiye=sonuc.hedef_bakiye,
    )


@router.get("/depolar", response_model=list[DepoOut])
async def list_depo(
    aktif: bool | None = None,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> list[Depo]:
    return await service.depo_listele(session, principal.tenant_id, aktif)


@router.post("/depolar", response_model=DepoOut, status_code=201)
async def create_depo(
    body: DepoCreate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> Depo:
    try:
        return await service.depo_olustur(session, principal.tenant_id, body)
    except service.DepoError as exc:
        raise HTTPException(422, str(exc))
    except IntegrityError:
        raise HTTPException(409, "kod already exists")


@router.get("/depolar/{depo_id}", response_model=DepoOut)
async def get_depo(
    depo_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> Depo:
    return await _depo_or_404(session, principal.tenant_id, depo_id)


@router.patch("/depolar/{depo_id}", response_model=DepoOut)
async def update_depo(
    depo_id: uuid.UUID,
    body: DepoUpdate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> Depo:
    depo = await _depo_or_404(session, principal.tenant_id, depo_id)
    try:
        return await service.depo_guncelle(session, principal.tenant_id, depo, body)
    except service.DepoError as exc:
        raise HTTPException(422, str(exc))


@router.delete("/depolar/{depo_id}", response_model=DepoSilSonuc)
async def delete_depo(
    depo_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> DepoSilSonuc:
    depo = await _depo_or_404(session, principal.tenant_id, depo_id)
    try:
        islem = await service.depo_sil(session, principal.tenant_id, depo)
    except service.DepoError as exc:
        raise HTTPException(422, str(exc))
    return DepoSilSonuc(depo_id=depo_id, islem=islem)


@router.post("", response_model=UrunOut, status_code=201)
async def create_urun(
    body: UrunCreate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> Urun:
    data = body.model_dump()
    data["kdv_orani"] = body.kdv_orani.value
    data["tip"] = body.tip.value
    urun = Urun(tenant_id=principal.tenant_id, **data)
    session.add(urun)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise _tekillik_hatasi(exc)
    return urun


@router.get("", response_model=list[UrunOut])
async def list_urun(
    aktif: bool | None = None,
    tip: UrunTip | None = None,
    q: str | None = Query(None, max_length=255),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> list[Urun]:
    stmt = select(Urun).where(Urun.tenant_id == principal.tenant_id)
    if aktif is not None:
        stmt = stmt.where(Urun.aktif == aktif)
    if tip is not None:
        stmt = stmt.where(Urun.tip == tip.value)
    arama = q.strip() if q else ""
    if arama:
        desen = _ilike_deseni(arama)
        stmt = stmt.where(
            or_(
                Urun.ad.ilike(desen, escape="\\"),
                Urun.kod.ilike(desen, escape="\\"),
                Urun.barkod.ilike(desen, escape="\\"),
            )
        )
    stmt = stmt.order_by(Urun.created_at, Urun.id).limit(limit).offset(offset)
    return list((await session.scalars(stmt)).all())


@router.get("/barkod/{kod}", response_model=UrunOut)
async def urun_barkod(
    kod: str,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> Urun:
    urun = await service.urun_barkoddan(session, principal.tenant_id, kod)
    if urun is None:
        raise HTTPException(404, "Bu barkodla ürün bulunamadı")
    return urun


@router.get("/bakiyeler", response_model=list[UrunBakiyeOut])
async def bakiyeler(
    depo_id: uuid.UUID | None = None,
    urun_id: list[uuid.UUID] | None = Query(None),
    aktif: bool | None = None,
    limit: int | None = Query(None, ge=1, le=500),
    offset: int = Query(0, ge=0),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> list[service.UrunBakiyeSonuc]:
    if depo_id is not None:
        await _depo_or_404(session, principal.tenant_id, depo_id)
    return await service.urun_bakiyeleri(
        session,
        principal.tenant_id,
        depo_id=depo_id,
        urun_ids=urun_id,
        aktif=aktif,
        limit=limit,
        offset=offset,
    )


@router.get("/{urun_id}/bakiye", response_model=BakiyeOut)
async def bakiye(
    urun_id: uuid.UUID,
    depo_id: uuid.UUID | None = None,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> BakiyeOut:
    await _get_or_404(session, urun_id)
    if depo_id is not None:
        depo = await _depo_or_404(session, principal.tenant_id, depo_id)
        return BakiyeOut(
            urun_id=urun_id,
            bakiye=await service.get_stok(session, urun_id, depo.id),
            depo_id=depo.id,
            depolar=None,
        )
    kirilim = await service.depo_bakiyeleri(session, principal.tenant_id, urun_id)
    return BakiyeOut(
        urun_id=urun_id,
        bakiye=await service.get_stok(session, urun_id),
        depo_id=None,
        depolar=[
            DepoBakiyeOut(
                depo_id=item.depo.id,
                kod=item.depo.kod,
                ad=item.depo.ad,
                aktif=item.depo.aktif,
                bakiye=item.bakiye,
            )
            for item in kirilim
        ],
    )


@router.get("/{urun_id}", response_model=UrunOut)
async def get_urun(urun_id: uuid.UUID, session: AsyncSession = Depends(get_tenant_session, scope="function")) -> Urun:
    return await _get_or_404(session, urun_id)


@router.patch("/{urun_id}", response_model=UrunOut)
async def update_urun(
    urun_id: uuid.UUID,
    body: UrunUpdate,
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> Urun:
    urun = await _get_or_404(session, urun_id)
    degisen = body.model_dump(exclude_unset=True)
    if "tip" in degisen and body.tip.value != urun.tip and await service.tipi_kilitli_mi(session, urun.id):
        raise HTTPException(422, "Stok veya fatura hareketi olan ürünün tipi değiştirilemez")
    for key, value in degisen.items():
        if key == "kdv_orani" and value is not None:
            value = body.kdv_orani.value
        if key == "tip":
            value = body.tip.value
        setattr(urun, key, value)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise _tekillik_hatasi(exc)
    return urun
