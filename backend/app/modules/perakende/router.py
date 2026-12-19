from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Principal, get_principal, get_tenant_session
from app.core.authz import yalniz_roller
from app.core.ratelimit import client_ip
from app.core.roller import MUHASEBE, SATIS, YONETICI
from app.modules.denetim.kimlik import ISTEK_ANAHTARI, metin_temizle
from app.modules.denetim.service import KayitGirdisi
from app.modules.denetim.service import kaydet as denetim_kaydet
from app.modules.perakende import service
from app.modules.perakende.models import GunSonu, PerakendeFis
from app.modules.perakende.schemas import (
    FisDetayOut,
    FisIstek,
    FisOut,
    GunOzetiOut,
    GunSonuIstek,
    GunSonuOut,
    KdvKirilimOut,
)

router = APIRouter(prefix="/api/perakende", tags=["perakende"])

SATIS_ROLLERI = (YONETICI, SATIS)
GUN_SONU_ROLLERI = (YONETICI, MUHASEBE)


def _hata(exc: service.PerakendeError) -> HTTPException:
    return HTTPException(exc.status_code, str(exc))


async def _fiyat_override_denetimi(
    request: Request, principal: Principal, fis: PerakendeFis, override: service.FiyatOverride
) -> None:
    istek_id = request.scope.get(ISTEK_ANAHTARI)
    yol = f"/api/perakende/fis/{fis.no}?urun={override.urun_id}&liste={override.liste_fiyati}&uygulanan={override.uygulanan_fiyat}"
    await denetim_kaydet(
        KayitGirdisi(
            tenant_id=principal.tenant_id,
            kullanici_id=principal.user_id,
            kimlik_turu="kullanici",
            olay="perakende_fiyat_override",
            ip=client_ip(request),
            user_agent=metin_temizle(request.headers.get("user-agent", ""), 255),
            yontem=request.method,
            yol=metin_temizle(yol, 512),
            durum_kodu=201,
            sure_ms=0,
            istek_id=istek_id if isinstance(istek_id, uuid.UUID) else uuid.uuid4(),
        )
    )


@router.post(
    "/fis",
    response_model=FisOut,
    status_code=201,
    dependencies=[yalniz_roller(*SATIS_ROLLERI)],
)
async def fis_olustur(
    body: FisIstek,
    request: Request,
    response: Response,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> PerakendeFis:
    if YONETICI not in principal.roles and any(satir.birim_fiyat_kdv_dahil is not None for satir in body.satirlar):
        raise HTTPException(403, "Fiyat değiştirme yetkiniz yok")
    overrideler: list[service.FiyatOverride] = []
    try:
        fis, yeni = await service.fis_olustur(
            session,
            principal.tenant_id,
            principal.user_id,
            body,
            sifir_fis_izinli=YONETICI in principal.roles,
        )
        if yeni:
            overrideler = await service.fiyat_overrideleri(session, principal.tenant_id, body)
    except service.PerakendeError as exc:
        raise _hata(exc)
    for override in overrideler:
        await _fiyat_override_denetimi(request, principal, fis, override)
    if not yeni:
        response.status_code = 200
    return fis


@router.get("/fis", response_model=list[FisOut])
async def fis_listele(
    tarih_bas: date | None = None,
    tarih_bit: date | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> list[PerakendeFis]:
    return await service.fis_listele(session, principal.tenant_id, tarih_bas, tarih_bit, limit, offset)


@router.get("/fis/{fis_id}", response_model=FisDetayOut)
async def fis_getir(
    fis_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> FisDetayOut:
    try:
        fis = await service.fis_getir(session, principal.tenant_id, fis_id)
    except service.PerakendeError as exc:
        raise _hata(exc)
    out = FisDetayOut.model_validate(fis)
    out.iade_fis_id = await service.iade_fis_id(session, principal.tenant_id, fis_id)
    return out


@router.post(
    "/fis/{fis_id}/iade",
    response_model=FisOut,
    status_code=201,
    dependencies=[yalniz_roller(*SATIS_ROLLERI)],
)
async def fis_iade(
    fis_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> PerakendeFis:
    try:
        return await service.iade(session, principal.tenant_id, principal.user_id, fis_id)
    except service.PerakendeError as exc:
        raise _hata(exc)


@router.get("/gun-ozeti", response_model=GunOzetiOut)
async def gun_ozeti(
    tarih: date,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> GunOzetiOut:
    ozet = await service.gun_ozeti(session, principal.tenant_id, tarih)
    return GunOzetiOut(
        tarih=ozet.tarih,
        fis_sayisi=ozet.fis_sayisi,
        iade_sayisi=ozet.iade_sayisi,
        satis_toplam=ozet.satis_toplam,
        iade_toplam=ozet.iade_toplam,
        net_toplam=ozet.net_toplam,
        nakit=ozet.nakit,
        kart=ozet.kart,
        para_ustu=ozet.para_ustu,
        kdv_kirilim=[
            KdvKirilimOut(kdv_orani=oran, matrah=t.matrah, kdv=t.kdv, tutar_kdv_dahil=t.tutar)
            for oran, t in ozet.kdv_kirilim
        ],
    )


@router.post(
    "/gun-sonu",
    response_model=GunSonuOut,
    status_code=201,
    dependencies=[yalniz_roller(*GUN_SONU_ROLLERI)],
)
async def gun_sonu_olustur(
    body: GunSonuIstek,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> GunSonu:
    try:
        return await service.gun_sonu_olustur(session, principal.tenant_id, principal.user_id, body)
    except service.PerakendeError as exc:
        raise _hata(exc)


@router.get("/gun-sonu", response_model=list[GunSonuOut])
async def gun_sonu_listele(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> list[GunSonu]:
    return await service.gun_sonu_listele(session, principal.tenant_id, limit, offset)
