from __future__ import annotations

import json
from datetime import date, datetime, time, timezone
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import yazma
from app.core.deps import Principal, get_principal, get_tenant_session
from app.modules.goc import service
from app.modules.goc.mapping import OTOMATIK, PROFILLER
from app.modules.goc.parsing import MAX_BYTES, DosyaHatasi, HamTablo, oku
from app.modules.goc.schemas import OnizlemeOut, ProfilOut, Strateji, UygulaOut

router = APIRouter(prefix="/api/goc", tags=["goc"], dependencies=[yazma("goc")])

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
TurAd = Literal["cari", "stok", "acilis-bakiye"]


async def _yukle(dosya: UploadFile) -> HamTablo:
    data = await dosya.read(MAX_BYTES + 1)
    try:
        return oku(dosya.filename or "", data)
    except DosyaHatasi as e:
        raise HTTPException(e.status, e.mesaj)


def _secenek(
    profil: str, esleme: str | None, kararlar: str | None
) -> tuple[str, dict[int, str | None] | None, dict[int, Strateji]]:
    if profil != OTOMATIK and profil not in PROFILLER:
        raise HTTPException(422, f"Bilinmeyen profil: {profil}")
    try:
        esle: dict[int, str | None] | None = None
        if esleme:
            ham_esle = json.loads(esleme)
            if not isinstance(ham_esle, dict):
                raise ValueError
            esle = {int(k): (None if v is None else str(v)) for k, v in ham_esle.items()}
        karar: dict[int, Strateji] = {}
        if kararlar:
            ham_karar = json.loads(kararlar)
            if not isinstance(ham_karar, dict):
                raise ValueError
            karar = {int(k): Strateji(v) for k, v in ham_karar.items()}
    except (ValueError, TypeError):
        raise HTTPException(422, "esleme veya kararlar geçersiz biçimde (JSON nesnesi bekleniyor)")
    return profil, esle, karar


@router.get("/profiller", response_model=list[ProfilOut])
async def profiller() -> list[ProfilOut]:
    return service.profil_listesi()


@router.get("/sablon/{tur}")
async def sablon(tur: TurAd, format: Literal["xlsx"] = Query("xlsx")) -> Response:
    return Response(
        service.sablon_xlsx(tur),
        media_type=XLSX_MIME,
        headers={"Content-Disposition": f'attachment; filename="goc-{tur}-sablon.xlsx"'},
    )


@router.post("/onizleme/{tur}", response_model=OnizlemeOut)
async def onizleme(
    tur: TurAd,
    dosya: UploadFile = File(...),
    strateji: Strateji = Query(Strateji.atla),
    profil: str = Query(OTOMATIK),
    esleme: str | None = Query(None),
    kararlar: str | None = Query(None),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> OnizlemeOut:
    ham = await _yukle(dosya)
    pr, esle, karar = _secenek(profil, esleme, kararlar)
    try:
        hazir = await service.hazirla(session, principal.tenant_id, tur, ham, strateji, pr, esle, karar)
    except DosyaHatasi as e:
        raise HTTPException(e.status, e.mesaj)
    return service.onizleme(hazir)


@router.post("/uygula/{tur}", response_model=UygulaOut)
async def uygula(
    tur: TurAd,
    dosya: UploadFile = File(...),
    strateji: Strateji = Query(Strateji.atla),
    atla_hatalilari: bool = Query(False),
    tarih: date | None = Query(None),
    beklenen_bakiye: Decimal | None = Query(None),
    profil: str = Query(OTOMATIK),
    esleme: str | None = Query(None),
    kararlar: str | None = Query(None),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> UygulaOut:
    ham = await _yukle(dosya)
    pr, esle, karar = _secenek(profil, esleme, kararlar)
    try:
        hazir = await service.hazirla(session, principal.tenant_id, tur, ham, strateji, pr, esle, karar)
    except DosyaHatasi as e:
        raise HTTPException(e.status, e.mesaj)
    dt = datetime.combine(tarih, time.min, tzinfo=timezone.utc) if tarih else None
    try:
        return await service.uygula(session, principal.tenant_id, hazir, atla_hatalilari, dt, beklenen_bakiye)
    except service.UygulamaHatasi as e:
        raise HTTPException(422, {"mesaj": e.mesaj, **e.detay})
