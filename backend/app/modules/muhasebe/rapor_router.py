from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Any, Sequence

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import yazma
from app.core.deps import Principal, get_principal, get_tenant_session
from app.modules.muhasebe import rapor as servis
from app.modules.muhasebe.service import NotFoundError
from app.modules.rapor.export import PDF_MIME, XLSX_MIME, build_pdf, build_xlsx

router = APIRouter(prefix="/api/muhasebe", tags=["muhasebe-rapor"], dependencies=[yazma("yalniz_okuma")])


class MizanFormat(str, Enum):
    json = "json"
    xlsx = "xlsx"
    pdf = "pdf"


class XlsxFormat(str, Enum):
    json = "json"
    xlsx = "xlsx"


def _aralik(baslangic: date | None, bitis: date | None) -> None:
    if baslangic is not None and bitis is not None and bitis < baslangic:
        raise HTTPException(422, "bitiş başlangıçtan önce olamaz")


def _tr_tarih(d: date | None) -> str:
    return d.strftime("%d.%m.%Y") if d is not None else "-"


def _dosya(
    fmt: str,
    ad: str,
    baslik: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    preamble: Sequence[tuple[str, Any]] = (),
    footer: Sequence[Any] | None = None,
) -> Response:
    if fmt == "xlsx":
        return Response(
            build_xlsx(baslik, headers, rows, preamble, footer),
            media_type=XLSX_MIME,
            headers={"Content-Disposition": f'attachment; filename="{ad}.xlsx"'},
        )
    return Response(
        build_pdf(baslik, headers, rows, preamble, footer),
        media_type=PDF_MIME,
        headers={"Content-Disposition": f'attachment; filename="{ad}.pdf"'},
    )


@router.get("/mizan", response_model=servis.MizanRapor)
async def mizan(
    baslangic: date | None = None,
    bitis: date | None = None,
    tum: bool = False,
    format: MizanFormat = MizanFormat.json,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
):
    _aralik(baslangic, bitis)
    sonuc = await servis.mizan(session, principal.tenant_id, baslangic, bitis, tum)
    if format == MizanFormat.json:
        return sonuc
    t = sonuc.toplam
    rows = [
        [
            s.hesap_kod,
            s.hesap_ad,
            s.acilis_borc,
            s.acilis_alacak,
            s.donem_borc,
            s.donem_alacak,
            s.kapanis_borc,
            s.kapanis_alacak,
        ]
        for s in sonuc.satirlar
    ]
    footer = [
        "Genel Toplam",
        "",
        t.acilis_borc,
        t.acilis_alacak,
        t.donem_borc,
        t.donem_alacak,
        t.kapanis_borc,
        t.kapanis_alacak,
    ]
    preamble = [
        ("Başlangıç", _tr_tarih(baslangic)),
        ("Bitiş", _tr_tarih(bitis)),
        ("Dengeli", "Evet" if sonuc.dengeli else "Hayır"),
    ]
    headers = [
        "Hesap Kodu",
        "Hesap Adı",
        "Açılış Borç",
        "Açılış Alacak",
        "Dönem Borç",
        "Dönem Alacak",
        "Kapanış Borç",
        "Kapanış Alacak",
    ]
    return _dosya(format.value, "mizan", "Mizan", headers, rows, preamble, footer)


@router.get("/defter-kebir/{hesap_kod}", response_model=servis.DefterKebir)
async def defter_kebir(
    hesap_kod: str,
    baslangic: date | None = None,
    bitis: date | None = None,
    format: XlsxFormat = XlsxFormat.json,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
):
    _aralik(baslangic, bitis)
    try:
        sonuc = await servis.defter_kebir(session, principal.tenant_id, hesap_kod, baslangic, bitis)
    except NotFoundError:
        raise HTTPException(404, "Hesap bulunamadı")
    if format == XlsxFormat.json:
        return sonuc
    rows = [
        [
            _tr_tarih(s.tarih),
            f"{s.yil}/{s.fis_no}",
            s.aciklama or "",
            s.kaynak_tip,
            s.borc,
            s.alacak,
            s.bakiye,
            s.bakiye_yonu,
        ]
        for s in sonuc.satirlar
    ]
    footer = [
        "Dönem Toplamı / Kapanış",
        "",
        "",
        "",
        sonuc.toplam_borc,
        sonuc.toplam_alacak,
        sonuc.kapanis_bakiyesi,
        sonuc.kapanis_yonu,
    ]
    preamble = [
        ("Hesap Kodu", sonuc.hesap_kod),
        ("Hesap Adı", sonuc.hesap_ad),
        ("Bakiye Formülü", sonuc.bakiye_formulu),
        ("Başlangıç", _tr_tarih(baslangic)),
        ("Bitiş", _tr_tarih(bitis)),
        ("Açılış Bakiyesi", sonuc.acilis_bakiyesi),
        ("Açılış Yönü", sonuc.acilis_yonu),
    ]
    headers = ["Tarih", "Fiş No", "Açıklama", "Kaynak", "Borç", "Alacak", "Bakiye", "Bakiye Yönü"]
    return _dosya("xlsx", f"defter-kebir-{sonuc.hesap_kod}", "Defter-i Kebir", headers, rows, preamble, footer)


@router.get("/yevmiye", response_model=servis.YevmiyeRapor)
async def yevmiye(
    baslangic: date | None = None,
    bitis: date | None = None,
    format: MizanFormat = MizanFormat.json,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
):
    _aralik(baslangic, bitis)
    sonuc = await servis.yevmiye(session, principal.tenant_id, baslangic, bitis)
    if format == MizanFormat.json:
        return sonuc
    rows = [
        [
            f"{fis.yil}/{fis.fis_no}",
            _tr_tarih(fis.tarih),
            fis.aciklama or "",
            k.hesap_kod,
            k.hesap_ad,
            k.borc,
            k.alacak,
        ]
        for fis in sonuc.fisler
        for k in fis.kalemler
    ]
    footer = ["Dönem Toplamı", "", "", "", "", sonuc.toplam_borc, sonuc.toplam_alacak]
    preamble = [
        ("Başlangıç", _tr_tarih(baslangic)),
        ("Bitiş", _tr_tarih(bitis)),
        ("Fiş Sayısı", len(sonuc.fisler)),
        ("Dengeli", "Evet" if sonuc.dengeli else "Hayır"),
    ]
    headers = ["Fiş No", "Tarih", "Açıklama", "Hesap Kodu", "Hesap Adı", "Borç", "Alacak"]
    return _dosya(format.value, "yevmiye", "Yevmiye Defteri", headers, rows, preamble, footer)


@router.get("/hesap-ozeti", response_model=servis.HesapOzeti)
async def hesap_ozeti(
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> servis.HesapOzeti:
    return await servis.hesap_ozeti(session, principal.tenant_id)
