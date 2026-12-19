from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import yazma
from app.core.deps import Principal, get_principal, get_tenant_session
from app.modules.muhasebe import kur_farki, service
from app.modules.muhasebe.models import KAYNAK_TIPLERI, MuhasebeAyar, MuhasebeHesap, YevmiyeFis
from app.modules.muhasebe.schemas import (
    AyarOut,
    AyarUpdate,
    BaslatOut,
    FisCreate,
    FisKalemOut,
    FisOut,
    HesapCreate,
    HesapOut,
    GerceklesenKesimIn,
    GerceklesenKesimOut,
    GerceklesenOut,
    GerceklesenSatirOut,
    HesapUpdate,
    KesimSatirOut,
    KilitIn,
    KurDegerlemeIn,
    KurDegerlemeOut,
    KurDegerlemeSatirOut,
    TersIn,
)

router = APIRouter(prefix="/api/muhasebe", tags=["muhasebe"], dependencies=[yazma("muhasebe")])

_ERRORS = (service.NotFoundError, service.StateError, ValueError)


def _http(exc: Exception) -> HTTPException:
    if isinstance(exc, service.NotFoundError):
        return HTTPException(404, str(exc))
    if isinstance(exc, service.StateError):
        return HTTPException(409, str(exc))
    return HTTPException(422, str(exc))


def _fis_out(fis: YevmiyeFis) -> FisOut:
    return FisOut(
        id=fis.id,
        yil=fis.yil,
        fis_no=fis.fis_no,
        tarih=fis.tarih,
        aciklama=fis.aciklama,
        kaynak_tip=fis.kaynak_tip,
        kaynak_id=fis.kaynak_id,
        ters_fis_id=fis.ters_fis_id,
        durum=fis.durum,
        created_at=fis.created_at,
        kalemler=[
            FisKalemOut(
                sira=kalem.sira,
                hesap_kod=kalem.hesap.kod,
                hesap_ad=kalem.hesap.ad,
                borc=kalem.borc,
                alacak=kalem.alacak,
                aciklama=kalem.aciklama,
            )
            for kalem in fis.kalemler
        ],
    )


def _degerleme_out(onizleme: kur_farki.DegerlemeOnizleme, fis: YevmiyeFis | None) -> KurDegerlemeOut:
    return KurDegerlemeOut(
        tarih=onizleme.tarih,
        satirlar=[KurDegerlemeSatirOut.model_validate(s, from_attributes=True) for s in onizleme.satirlar],
        eksik_kurlar=onizleme.eksik_kurlar,
        eksik_maliyet=onizleme.eksik_maliyet,
        toplam_fark=onizleme.toplam_fark,
        fis=_fis_out(fis) if fis is not None else None,
    )


def _gerceklesen_out(rapor: kur_farki.GerceklesenRapor) -> GerceklesenOut:
    return GerceklesenOut(
        baslangic=rapor.baslangic,
        bitis=rapor.bitis,
        satirlar=[GerceklesenSatirOut.model_validate(s, from_attributes=True) for s in rapor.satirlar],
        toplam_fark=rapor.toplam_fark,
        eksik=rapor.eksik,
        notlar=list(kur_farki.RAPOR_NOTLARI),
    )


def _ayar_out(ayar: MuhasebeAyar) -> AyarOut:
    return AyarOut.model_validate(ayar)


