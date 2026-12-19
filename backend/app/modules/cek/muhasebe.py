from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.kasa.models import Hesap
from app.modules.muhasebe import service as muhasebe_service
from app.modules.muhasebe.models import MuhasebeAyar, MuhasebeHesap, YevmiyeFis

ZERO = Decimal("0")
KASA_BANKA_VARSAYILAN: dict[str, str] = {"kasa": "100", "banka": "102"}
ALINAN_HESAP: dict[str, str] = {"alinan_cek": "101", "alacak_senedi": "121"}
VERILEN_HESAP: dict[str, str] = {"verilen_cek": "103", "borc_senedi": "321"}
KAYNAK_CEK = "cek"
KAYNAK_TAHSILAT = "tahsilat"
KAYNAK_ODEME = "odeme"


def kalem(hesap_kod: str, tutar: Decimal, borc_tarafi: bool) -> dict[str, Any]:
    return {
        "hesap_kod": hesap_kod,
        "borc": tutar if borc_tarafi else ZERO,
        "alacak": ZERO if borc_tarafi else tutar,
        "aciklama": None,
    }


async def ayar_getir(session: AsyncSession, tenant_id: uuid.UUID) -> MuhasebeAyar | None:
    return await muhasebe_service.ayar_getir(session, tenant_id)


def kasa_banka_kodu(ayar: MuhasebeAyar, hesap: Hesap) -> str:
    esleme = ayar.kasa_banka_hesap_esleme or {}
    kod = esleme.get(str(hesap.id))
    if kod:
        return kod
    return KASA_BANKA_VARSAYILAN[hesap.tip]


def giris_kalemleri(ayar: MuhasebeAyar, tur: str, tutar: Decimal) -> list[dict[str, Any]]:
    if tur in ALINAN_HESAP:
        return [kalem(ALINAN_HESAP[tur], tutar, True), kalem(ayar.alici_hesabi, tutar, False)]
    return [kalem(ayar.satici_hesabi, tutar, True), kalem(VERILEN_HESAP[tur], tutar, False)]


def tahsil_kalemleri(ayar: MuhasebeAyar, hesap: Hesap, tur: str, tutar: Decimal) -> list[dict[str, Any]]:
    return [kalem(kasa_banka_kodu(ayar, hesap), tutar, True), kalem(ALINAN_HESAP[tur], tutar, False)]


def ciro_kalemleri(ayar: MuhasebeAyar, tur: str, tutar: Decimal) -> list[dict[str, Any]]:
    return [kalem(ayar.satici_hesabi, tutar, True), kalem(ALINAN_HESAP[tur], tutar, False)]


def karsiliksiz_kalemleri(ayar: MuhasebeAyar, tur: str, tutar: Decimal) -> list[dict[str, Any]]:
    return [kalem(ayar.alici_hesabi, tutar, True), kalem(ALINAN_HESAP[tur], tutar, False)]


def ode_kalemleri(ayar: MuhasebeAyar, hesap: Hesap, tur: str, tutar: Decimal) -> list[dict[str, Any]]:
    return [kalem(VERILEN_HESAP[tur], tutar, True), kalem(kasa_banka_kodu(ayar, hesap), tutar, False)]


async def hesap_kontrol(session: AsyncSession, tenant_id: uuid.UUID, kalemler: Sequence[dict[str, Any]]) -> None:
    kodlar = {k["hesap_kod"] for k in kalemler}
    rows = (
        await session.execute(
            select(MuhasebeHesap.kod, MuhasebeHesap.aktif).where(
                MuhasebeHesap.tenant_id == tenant_id, MuhasebeHesap.kod.in_(kodlar)
            )
        )
    ).all()
    aktiflik = {kod: aktif for kod, aktif in rows}
    for kod in sorted(kodlar):
        if kod not in aktiflik:
            raise ValueError(f"Hesap planında {kod} yok")
        if not aktiflik[kod]:
            raise ValueError(f"Hesap planında {kod} pasif")


async def fis_yaz(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    ayar: MuhasebeAyar | None,
    tarih: date,
    aciklama: str,
    kalemler: Sequence[dict[str, Any]] | None,
    kaynak_tip: str,
    kaynak_id: uuid.UUID,
) -> YevmiyeFis | None:
    if ayar is None or kalemler is None:
        return None
    return await muhasebe_service.fis_olustur(
        session, tenant_id, tarih, aciklama, list(kalemler), kaynak_tip, kaynak_id, commit=False
    )


async def giris_fisi_ters_cevir(
    session: AsyncSession, tenant_id: uuid.UUID, hareket_id: uuid.UUID, tarih: date
) -> YevmiyeFis | None:
    fis_id = await session.scalar(
        select(YevmiyeFis.id).where(
            YevmiyeFis.tenant_id == tenant_id,
            YevmiyeFis.kaynak_tip == KAYNAK_CEK,
            YevmiyeFis.kaynak_id == hareket_id,
        )
    )
    if fis_id is None:
        return None
    return await muhasebe_service.fis_ters_cevir(session, tenant_id, fis_id, tarih=tarih, commit=False)
