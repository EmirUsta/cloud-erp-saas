from __future__ import annotations

import csv
import io
import json
import shutil
import tempfile
import uuid
import zipfile
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import IO, Any

from alembic.script import ScriptDirectory
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import Base
from app.modules.identity.models import User, user_roles
from app.modules.rapor.export import FORMUL_BASLANGICLARI

ALEMBIC_DIZINI = Path(__file__).resolve().parents[3] / "alembic"
TR_SAATI = timezone(timedelta(hours=3), "TRT")
GIZLI_KOLONLAR = frozenset(
    {
        "password_hash",
        "token_version",
        "kod_hash",
        "token_hash",
        "totp_son_adim",
        "api_anahtar_son4",
        "api_anahtar_sifreli",
        "api_bilgileri_sifreli",
    }
)
GIZLI_PARCALAR = ("password", "secret", "token", "totp")
GIZLI_SONEKLER = ("_hash", "_enc", "_sifreli")
GIZLI_ONEKLER = ("api_",)
ACIK_KOLONLAR = frozenset({"totp_aktif", "dosya_hash"})
EFATURA_TABLOSU = "efatura_gonderimleri"
XML_KOLONU = "xml"
XML_DOSYA_KOLONU = "xml_dosya"
XML_KLASORU = "efatura_xml"
XLSX_DOSYASI = "tum_veri.xlsx"
CSV_KLASORU = "csv"
MANIFEST_DOSYASI = "manifest.json"
PARCA_BOYU = 1000
XLSX_SATIR_SINIRI = 1_048_575
SPOOL_ESIGI = 16 * 1024 * 1024
OKUMA_PARCASI = 1024 * 1024


@dataclass(frozen=True)
class _Kaynak:
    ad: str
    csv_kolonlari: list[str]
    sorgu: Select
    haric: list[str]
    xml: bool


def _gizli_kolon_mu(ad: str) -> bool:
    if ad in ACIK_KOLONLAR:
        return False
    return (
        ad in GIZLI_KOLONLAR
        or any(parca in ad for parca in GIZLI_PARCALAR)
        or ad.endswith(GIZLI_SONEKLER)
        or ad.startswith(GIZLI_ONEKLER)
    )


def _tenant_kaynagi(table: Any, tenant_id: uuid.UUID) -> _Kaynak:
    tum = [c.name for c in table.c]
    kolonlar = [k for k in tum if not _gizli_kolon_mu(k)]
    haric = [f"{table.name}.{k}" for k in tum if _gizli_kolon_mu(k)]
    xml = table.name == EFATURA_TABLOSU and XML_KOLONU in kolonlar
    csv_kolonlari = [k for k in kolonlar if not (xml and k == XML_KOLONU)]
    if xml:
        csv_kolonlari.append(XML_DOSYA_KOLONU)
    sorgu = (
        select(*[table.c[k] for k in kolonlar])
        .where(table.c.tenant_id == tenant_id)
        .order_by(*table.primary_key.columns)
    )
    return _Kaynak(table.name, csv_kolonlari, sorgu, haric, xml)


def _user_roles_kaynagi(tenant_id: uuid.UUID) -> _Kaynak:
    kolonlar = ["user_id", "role_id"]
    sorgu = (
        select(user_roles.c.user_id, user_roles.c.role_id)
        .join(User, User.id == user_roles.c.user_id)
        .where(User.tenant_id == tenant_id)
        .order_by(user_roles.c.user_id, user_roles.c.role_id)
    )
    return _Kaynak(user_roles.name, kolonlar, sorgu, [], False)


def kaynaklari_bul(tenant_id: uuid.UUID) -> list[_Kaynak]:
    kaynaklar = [
        _tenant_kaynagi(table, tenant_id)
        for table in Base.metadata.sorted_tables
        if "tenant_id" in table.c
    ]
    kaynaklar.append(_user_roles_kaynagi(tenant_id))
    return kaynaklar


def sema_surumu() -> str:
    return ",".join(sorted(ScriptDirectory(str(ALEMBIC_DIZINI)).get_heads()))


def _yerel(deger: datetime) -> datetime:
    return deger.astimezone(TR_SAATI) if deger.tzinfo is not None else deger


def _csv_hucre(deger: Any) -> str:
    if deger is None:
        return ""
    if isinstance(deger, bool):
        return "Evet" if deger else "Hayır"
    if isinstance(deger, Decimal):
        return f"{deger:f}".replace(".", ",")
    if isinstance(deger, datetime):
        return _yerel(deger).strftime("%d.%m.%Y %H:%M:%S")
    if isinstance(deger, date):
        return deger.strftime("%d.%m.%Y")
    if isinstance(deger, (dict, list)):
        return json.dumps(deger, ensure_ascii=False)
    metin = str(deger)
    if metin.startswith(FORMUL_BASLANGICLARI):
        return "'" + metin
    return metin


