from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.cari.models import Cari
from app.modules.fatura.models import Fatura
from app.modules.kasa.models import Hesap
from app.modules.muhasebe import service
from app.modules.muhasebe.models import MuhasebeAyar, YevmiyeFis, YevmiyeKalem
from app.modules.muhasebe.schemas import FisKalemIn
from app.modules.stok import maliyet as stok_maliyet

ZERO = Decimal("0")
KASA_BANKA_VARSAYILAN: dict[str, str] = {"kasa": "100", "banka": "102"}
SMM_HESAP_KOD = "621"
STOPAJ_HESAP_KOD = "360"


def _kalem(hesap_kod: str, tutar: Decimal, borc_tarafi: bool) -> dict[str, Any]:
    return {
        "hesap_kod": hesap_kod,
        "borc": tutar if borc_tarafi else ZERO,
        "alacak": ZERO if borc_tarafi else tutar,
        "aciklama": None,
    }


def _pozitif_kalemler(kalemler: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    return [k for k in kalemler if k["borc"] > ZERO or k["alacak"] > ZERO]


async def _ayar(session: AsyncSession, tenant_id: uuid.UUID) -> MuhasebeAyar | None:
    return await service.ayar_getir(session, tenant_id)


async def _fatura_fisi_var(session: AsyncSession, tenant_id: uuid.UUID, fatura_id: uuid.UUID) -> bool:
    fis_id = await session.scalar(
        select(YevmiyeFis.id).where(
            YevmiyeFis.tenant_id == tenant_id,
            YevmiyeFis.kaynak_tip == "fatura",
            YevmiyeFis.kaynak_id == fatura_id,
        )
    )
    return fis_id is not None


def _fatura_kalemleri(ayar: MuhasebeAyar, fatura: Fatura, smm: Decimal) -> list[dict[str, Any]]:
    if fatura.tip == "satis":
        return _pozitif_kalemler(
            [
                _kalem(ayar.alici_hesabi, fatura.genel_toplam_tl, borc_tarafi=True),
                _kalem(ayar.satis_hesabi, fatura.matrah_tl, borc_tarafi=False),
                _kalem(ayar.hesaplanan_kdv, fatura.kdv_toplam_tl, borc_tarafi=False),
                _kalem(SMM_HESAP_KOD, smm, borc_tarafi=True),
                _kalem(ayar.alis_hesabi, smm, borc_tarafi=False),
            ]
        )
    return _pozitif_kalemler(
        [
            _kalem(ayar.alis_hesabi, fatura.matrah_tl, borc_tarafi=True),
            _kalem(ayar.indirilecek_kdv, fatura.kdv_toplam_tl, borc_tarafi=True),
            _kalem(ayar.satici_hesabi, fatura.genel_toplam_tl, borc_tarafi=False),
            _kalem(STOPAJ_HESAP_KOD, fatura.stopaj_toplam_tl or ZERO, borc_tarafi=False),
        ]
    )


async def _fatura_fisi(
    session: AsyncSession, tenant_id: uuid.UUID, ayar: MuhasebeAyar, fatura: Fatura, smm: Decimal
) -> YevmiyeFis:
    return await service.fis_olustur(
        session,
        tenant_id,
        fatura.tarih,
        f"Fatura {fatura.no}",
        _fatura_kalemleri(ayar, fatura, smm),
        "fatura",
        fatura.id,
        commit=False,
    )


async def fatura_onay_fisi(session: AsyncSession, tenant_id: uuid.UUID, fatura: Fatura) -> YevmiyeFis | None:
    smm = await stok_maliyet.onay_kaydet(session, tenant_id, fatura)
    ayar = await _ayar(session, tenant_id)
    if (
        ayar is None
        or fatura.tevkifat_toplam_tl > ZERO
        or fatura.stopaj_toplam > ZERO
        or fatura.genel_toplam_tl <= ZERO
    ):
        return None
    return await _fatura_fisi(session, tenant_id, ayar, fatura, smm)


async def fatura_muhasebelestir(
    session: AsyncSession, tenant_id: uuid.UUID, fatura: Fatura
) -> YevmiyeFis:
    ayar = await _ayar(session, tenant_id)
    if ayar is None:
        raise service.NotFoundError("Muhasebe başlatılmamış")
    if fatura.durum != "onayli":
        raise service.StateError("Yalnızca onaylı fatura muhasebeleştirilebilir")
    if await _fatura_fisi_var(session, tenant_id, fatura.id):
        raise service.StateError("Fatura zaten muhasebeleştirilmiş")
    if fatura.tevkifat_toplam_tl > ZERO:
        raise ValueError("Manuel muhasebeleştirme gerekli")
    if fatura.genel_toplam_tl <= ZERO:
        raise ValueError("Tutarı sıfır olan fatura için fiş oluşturulamaz")
    smm = await stok_maliyet.fatura_smm_tutari(session, tenant_id, fatura.id)
    return await _fatura_fisi(session, tenant_id, ayar, fatura, smm)


async def fatura_iptal_fisi(session: AsyncSession, tenant_id: uuid.UUID, fatura: Fatura) -> YevmiyeFis | None:
    await stok_maliyet.iptal_kaydet(session, tenant_id, fatura)
    ayar = await _ayar(session, tenant_id)
    if ayar is None:
        return None
    fis_id = await session.scalar(
        select(YevmiyeFis.id).where(
            YevmiyeFis.tenant_id == tenant_id,
            YevmiyeFis.kaynak_tip == "fatura",
            YevmiyeFis.kaynak_id == fatura.id,
        )
    )
    if fis_id is None:
        return None
    return await service.fis_ters_cevir(session, tenant_id, fis_id, commit=False)


def _kasa_banka_kodu(ayar: MuhasebeAyar, hesap: Hesap) -> str:
    esleme = ayar.kasa_banka_hesap_esleme or {}
    kod = esleme.get(str(hesap.id))
    if kod:
        return kod
    return KASA_BANKA_VARSAYILAN[hesap.tip]


async def tahsilat_fisi(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    hesap: Hesap,
    cari_id: uuid.UUID,
    tutar: Decimal,
    tarih: date,
    hareket_id: uuid.UUID,
) -> YevmiyeFis | None:
    ayar = await _ayar(session, tenant_id)
    if ayar is None:
        return None
    kalemler = [
        _kalem(_kasa_banka_kodu(ayar, hesap), Decimal(tutar), borc_tarafi=True),
        _kalem(ayar.alici_hesabi, Decimal(tutar), borc_tarafi=False),
    ]
    return await service.fis_olustur(
        session, tenant_id, tarih, "Tahsilat", kalemler, "tahsilat", hareket_id, commit=False
    )


async def odeme_fisi(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    hesap: Hesap,
    cari_id: uuid.UUID,
    tutar: Decimal,
    tarih: date,
    hareket_id: uuid.UUID,
) -> YevmiyeFis | None:
    ayar = await _ayar(session, tenant_id)
    if ayar is None:
        return None
    kalemler = [
        _kalem(ayar.satici_hesabi, Decimal(tutar), borc_tarafi=True),
        _kalem(_kasa_banka_kodu(ayar, hesap), Decimal(tutar), borc_tarafi=False),
    ]
    return await service.fis_olustur(
        session, tenant_id, tarih, "Odeme", kalemler, "odeme", hareket_id, commit=False
    )


async def muhasebelestirilmemis(session: AsyncSession, tenant_id: uuid.UUID) -> list[tuple[Fatura, str, str]]:
    fis_var = (
        select(YevmiyeFis.id)
        .where(
            YevmiyeFis.tenant_id == tenant_id,
            YevmiyeFis.kaynak_tip == "fatura",
            YevmiyeFis.kaynak_id == Fatura.id,
        )
        .exists()
    )
    stmt = (
        select(Fatura, Cari.unvan)
        .join(Cari, Cari.id == Fatura.cari_id)
        .where(Fatura.tenant_id == tenant_id, Fatura.durum == "onayli", ~fis_var)
        .order_by(Fatura.tarih, Fatura.no, Fatura.id)
    )
    rows = (await session.execute(stmt)).all()
    return [(fatura, unvan, _muhasebelestirilmeme_nedeni(fatura)) for fatura, unvan in rows]


def _muhasebelestirilmeme_nedeni(fatura: Fatura) -> str:
    if fatura.tevkifat_toplam_tl > ZERO:
        return "tevkifat"
    if fatura.stopaj_toplam > ZERO:
        return "stopaj"
    return "fis_yok"


async def _perakende_kaydet(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    tarih: date,
    aciklama: str,
    kalemler: Sequence[dict[str, Any]],
    kaynak_tip: str,
    kaynak_id: uuid.UUID,
) -> YevmiyeFis:
    girdiler = [FisKalemIn.model_validate(kalem) for kalem in kalemler]
    if len(girdiler) < 2:
        raise ValueError("Fiş en az iki kalem içermeli")
    toplam_borc = sum((kalem.borc for kalem in girdiler), ZERO)
    toplam_alacak = sum((kalem.alacak for kalem in girdiler), ZERO)
    if toplam_borc != toplam_alacak:
        raise ValueError(f"Borç toplamı ({toplam_borc}) alacak toplamına ({toplam_alacak}) eşit değil")
    await service._donem_kontrol(session, tenant_id, tarih)
    hesaplar = await service._hesaplari_coz(
        session, tenant_id, {kalem.hesap_kod for kalem in girdiler}, aktiflik_kontrol=True
    )
    fis = YevmiyeFis(
        tenant_id=tenant_id,
        yil=tarih.year,
        fis_no=await service._sonraki_fis_no(session, tenant_id, tarih.year),
        tarih=tarih,
        aciklama=aciklama,
        kaynak_tip=kaynak_tip,
        kaynak_id=kaynak_id,
        durum="kesin",
    )
    fis.kalemler = [
        YevmiyeKalem(
            tenant_id=tenant_id,
            sira=i,
            hesap_id=hesaplar[kalem.hesap_kod].id,
            borc=kalem.borc,
            alacak=kalem.alacak,
            aciklama=kalem.aciklama,
        )
        for i, kalem in enumerate(girdiler)
    ]
    session.add(fis)
    await session.flush()
    return fis


async def perakende_satis_fisi(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    fis_id: uuid.UUID,
    tarih: date,
    odemeler: Sequence[tuple[Hesap, Decimal]],
    matrah: Decimal,
    kdv: Decimal,
) -> YevmiyeFis | None:
    ayar = await _ayar(session, tenant_id)
    if ayar is None:
        return None
    kalemler = _pozitif_kalemler(
        [_kalem(_kasa_banka_kodu(ayar, hesap), Decimal(tutar), borc_tarafi=True) for hesap, tutar in odemeler]
        + [
            _kalem(ayar.satis_hesabi, Decimal(matrah), borc_tarafi=False),
            _kalem(ayar.hesaplanan_kdv, Decimal(kdv), borc_tarafi=False),
        ]
    )
    if not kalemler:
        return None
    return await _perakende_kaydet(session, tenant_id, tarih, "Perakende satış", kalemler, "perakende", fis_id)


async def perakende_iade_fisi(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    orijinal_fis_id: uuid.UUID,
    iade_fis_id: uuid.UUID,
    tarih: date,
) -> YevmiyeFis | None:
    orijinal = await session.scalar(
        select(YevmiyeFis).where(
            YevmiyeFis.tenant_id == tenant_id,
            YevmiyeFis.kaynak_tip == "perakende",
            YevmiyeFis.kaynak_id == orijinal_fis_id,
        )
    )
    if orijinal is None:
        return None
    kalemler = [
        {"hesap_kod": kalem.hesap.kod, "borc": kalem.alacak, "alacak": kalem.borc, "aciklama": kalem.aciklama}
        for kalem in orijinal.kalemler
    ]
    return await _perakende_kaydet(
        session,
        tenant_id,
        tarih,
        f"Perakende iade: {orijinal.yil}/{orijinal.fis_no}",
        kalemler,
        "perakende_iade",
        iade_fis_id,
    )
