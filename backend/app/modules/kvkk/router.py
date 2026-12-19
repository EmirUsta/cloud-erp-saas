from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import yalniz_roller
from app.core.deps import Principal, get_principal, get_tenant_session
from app.core.ratelimit import enforce
from app.core.roller import YONETICI
from app.modules.denetim.kimlik import firma_olayi_yaz, olay_adi_ayarla
from app.modules.kvkk import service
from app.modules.kvkk.schemas import (
    AnonimlestirIstek,
    AnonimlestirOut,
    AydinlatmaIstek,
    AydinlatmaOut,
    EnvanterSatir,
    KisiSorguOut,
    KvkkIslemOut,
)
from app.modules.kvkk.sabitler import ENVANTER
from app.modules.rapor.export import XLSX_MIME, build_xlsx

router = APIRouter(prefix="/api/kvkk", tags=["kvkk"], dependencies=[yalniz_roller(YONETICI)])

PAROLA_DENEME_LIMITI = 10
SORGU_OLAYI = "kvkk_sorgu"
ANONIM_OLAYI = "kvkk_anonim"


def _anahtar(tckn: str | None, email: str | None) -> service.SorguAnahtari:
    if (tckn is None) == (email is None):
        raise HTTPException(422, "Yalnızca tckn veya email alanlarından biri verilmelidir")
    if tckn is not None:
        if len(tckn) != 11 or not tckn.isdigit() or tckn[0] == "0":
            raise HTTPException(422, "TCKN 11 haneli ve 0 ile başlamayan bir sayı olmalıdır")
        return service.SorguAnahtari(tckn=tckn)
    assert email is not None
    if "@" not in email or len(email) > 255:
        raise HTTPException(422, "Geçerli bir e-posta adresi girin")
    return service.SorguAnahtari(email=email.strip())


class KisiAnahtarIstek(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    tckn: str | None = Field(default=None, max_length=11)
    email: str | None = Field(default=None, max_length=255)


class KisiIndirIstek(KisiAnahtarIstek):
    bicim: Literal["json", "xlsx"] = "json"


async def _sorgu(
    request: Request,
    principal: Principal,
    session: AsyncSession,
    anahtar_istek: KisiAnahtarIstek,
) -> KisiSorguOut:
    anahtar = _anahtar(anahtar_istek.tckn, anahtar_istek.email)
    sonuc = await service.kisi_sorgu(session, principal.tenant_id, anahtar)
    await firma_olayi_yaz(request, principal.tenant_id, SORGU_OLAYI, kullanici_id=principal.user_id)
    return sonuc


@router.post("/kisi/sorgu", response_model=KisiSorguOut)
async def kisi_sorgu(
    body: KisiAnahtarIstek,
    request: Request,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> KisiSorguOut:
    return await _sorgu(request, principal, session, body)


@router.post("/kisi/indir")
async def kisi_indir(
    body: KisiIndirIstek,
    request: Request,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> Response:
    sonuc = await _sorgu(request, principal, session, body)
    dosya_adi = f"kvkk-sorgu-{uuid.uuid4().hex[:8]}"
    if body.bicim == "json":
        return Response(
            content=sonuc.model_dump_json(indent=2).encode("utf-8"),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{dosya_adi}.json"'},
        )
    icerik = build_xlsx(
        "KVKK Sorgu",
        ["Bölüm", "Kayıt no", "Tarih", "Ad / ünvan / no", "Tür / durum", "Tutar", "Ayrıntı"],
        service.sorgu_satirlari(sonuc),
        preamble=[
            ("Sorgu türü", sonuc.sorgu_turu),
            ("Sorgu değeri", sonuc.sorgu_degeri_maske),
            ("Üretilme", sonuc.uretilme.isoformat()),
        ],
    )
    return Response(
        content=icerik,
        media_type=XLSX_MIME,
        headers={"Content-Disposition": f'attachment; filename="{dosya_adi}.xlsx"'},
    )


@router.post("/cari/{cari_id}/anonimlestir", response_model=AnonimlestirOut)
async def cari_anonimlestir(
    cari_id: uuid.UUID,
    body: AnonimlestirIstek,
    request: Request,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> AnonimlestirOut:
    olay_adi_ayarla(request, ANONIM_OLAYI)
    await enforce(request, "kvkk_parola", PAROLA_DENEME_LIMITI, subject=str(principal.user_id))
    try:
        return await service.anonimlestir(
            session,
            tenant_id=principal.tenant_id,
            kullanici_id=principal.user_id,
            cari_id=cari_id,
            parola=body.parola,
        )
    except service.ParolaHatasi:
        raise HTTPException(403, "Parola doğrulanamadı")
    except service.NotFoundError as exc:
        raise HTTPException(404, str(exc))


@router.get("/islemler", response_model=list[KvkkIslemOut])
async def islemler(
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
    principal: Principal = Depends(get_principal),
) -> list[KvkkIslemOut]:
    return await service.islemleri_listele(session, principal.tenant_id)


@router.get("/aydinlatma", response_model=AydinlatmaOut)
async def aydinlatma_getir(
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> AydinlatmaOut:
    return await service.aydinlatma_getir(session, principal.tenant_id)


@router.put("/aydinlatma", response_model=AydinlatmaOut)
async def aydinlatma_kaydet(
    body: AydinlatmaIstek,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> AydinlatmaOut:
    return await service.aydinlatma_kaydet(session, principal.tenant_id, principal.user_id, body.metin)


@router.get("/envanter", response_model=list[EnvanterSatir])
async def envanter() -> list[EnvanterSatir]:
    return [EnvanterSatir(**satir) for satir in ENVANTER]