def _xlsx_hucre(ws: Any, deger: Any) -> Any:
    if isinstance(deger, datetime):
        return _yerel(deger).replace(tzinfo=None)
    if deger is None or isinstance(deger, (bool, int, float, Decimal, date, time)):
        return deger
    if isinstance(deger, (dict, list)):
        deger = json.dumps(deger, ensure_ascii=False)
    elif not isinstance(deger, str):
        deger = str(deger)
    hucre = WriteOnlyCell(ws, value=deger)
    hucre.data_type = "s"
    return hucre


def _degerler(kaynak: _Kaynak, satir: Any) -> list[Any]:
    return [
        f"{XML_KLASORU}/{satir['id']}.xml" if ad == XML_DOSYA_KOLONU else satir[ad]
        for ad in kaynak.csv_kolonlari
    ]


async def _satir_sayisi(session: AsyncSession, kaynak: _Kaynak) -> int:
    sayi = await session.scalar(select(func.count()).select_from(kaynak.sorgu.order_by(None).subquery()))
    return int(sayi or 0)


async def _tablo_yaz(
    session: AsyncSession,
    zf: zipfile.ZipFile,
    kaynak: _Kaynak,
    ws: Any,
) -> tuple[int, int]:
    tampon: IO[bytes] = tempfile.SpooledTemporaryFile(max_size=SPOOL_ESIGI)
    metin = io.TextIOWrapper(tampon, encoding="utf-8-sig", newline="")
    yazici = csv.writer(metin, delimiter=";", lineterminator="\r\n")
    yazici.writerow(kaynak.csv_kolonlari)
    if ws is not None:
        ws.append([_xlsx_hucre(ws, ad) for ad in kaynak.csv_kolonlari])
    satir_sayisi = 0
    xml_sayisi = 0
    sonuc = await session.stream(kaynak.sorgu)
    async for parca in sonuc.partitions(PARCA_BOYU):
        for satir in parca:
            m = satir._mapping
            degerler = _degerler(kaynak, m)
            yazici.writerow([_csv_hucre(d) for d in degerler])
            if ws is not None:
                ws.append([_xlsx_hucre(ws, d) for d in degerler])
            if kaynak.xml:
                zf.writestr(f"{XML_KLASORU}/{m['id']}.xml", str(m[XML_KOLONU]).encode("utf-8"))
                xml_sayisi += 1
            satir_sayisi += 1
    metin.flush()
    metin.detach()
    tampon.seek(0)
    with zf.open(f"{CSV_KLASORU}/{kaynak.ad}.csv", "w", force_zip64=True) as hedef:
        shutil.copyfileobj(tampon, hedef, OKUMA_PARCASI)
    tampon.close()
    return satir_sayisi, xml_sayisi


async def zip_olustur(session: AsyncSession, tenant_id: uuid.UUID, hedef: IO[bytes]) -> dict[str, Any]:
    kaynaklar = kaynaklari_bul(tenant_id)
    sayilar = {k.ad: await _satir_sayisi(session, k) for k in kaynaklar}
    xlsx_kitabi = Workbook(write_only=True)
    tablolar: list[dict[str, Any]] = []
    haric: list[str] = []
    toplam_satir = 0
    xml_toplam = 0
    with zipfile.ZipFile(hedef, "w", compression=zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
        for kaynak in kaynaklar:
            xlsx_sayfa = sayilar[kaynak.ad] <= XLSX_SATIR_SINIRI
            ws = xlsx_kitabi.create_sheet(kaynak.ad) if xlsx_sayfa else None
            satir_sayisi, xml_sayisi = await _tablo_yaz(session, zf, kaynak, ws)
            tablolar.append(
                {
                    "tablo": kaynak.ad,
                    "csv": f"{CSV_KLASORU}/{kaynak.ad}.csv",
                    "satir_sayisi": satir_sayisi,
                    "xlsx_sayfa": xlsx_sayfa,
                }
            )
            haric.extend(kaynak.haric)
            toplam_satir += satir_sayisi
            xml_toplam += xml_sayisi
        xlsx_tampon: IO[bytes] = tempfile.SpooledTemporaryFile(max_size=SPOOL_ESIGI)
        xlsx_kitabi.save(xlsx_tampon)
        xlsx_tampon.seek(0)
        with zf.open(XLSX_DOSYASI, "w", force_zip64=True) as xlsx_hedef:
            shutil.copyfileobj(xlsx_tampon, xlsx_hedef, OKUMA_PARCASI)
        xlsx_tampon.close()
        manifest: dict[str, Any] = {
            "firma_id": str(tenant_id),
            "olusturma_zamani": datetime.now(timezone.utc).isoformat(),
            "sema_surumu": sema_surumu(),
            "csv_bicimi": {"kodlama": "UTF-8 (BOM)", "ayrac": ";"},
            "xlsx_dosyasi": XLSX_DOSYASI,
            "efatura_xml_klasoru": XML_KLASORU,
            "efatura_xml_sayisi": xml_toplam,
            "toplam_satir": toplam_satir,
            "tablolar": tablolar,
            "haric_tutulan_kolonlar": haric,
        }
        zf.writestr(MANIFEST_DOSYASI, json.dumps(manifest, ensure_ascii=False, indent=2))
    hedef.seek(0)
    return manifest
