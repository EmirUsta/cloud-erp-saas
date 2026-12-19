from __future__ import annotations

import uuid
from datetime import date, datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import yalniz_roller
from app.core.deps import Principal, get_principal, get_tenant_session
from app.core.roller import YONETICI
from app.modules.denetim import service
from app.modules.denetim.schemas import DenetimFiltre, DenetimListe, DenetimSatir
from app.modules.rapor.export import XLSX_MIME, build_xlsx

router = APIRouter(
    prefix="/api/denetim",
    tags=["denetim"],
    dependencies=[yalniz_roller(YONETICI)],
)

TR_SAATI = ZoneInfo("Europe/Istanbul")
XLSX_BASLIKLAR = [
    "Zaman",
    "Kullanici ID",
    "Musavir ID",
    "Kimlik Turu",
    "Olay",
    "IP",
    "Yontem",
    "Yol",
    "Durum",
    "Sure (ms)",
    "User-Agent",
    "Istek ID",
]


def _filtre(
    baslangic: date | None,
    bitis: date | None,
    kullanici_id: uuid.UUID | None,
    yol: str | None,
    olay: str | None,
    yalnizca_hatalar: bool,
) -> DenetimFiltre:
    return DenetimFiltre(
        baslangic=baslangic,
        bitis=bitis,
        kullanici_id=kullanici_id,
        yol=yol or None,
        olay=olay or None,
        yalnizca_hatalar=yalnizca_hatalar,
    )


def _satir(kayit: object) -> DenetimSatir:
    satir = DenetimSatir.model_validate(kayit, from_attributes=True)
    return satir.model_copy(
        update={"zaman_metin": satir.zaman.astimezone(TR_SAATI).strftime("%d.%m.%Y %H:%M:%S")}
    )


@router.get("", response_model=DenetimListe)
async def listele(
    baslangic: date | None = None,
    bitis: date | None = None,
    kullanici_id: uuid.UUID | None = None,
    yol: str | None = Query(default=None, max_length=512),
    olay: str | None = Query(default=None, max_length=32),
    yalnizca_hatalar: bool = False,
    sayfa: int = Query(default=1, ge=1, le=100_000),
    boyut: int = Query(default=service.SAYFA_BOYUTU_VARSAYILAN, ge=1, le=service.SAYFA_BOYUTU_MAX),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
    principal: Principal = Depends(get_principal),
) -> DenetimListe:
    filtre = _filtre(baslangic, bitis, kullanici_id, yol, olay, yalnizca_hatalar)
    satirlar, toplam = await service.listele(session, principal.tenant_id, filtre, sayfa, boyut)
    return DenetimListe(
        items=[_satir(s) for s in satirlar],
        toplam=toplam,
        sayfa=sayfa,
        boyut=boyut,
    )


@router.get("/xlsx")
async def xlsx_indir(
    baslangic: date | None = None,
    bitis: date | None = None,
    kullanici_id: uuid.UUID | None = None,
    yol: str | None = Query(default=None, max_length=512),
    olay: str | None = Query(default=None, max_length=32),
    yalnizca_hatalar: bool = False,
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
    principal: Principal = Depends(get_principal),
) -> Response:
    filtre = _filtre(baslangic, bitis, kullanici_id, yol, olay, yalnizca_hatalar)
    satirlar = await service.disa_aktar_satirlari(session, principal.tenant_id, filtre)
    dosya_adi = f"denetim-{datetime.now(TR_SAATI).strftime('%Y%m%d-%H%M%S')}.xlsx"
    return Response(
        build_xlsx("Denetim", XLSX_BASLIKLAR, satirlar),
        media_type=XLSX_MIME,
        headers={"Content-Disposition": f'attachment; filename="{dosya_adi}"'},
    )
