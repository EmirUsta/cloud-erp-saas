from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import yazma
from app.core.deps import Principal, get_principal, get_tenant_session
from app.modules.doviz import service
from app.modules.doviz.errors import DovizError, FirmaKuruNotFound, KurBulunamadi, TcmbHatasi
from app.modules.doviz.models import FirmaKuru
from app.modules.doviz.schemas import (
    DovizKuruOut,
    FirmaKuruCreate,
    FirmaKuruOut,
    FirmaKuruUpdate,
    KurListesiOut,
    KurOut,
    TcmbGuncellemeOut,
    TurTipi,
)
from app.modules.doviz.tcmb import TcmbClient

router = APIRouter(prefix="/api/doviz", tags=["doviz"], dependencies=[yazma("doviz")])


def get_tcmb() -> TcmbClient:
    return TcmbClient.from_settings()


def _hata(exc: DovizError) -> HTTPException:
    if isinstance(exc, TcmbHatasi):
        return HTTPException(502, str(exc))
    if isinstance(exc, (KurBulunamadi, FirmaKuruNotFound)):
        return HTTPException(404, str(exc))
    return HTTPException(422, str(exc))


@router.get("/kurlar", response_model=KurListesiOut)
async def kurlar(
    tarih: date,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
    tcmb: TcmbClient = Depends(get_tcmb),
) -> KurListesiOut:
    try:
        gercek, kayitlar = await service.kurlar_getir(session, tarih, tcmb=tcmb)
    except DovizError as exc:
        raise _hata(exc)
    return KurListesiOut(
        istenen_tarih=tarih,
        gercek_tarih=gercek,
        kurlar=[DovizKuruOut.model_validate(k) for k in kayitlar],
    )


@router.get("/kur", response_model=KurOut)
async def kur(
    tarih: date,
    para_birimi: str,
    tur: TurTipi = "doviz_satis",
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
    tcmb: TcmbClient = Depends(get_tcmb),
) -> KurOut:
    try:
        deger, kaynak, gercek = await service.kur_getir(
            session, principal.tenant_id, tarih, para_birimi, tur, tcmb=tcmb
        )
        kod = service.normalize_para_birimi(para_birimi)
    except DovizError as exc:
        raise _hata(exc)
    return KurOut(
        para_birimi=kod,
        tur=tur,
        kur=deger,
        kaynak=kaynak,
        istenen_tarih=tarih,
        gercek_tarih=gercek,
    )


@router.post("/tcmb/guncelle", response_model=TcmbGuncellemeOut)
async def tcmb_guncelle(
    tarih: date,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
    tcmb: TcmbClient = Depends(get_tcmb),
) -> TcmbGuncellemeOut:
    try:
        bulten_tarihi, sayi = await service.tcmb_guncelle(session, tarih, tcmb=tcmb)
    except DovizError as exc:
        raise _hata(exc)
    return TcmbGuncellemeOut(istenen_tarih=tarih, bulten_tarihi=bulten_tarihi, kur_sayisi=sayi)


@router.get("/firma-kurlari", response_model=list[FirmaKuruOut])
async def firma_kurlari(
    tarih: date | None = None,
    para_birimi: str | None = None,
    limit: int = Query(500, ge=1, le=500),
    offset: int = Query(0, ge=0),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> list[FirmaKuru]:
    try:
        kayitlar = await service.firma_kurlari_listele(session, principal.tenant_id, tarih, para_birimi)
    except DovizError as exc:
        raise _hata(exc)
    kayitlar.sort(key=lambda k: (-k.tarih.toordinal(), k.para_birimi, k.id))
    return kayitlar[offset : offset + limit]


@router.post("/firma-kurlari", response_model=FirmaKuruOut, status_code=201)
async def firma_kuru_ekle(
    body: FirmaKuruCreate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> FirmaKuru:
    try:
        return await service.firma_kuru_olustur(
            session, principal.tenant_id, body.tarih, body.para_birimi, body.kur, body.aciklama
        )
    except DovizError as exc:
        raise _hata(exc)
    except IntegrityError:
        raise HTTPException(409, "Bu tarih ve para birimi için firma kuru zaten var")


@router.get("/firma-kurlari/{kur_id}", response_model=FirmaKuruOut)
async def firma_kuru_detay(
    kur_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> FirmaKuru:
    try:
        return await service.firma_kuru_getir(session, principal.tenant_id, kur_id)
    except DovizError as exc:
        raise _hata(exc)


@router.patch("/firma-kurlari/{kur_id}", response_model=FirmaKuruOut)
async def firma_kuru_guncelle(
    kur_id: uuid.UUID,
    body: FirmaKuruUpdate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> FirmaKuru:
    try:
        kayit = await service.firma_kuru_getir(session, principal.tenant_id, kur_id)
        return await service.firma_kuru_guncelle(
            session, kayit, body.model_dump(exclude_unset=True)
        )
    except DovizError as exc:
        raise _hata(exc)
    except IntegrityError:
        raise HTTPException(409, "Bu tarih ve para birimi için firma kuru zaten var")


@router.delete("/firma-kurlari/{kur_id}", status_code=204)
async def firma_kuru_sil(
    kur_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> Response:
    try:
        kayit = await service.firma_kuru_getir(session, principal.tenant_id, kur_id)
        await service.firma_kuru_sil(session, kayit)
    except DovizError as exc:
        raise _hata(exc)
    return Response(status_code=204)
