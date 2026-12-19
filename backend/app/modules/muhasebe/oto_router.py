from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import yazma
from app.core.deps import Principal, get_principal, get_tenant_session
from app.modules.fatura import service as fatura_service
from app.modules.muhasebe import oto, service
from app.modules.muhasebe.models import YevmiyeFis
from app.modules.muhasebe.router import _fis_out
from app.modules.muhasebe.schemas import FisOut
from app.modules.stok import maliyet as stok_maliyet

router = APIRouter(prefix="/api/muhasebe", tags=["muhasebe"], dependencies=[yazma("muhasebe")])

MALIYETSIZ_NEDEN = "Alış maliyeti kaydı yok veya açılış stoğundan çıkış; maliyet 0 kabul edildi"


class StokMaliyetOut(BaseModel):
    urun_id: uuid.UUID
    kod: str
    ad: str
    birim: str
    miktar: Decimal
    ortalama_maliyet: Decimal | None
    stok_degeri: Decimal


class MaliyetsizCikisOut(BaseModel):
    fatura_id: uuid.UUID
    no: str | None
    tarih: date
    urun_id: uuid.UUID
    urun_kod: str
    urun_ad: str
    miktar: Decimal
    maliyetsiz_miktar: Decimal
    neden: str


class MuhasebelestirilmemisOut(BaseModel):
    fatura_id: uuid.UUID
    no: str | None
    tarih: date
    tip: str
    cari_id: uuid.UUID
    cari_unvan: str
    genel_toplam: Decimal
    neden: str


def _http(exc: Exception) -> HTTPException:
    if isinstance(exc, (service.NotFoundError, fatura_service.NotFoundError)):
        return HTTPException(404, str(exc))
    if isinstance(exc, service.StateError):
        return HTTPException(409, str(exc))
    return HTTPException(422, str(exc))


@router.get("/muhasebelestirilmemis", response_model=list[MuhasebelestirilmemisOut])
async def list_muhasebelestirilmemis(
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> list[MuhasebelestirilmemisOut]:
    if await service.ayar_getir(session, principal.tenant_id) is None:
        raise HTTPException(404, "Muhasebe başlatılmamış")
    rows = await oto.muhasebelestirilmemis(session, principal.tenant_id)
    return [
        MuhasebelestirilmemisOut(
            fatura_id=fatura.id,
            no=fatura.no,
            tarih=fatura.tarih,
            tip=fatura.tip,
            cari_id=fatura.cari_id,
            cari_unvan=unvan,
            genel_toplam=fatura.genel_toplam,
            neden=neden,
        )
        for fatura, unvan, neden in rows
    ]


@router.post("/fatura/{fatura_id}/muhasebelestir", response_model=FisOut)
async def muhasebelestir_fatura(
    fatura_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> FisOut:
    try:
        fatura = await fatura_service.load(session, fatura_id, lock=True)
        if fatura.tenant_id != principal.tenant_id:
            raise fatura_service.NotFoundError("Fatura bulunamadı")
        fis: YevmiyeFis = await oto.fatura_muhasebelestir(session, principal.tenant_id, fatura)
    except (service.NotFoundError, service.StateError, fatura_service.NotFoundError, ValueError) as exc:
        raise _http(exc)
    return _fis_out(fis)


@router.get("/stok-maliyet", response_model=list[StokMaliyetOut])
async def list_stok_maliyet(
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> list[StokMaliyetOut]:
    satirlar = await stok_maliyet.stok_maliyet_raporu(session, principal.tenant_id)
    return [
        StokMaliyetOut(
            urun_id=satir.urun.id,
            kod=satir.urun.kod,
            ad=satir.urun.ad,
            birim=satir.urun.birim,
            miktar=satir.miktar,
            ortalama_maliyet=satir.ortalama_maliyet,
            stok_degeri=satir.stok_degeri,
        )
        for satir in satirlar
    ]


@router.get("/maliyetsiz-cikis", response_model=list[MaliyetsizCikisOut])
async def list_maliyetsiz_cikis(
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> list[MaliyetsizCikisOut]:
    cikislar = await stok_maliyet.maliyetsiz_cikislar(session, principal.tenant_id)
    return [
        MaliyetsizCikisOut(
            fatura_id=cikis.fatura.id,
            no=cikis.fatura.no,
            tarih=cikis.tarih,
            urun_id=cikis.urun.id,
            urun_kod=cikis.urun.kod,
            urun_ad=cikis.urun.ad,
            miktar=cikis.miktar,
            maliyetsiz_miktar=cikis.maliyetsiz_miktar,
            neden=MALIYETSIZ_NEDEN,
        )
        for cikis in cikislar
    ]
