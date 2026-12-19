from __future__ import annotations

import importlib.util
import re
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from urllib.parse import quote

from fastapi import HTTPException
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.hatalar import FirmaProfiliEksik
from app.domain.money import ZERO, round_amount
from app.modules.cari.models import Cari
from app.modules.cari_hareket.models import CariHareket
from app.modules.efatura.models import FirmaProfili
from app.modules.fatura.models import Fatura
from app.modules.hatirlatma.models import TahsilatHatirlatmasi
from app.modules.hatirlatma.tahsilat_schemas import (
    HatirlatmaKaydi,
    HatirlatmaOnizleme,
    Kanal,
    VadeliFatura,
    VadesiGecenCari,
    VadesiGecenListe,
)
from app.modules.kasa.models import Hesap

TEKRAR_ARALIK = timedelta(hours=24)
KUYRUK_MODULU = "app.core.kuyruk"
EPOSTA_KONU_SONEK = "vadesi geçmiş ödemeniz hk."
TR_CEP_ULKE_KODU = "90"


@dataclass(frozen=True)
class _SatisFaturasi:
    id: uuid.UUID
    no: str | None
    vade: date | None
    toplam: Decimal


def telefon_wa_numarasi(telefon: str | None) -> str | None:
    if not telefon:
        return None
    rakamlar = re.sub(r"\D", "", telefon)
    if rakamlar.startswith("00"):
        rakamlar = rakamlar[2:]
    if rakamlar.startswith(TR_CEP_ULKE_KODU) and len(rakamlar) == 12:
        ulusal = rakamlar[2:]
    elif rakamlar.startswith("0") and len(rakamlar) == 11:
        ulusal = rakamlar[1:]
    elif len(rakamlar) == 10:
        ulusal = rakamlar
    else:
        return None
    if not ulusal.startswith("5"):
        return None
    return f"{TR_CEP_ULKE_KODU}{ulusal}"


def _wa_url(telefon: str | None, metin: str) -> str | None:
    numara = telefon_wa_numarasi(telefon)
    if numara is None:
        return None
    return f"https://wa.me/{numara}?text={quote(metin, safe='')}"


def _tr_tutar(deger: Decimal) -> str:
    metin = f"{round_amount(deger):,.2f}"
    return metin.replace(",", "X").replace(".", ",").replace("X", ".")


def _bakiyeli_cariler_sorgusu(cari_ids: list[uuid.UUID] | None):
    signed = case((CariHareket.tip == "borc", CariHareket.tutar), else_=-CariHareket.tutar)
    stmt = (
        select(Cari.id, Cari.unvan, Cari.telefon, Cari.email, func.sum(signed).label("bakiye"))
        .join(CariHareket, CariHareket.cari_id == Cari.id)
        .group_by(Cari.id)
        .having(func.sum(signed) > ZERO)
    )
    if cari_ids is not None:
        stmt = stmt.where(Cari.id.in_(cari_ids))
    return stmt


async def _satis_faturalari(
    session: AsyncSession, cari_ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, list[_SatisFaturasi]]:
    satirlar = (
        await session.execute(
            select(
                Fatura.cari_id,
                Fatura.id,
                Fatura.no,
                Fatura.vade_tarihi,
                func.coalesce(Fatura.genel_toplam_tl, Fatura.genel_toplam).label("toplam"),
            )
            .where(Fatura.durum == "onayli", Fatura.tip == "satis", Fatura.cari_id.in_(list(cari_ids)))
            .order_by(Fatura.cari_id, Fatura.tarih.desc(), Fatura.created_at.desc(), Fatura.id.desc())
        )
    ).all()
    gruplu: dict[uuid.UUID, list[_SatisFaturasi]] = {}
    for r in satirlar:
        gruplu.setdefault(r.cari_id, []).append(
            _SatisFaturasi(id=r.id, no=r.no, vade=r.vade_tarihi, toplam=Decimal(r.toplam))
        )
    return gruplu


def _fifo_vadeli(bakiye: Decimal, faturalar_yeniden_eskiye: list[_SatisFaturasi], bugun: date) -> list[VadeliFatura]:
    kalan = bakiye
    vadeli: list[VadeliFatura] = []
    for fatura in faturalar_yeniden_eskiye:
        if kalan <= ZERO:
            break
        pay = min(fatura.toplam, kalan)
        kalan -= pay
        if pay <= ZERO or fatura.vade is None or fatura.vade >= bugun:
            continue
        vadeli.append(
            VadeliFatura(
                fatura_id=fatura.id,
                no=fatura.no,
                vade=fatura.vade,
                gecikme_gun=(bugun - fatura.vade).days,
                kalan=round_amount(pay),
            )
        )
    vadeli.reverse()
    return vadeli


async def _vadesi_gecenler(
    session: AsyncSession, bugun: date, cari_ids: list[uuid.UUID] | None = None
) -> list[VadesiGecenCari]:
    cariler = (await session.execute(_bakiyeli_cariler_sorgusu(cari_ids))).all()
    if not cariler:
        return []
    faturalar = await _satis_faturalari(session, [c.id for c in cariler])
    sonuc: list[VadesiGecenCari] = []
    for c in cariler:
        vadeli = _fifo_vadeli(Decimal(c.bakiye), faturalar.get(c.id, []), bugun)
        if not vadeli:
            continue
        sonuc.append(
            VadesiGecenCari(
                cari_id=c.id,
                unvan=c.unvan,
                telefon=c.telefon,
                email=c.email,
                toplam_gecikmis=round_amount(sum((v.kalan for v in vadeli), ZERO)),
                en_uzun_gecikme_gun=max(v.gecikme_gun for v in vadeli),
                fatura_sayisi=len(vadeli),
                faturalar=vadeli,
            )
        )
    sonuc.sort(key=lambda s: (-s.en_uzun_gecikme_gun, -s.toplam_gecikmis, str(s.cari_id)))
    return sonuc