@router.post("/baslat", response_model=BaslatOut)
async def baslat(
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> BaslatOut:
    hesap_sayisi, ayar_olusturuldu = await service.baslat(session, principal.tenant_id)
    return BaslatOut(hesap_sayisi=hesap_sayisi, ayar_olusturuldu=ayar_olusturuldu)


@router.get("/hesaplar", response_model=list[HesapOut])
async def list_hesaplar(
    aktif: bool | None = None,
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
    principal: Principal = Depends(get_principal),
) -> list[MuhasebeHesap]:
    return await service.hesap_listele(session, principal.tenant_id, aktif)


@router.post("/hesaplar", response_model=HesapOut, status_code=201)
async def create_hesap(
    body: HesapCreate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> MuhasebeHesap:
    try:
        return await service.hesap_ekle(session, principal.tenant_id, body)
    except _ERRORS as exc:
        raise _http(exc)


@router.patch("/hesaplar/{kod}", response_model=HesapOut)
async def update_hesap(
    kod: str,
    body: HesapUpdate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> MuhasebeHesap:
    try:
        return await service.hesap_guncelle(session, principal.tenant_id, kod, body)
    except _ERRORS as exc:
        raise _http(exc)


@router.get("/ayarlar", response_model=AyarOut)
async def get_ayarlar(
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> AyarOut:
    ayar = await service.ayar_getir(session, principal.tenant_id)
    if ayar is None:
        raise HTTPException(404, "Muhasebe başlatılmamış")
    return _ayar_out(ayar)


@router.put("/ayarlar", response_model=AyarOut)
async def update_ayarlar(
    body: AyarUpdate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> AyarOut:
    try:
        return _ayar_out(await service.ayar_guncelle(session, principal.tenant_id, body))
    except _ERRORS as exc:
        raise _http(exc)


@router.put("/kilit", response_model=AyarOut)
async def update_kilit(
    body: KilitIn,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> AyarOut:
    try:
        return _ayar_out(await service.kilit_guncelle(session, principal.tenant_id, body.tarih))
    except _ERRORS as exc:
        raise _http(exc)


@router.post("/fisler", response_model=FisOut, status_code=201)
async def create_fis(
    body: FisCreate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> FisOut:
    try:
        fis = await service.fis_olustur(
            session,
            principal.tenant_id,
            body.tarih,
            body.aciklama,
            body.kalemler,
            "manuel",
        )
    except _ERRORS as exc:
        raise _http(exc)
    return _fis_out(fis)


@router.get("/fisler", response_model=list[FisOut])
async def list_fisler(
    tarih_bas: date | None = None,
    tarih_bit: date | None = None,
    kaynak_tip: str | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> list[FisOut]:
    if kaynak_tip is not None and kaynak_tip not in KAYNAK_TIPLERI:
        raise HTTPException(422, f"Geçersiz kaynak tipi: {kaynak_tip}")
    fisler = await service.fis_listele(
        session, principal.tenant_id, tarih_bas, tarih_bit, kaynak_tip, limit, offset
    )
    return [_fis_out(fis) for fis in fisler]


@router.get("/fisler/{fis_id}", response_model=FisOut)
async def get_fis(
    fis_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> FisOut:
    try:
        return _fis_out(await service.fis_getir(session, principal.tenant_id, fis_id))
    except _ERRORS as exc:
        raise _http(exc)


@router.post("/fisler/{fis_id}/ters", response_model=FisOut, status_code=201)
async def ters_fis(
    fis_id: uuid.UUID,
    body: TersIn | None = None,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> FisOut:
    try:
        fis = await service.fis_ters_cevir(
            session, principal.tenant_id, fis_id, body.tarih if body else None
        )
    except _ERRORS as exc:
        raise _http(exc)
    return _fis_out(fis)


@router.get("/kur-farki/degerleme", response_model=KurDegerlemeOut)
async def kur_degerleme_onizle(
    tarih: date,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> KurDegerlemeOut:
    if await kur_farki.degerleme_yapildi(session, principal.tenant_id, tarih):
        raise HTTPException(409, f"{tarih} tarihi için kur değerlemesi zaten yapılmış")
    onizleme = await kur_farki.degerleme_onizle(session, principal.tenant_id, tarih)
    return _degerleme_out(onizleme, None)


@router.post("/kur-farki/degerleme", response_model=KurDegerlemeOut, status_code=201)
async def kur_degerleme_kaydet(
    body: KurDegerlemeIn,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> KurDegerlemeOut:
    try:
        fis, onizleme = await kur_farki.degerleme_kaydet(session, principal.tenant_id, body.tarih)
    except _ERRORS as exc:
        raise _http(exc)
    return _degerleme_out(onizleme, fis)


@router.get("/kur-farki/gerceklesen", response_model=GerceklesenOut)
async def kur_gerceklesen_rapor(
    baslangic: date,
    bitis: date,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> GerceklesenOut:
    if bitis < baslangic:
        raise HTTPException(422, "bitiş başlangıçtan önce olamaz")
    rapor = await kur_farki.gerceklesen_rapor(session, principal.tenant_id, baslangic, bitis)
    return _gerceklesen_out(rapor)


@router.get("/kur-farki/gerceklesen/kesim", response_model=GerceklesenKesimOut)
async def kur_gerceklesen_kesim_onizle(
    bitis: date,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> GerceklesenKesimOut:
    satirlar, eksik = await kur_farki.gerceklesen_kesim_onizle(session, principal.tenant_id, bitis)
    if eksik:
        raise HTTPException(422, f"Maliyet hesaplanamadı (fatura yok): {', '.join(eksik)}")
    return GerceklesenKesimOut(
        bitis=bitis,
        satirlar=[KesimSatirOut.model_validate(s, from_attributes=True) for s in satirlar],
    )


@router.post("/kur-farki/gerceklesen/kesim", response_model=GerceklesenKesimOut, status_code=201)
async def kur_gerceklesen_kesim_kaydet(
    body: GerceklesenKesimIn,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> GerceklesenKesimOut:
    try:
        fis, satirlar = await kur_farki.gerceklesen_kesim_kaydet(session, principal.tenant_id, body.bitis)
    except _ERRORS as exc:
        raise _http(exc)
    return GerceklesenKesimOut(
        bitis=body.bitis,
        satirlar=[KesimSatirOut.model_validate(s, from_attributes=True) for s in satirlar],
        fis=_fis_out(fis) if fis is not None else None,
    )
