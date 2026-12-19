from __future__ import annotations

import uuid
from datetime import date
from enum import Enum

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import yazma
from app.core.deps import Principal, get_principal, get_tenant_session
from app.modules.cari.models import Cari
from app.modules.rapor import service
from app.modules.rapor.export import PDF_MIME, XLSX_MIME, build_pdf, build_xlsx
from app.modules.stok import service as stok_service
from app.modules.rapor.schemas import (
    CariBakiye,
    Ekstre,
    KasaOzeti,
    SatisOzeti,
    StokDurumu,
)

router = APIRouter(prefix="/api/rapor", tags=["rapor"], dependencies=[yazma("yalniz_okuma")])


class Format(str, Enum):
    json = "json"
    xlsx = "xlsx"
    pdf = "pdf"


class FormatXlsx(str, Enum):
    json = "json"
    xlsx = "xlsx"


def _file(fmt: str, name: str, headers, rows, title, preamble=(), footer=None) -> Response:
    if fmt == "xlsx":
        content = build_xlsx(title, headers, rows, preamble, footer)
        return Response(
            content,
            media_type=XLSX_MIME,
            headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'},
        )
    content = build_pdf(title, headers, rows, preamble, footer)
    return Response(
        content,
        media_type=PDF_MIME,
        headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'},
    )


@router.get("/cari-ekstre/{cari_id}", response_model=Ekstre)
async def cari_ekstre(
    cari_id: uuid.UUID,
    baslangic: date | None = None,
    bitis: date | None = None,
    format: Format = Format.json,
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
):
    cari = await session.get(Cari, cari_id)
    if cari is None:
        raise HTTPException(404, "Cari not found")
    e = await service.cari_ekstre(session, cari, baslangic, bitis)
    if format is Format.json:
        return e
    headers = ["Tarih", "Tip", "Açıklama"]
    if e.doviz_kolonlari:
        headers += ["Para Birimi", "Döviz Borç", "Döviz Alacak", "Kur"]
    headers += ["Borç", "Alacak", "Bakiye"]
    rows = []
    for s in e.satirlar:
        satir = [s.tarih, s.tip, s.aciklama]
        if e.doviz_kolonlari:
            satir += [s.para_birimi, s.doviz_borc, s.doviz_alacak, s.kur]
        rows.append(satir + [s.borc, s.alacak, s.bakiye])
    preamble = [
        ("Cari", e.unvan),
        ("Başlangıç", e.baslangic or ""),
        ("Bitiş", e.bitis or ""),
        ("Açılış Bakiyesi", e.acilis_bakiyesi),
    ]
    footer = ["Kapanış", "", ""]
    if e.doviz_kolonlari:
        footer += ["", "", "", ""]
    footer += [e.toplam_borc, e.toplam_alacak, e.kapanis_bakiyesi]
    return _file(format.value, f"cari-ekstre-{cari_id}", headers, rows, "Cari Ekstre", preamble, footer)


@router.get("/cari-bakiyeler", response_model=list[CariBakiye])
async def cari_bakiyeler(
    sadece_bakiyeli: bool = False,
    format: Format = Format.json,
    limit: int = Query(500, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
):
    if format is Format.json:
        return await service.cari_bakiyeler(session, sadece_bakiyeli, limit, offset)
    items = await service.cari_bakiyeler(session, sadece_bakiyeli)
    headers = ["Cari", "Borç", "Alacak", "Bakiye"]
    rows = [[i.unvan, i.borc, i.alacak, i.bakiye] for i in items]
    return _file(format.value, "cari-bakiyeler", headers, rows, "Cari Bakiyeler")


@router.get("/stok-durumu", response_model=StokDurumu)
async def stok_durumu(
    depo_id: uuid.UUID | None = None,
    format: FormatXlsx = FormatXlsx.json,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
):
    if depo_id is not None:
        try:
            await stok_service.depo_getir(session, principal.tenant_id, depo_id)
        except stok_service.DepoNotFound:
            raise HTTPException(404, "Depo not found")
    d = await service.stok_durumu(session, depo_id)
    if format is FormatXlsx.json:
        return d
    headers = ["Kod", "Ürün", "Birim", "Bakiye", "Satış Fiyatı", "Değer"]
    rows = [[s.kod, s.ad, s.birim, s.bakiye, s.satis_fiyati, s.deger] for s in d.satirlar]
    footer = ["Toplam", "", "", "", "", d.toplam_deger]
    return _file("xlsx", "stok-durumu", headers, rows, "Stok Durumu", footer=footer)


@router.get("/satis-ozeti", response_model=SatisOzeti)
async def satis_ozeti(
    baslangic: date | None = None,
    bitis: date | None = None,
    format: FormatXlsx = FormatXlsx.json,
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
):
    o = await service.satis_ozeti(session, baslangic, bitis)
    if format is FormatXlsx.json:
        return o
    headers = ["Tür", "Dönem", "Matrah", "KDV", "Toplam"]
    rows: list[list] = []
    for ad, t in (("Satış", o.satis), ("Alış", o.alis)):
        rows.extend([ad, a.donem, a.matrah, a.kdv, a.toplam] for a in t.aylik)
        rows.append([ad, "Toplam", t.matrah, t.kdv, t.toplam])
    return _file("xlsx", "satis-ozeti", headers, rows, "Satış Özeti")


@router.get("/kasa-ozeti", response_model=KasaOzeti)
async def kasa_ozeti(session: AsyncSession = Depends(get_tenant_session, scope="function")) -> KasaOzeti:
    return await service.kasa_ozeti(session)