async def _cari_getir(session: AsyncSession, cari_id: uuid.UUID, kilitle: bool = False) -> Cari:
    stmt = select(Cari).where(Cari.id == cari_id)
    if kilitle:
        stmt = stmt.with_for_update()
    cari = (await session.execute(stmt)).scalar_one_or_none()
    if cari is None:
        raise HTTPException(404, "Cari bulunamadı")
    return cari


async def _firma_unvani(session: AsyncSession) -> str:
    unvan = await session.scalar(select(FirmaProfili.unvan).limit(1))
    if unvan is None:
        raise FirmaProfiliEksik()
    return unvan


async def _iban(session: AsyncSession) -> str | None:
    return await session.scalar(
        select(Hesap.iban)
        .where(Hesap.tip == "banka", Hesap.iban.is_not(None))
        .order_by(Hesap.created_at, Hesap.id)
        .limit(1)
    )


def _metin(unvan: str, firma: str, adet: int, tutar: Decimal, iban: str | None) -> tuple[str, str]:
    konu = f"{firma} - {EPOSTA_KONU_SONEK}"
    odeme = "Ödemenizi en kısa sürede gerçekleştirmenizi rica ederiz."
    if iban:
        odeme = f"{odeme} Ödeme için IBAN: {iban}."
    metin = (
        f"Sayın {unvan}, {firma} nezdindeki {adet} adet faturanızın toplam {_tr_tutar(tutar)} TL "
        f"tutarındaki ödemesinin vadesi geçmiştir. {odeme} İyi çalışmalar."
    )
    return konu, metin


async def liste(session: AsyncSession, bugun: date, limit: int, offset: int) -> VadesiGecenListe:
    tumu = await _vadesi_gecenler(session, bugun)
    return VadesiGecenListe(
        bugun=bugun,
        toplam=len(tumu),
        limit=limit,
        offset=offset,
        ogeler=tumu[offset : offset + limit],
    )


async def onizleme(session: AsyncSession, bugun: date, cari_id: uuid.UUID) -> HatirlatmaOnizleme:
    cari = await _cari_getir(session, cari_id)
    ozetler = await _vadesi_gecenler(session, bugun, [cari_id])
    if not ozetler:
        raise HTTPException(422, "Bu carinin vadesi geçmiş alacağı yok")
    ozet = ozetler[0]
    firma = await _firma_unvani(session)
    konu, metin = _metin(cari.unvan, firma, ozet.fatura_sayisi, ozet.toplam_gecikmis, await _iban(session))
    return HatirlatmaOnizleme(konu=konu, metin=metin, whatsapp_url=_wa_url(cari.telefon, metin))


def _eposta_kuyrugu_var() -> bool:
    return importlib.util.find_spec(KUYRUK_MODULU) is not None


async def _son_24_saat_gonderim_var(session: AsyncSession, cari_id: uuid.UUID, kanal: Kanal) -> bool:
    kayit = await session.scalar(
        select(TahsilatHatirlatmasi.id)
        .where(
            TahsilatHatirlatmasi.cari_id == cari_id,
            TahsilatHatirlatmasi.kanal == kanal,
            TahsilatHatirlatmasi.gonderim_zamani > func.now() - TEKRAR_ARALIK,
        )
        .limit(1)
    )
    return kayit is not None


async def _eposta_kuyruga_al(
    session: AsyncSession, tenant_id: uuid.UUID, alici: str, konu: str, metin: str
) -> None:
    from app.core import kuyruk

    await kuyruk.is_ekle(
        session,
        "eposta_gonder",
        {"alici": alici, "konu": konu, "metin": metin},
        tenant_id=tenant_id,
    )


async def gonder(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    bugun: date,
    cari_id: uuid.UUID,
    kanal: Kanal,
) -> HatirlatmaKaydi:
    cari = await _cari_getir(session, cari_id, kilitle=True)
    ozetler = await _vadesi_gecenler(session, bugun, [cari_id])
    if not ozetler:
        raise HTTPException(422, "Bu carinin vadesi geçmiş alacağı yok")
    ozet = ozetler[0]
    if kanal == "eposta" and not cari.email:
        raise HTTPException(422, "Cari e-posta adresi yok")
    if kanal == "whatsapp" and telefon_wa_numarasi(cari.telefon) is None:
        raise HTTPException(422, "Cari için geçerli bir cep telefonu yok")
    firma = await _firma_unvani(session)
    konu, metin = _metin(cari.unvan, firma, ozet.fatura_sayisi, ozet.toplam_gecikmis, await _iban(session))
    if kanal == "eposta" and not _eposta_kuyrugu_var():
        raise HTTPException(503, "E-posta kuyruğu hazır değil")
    if await _son_24_saat_gonderim_var(session, cari_id, kanal):
        raise HTTPException(429, "Bu cariye son 24 saatte hatırlatma gönderildi")
    if kanal == "eposta":
        await _eposta_kuyruga_al(session, tenant_id, cari.email, konu, metin)
    kayit = TahsilatHatirlatmasi(
        tenant_id=tenant_id,
        cari_id=cari_id,
        kanal=kanal,
        tutar=ozet.toplam_gecikmis,
        olusturan_user_id=user_id,
    )
    session.add(kayit)
    await session.flush()
    await session.refresh(kayit)
    return HatirlatmaKaydi(
        id=kayit.id,
        cari_id=kayit.cari_id,
        kanal=kanal,
        tutar=kayit.tutar,
        gonderim_zamani=kayit.gonderim_zamani,
    )
