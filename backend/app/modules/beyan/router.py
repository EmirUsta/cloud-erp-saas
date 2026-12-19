from __future__ import annotations

from decimal import Decimal
from enum import Enum

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import yazma
from app.core.deps import get_tenant_session
from app.modules.beyan import export, service
from app.modules.beyan.schemas import KdvBeyanOzeti, MuhtasarOzeti
from app.modules.rapor.export import PDF_MIME, XLSX_MIME

router = APIRouter(prefix="/api/beyan", tags=["beyan"], dependencies=[yazma("yalniz_okuma")])


class Format(str, Enum):
    json = "json"
    xlsx = "xlsx"
    pdf = "pdf"


@router.get("/kdv", response_model=KdvBeyanOzeti)
async def kdv_beyan(
    yil: int = Query(..., ge=2000, le=2100),
    ay: int = Query(..., ge=1, le=12),
    onceki_devreden: Decimal = Query(Decimal("0"), ge=0),
    format: Format = Format.json,
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
):
    o = await service.kdv_beyan(session, yil, ay, onceki_devreden)
    if format is Format.json:
        return o
    name = f"kdv-beyan-hazirlik-{yil}-{ay:02d}"
    if format is Format.xlsx:
        return Response(
            export.build_beyan_xlsx(o),
            media_type=XLSX_MIME,
            headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'},
        )
    return Response(
        export.build_beyan_pdf(o),
        media_type=PDF_MIME,
        headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'},
    )


@router.get("/muhtasar", response_model=MuhtasarOzeti)
async def muhtasar_beyan(
    yil: int = Query(..., ge=2000, le=2100),
    ay: int = Query(..., ge=1, le=12),
    format: Format = Format.json,
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
):
    o = await service.muhtasar(session, yil, ay)
    if format is Format.json:
        return o
    name = f"muhtasar-hazirlik-{yil}-{ay:02d}"
    if format is Format.xlsx:
        return Response(
            export.build_muhtasar_xlsx(o),
            media_type=XLSX_MIME,
            headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'},
        )
    return Response(
        export.build_muhtasar_pdf(o),
        media_type=PDF_MIME,
        headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'},
    )
