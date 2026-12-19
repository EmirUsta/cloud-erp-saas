from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import and_, case, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import onbellek
from app.modules.cari.models import Cari
from app.modules.cari_hareket.models import CariHareket
from app.modules.cek.models import CekHareket, CekSenet
from app.modules.cek.service import ACIK_DURUMLAR
from app.modules.efatura.models import FirmaProfili
from app.modules.fatura.models import Fatura
from app.modules.kasa.models import Hesap, HesapHareket
from app.modules.musavir.models import MusavirFirma
from app.modules.muhasebe.models import MuhasebeAyar, YevmiyeFis
from app.modules.panel.schemas import (
    CariOzet,
    CariOzetGrup,
    CariOzetSatir,
    CekOzet,
    CekTurOzet,
    DonemFatura,
    FaturaOzet,
    HareketSatir,
    KurulumAdim,
    KurulumDurumu,
    MuhasebeOzet,
    NegatifStokSatir,
    PanelOzet,
    StokOzet,
)
from app.modules.rapor.service import kasa_ozeti
from app.modules.stok.models import StokHareket, Urun

ZERO = Decimal("0")
ISTANBUL = ZoneInfo("Europe/Istanbul")
CEK_VADE_GUN = 30
EN_BUYUK_SAYISI = 5
NEGATIF_STOK_LIMIT = 10
SON_HAREKET_LIMIT = 10


def istanbul_bugun() -> date:
    return datetime.now(ISTANBUL).date()


def _ay_basi(d: date) -> date:
    return d.replace(day=1)


def _sonraki_ay_basi(d: date) -> date:
    return (d.replace(day=28) + timedelta(days=4)).replace(day=1)


def _cari_bakiye_alt_sorgu():
    signed = case((CariHareket.tip == "borc", CariHareket.tutar), else_=-CariHareket.tutar)
    return (
        select(
            Cari.id.label("cari_id"),
            Cari.unvan.label("unvan"),
            func.coalesce(func.sum(signed), 0).label("bakiye"),
        )
        .outerjoin(CariHareket, CariHareket.cari_id == Cari.id)
        .group_by(Cari.id, Cari.unvan)
        .subquery()
    )


async def _en_buyuk_cariler(session: AsyncSession, sub, alacak: bool) -> list[CariOzetSatir]:
    bakiye = sub.c.bakiye if alacak else -sub.c.bakiye
    kosul = sub.c.bakiye > 0 if alacak else sub.c.bakiye < 0
    satirlar = (
        await session.execute(
            select(sub.c.cari_id, sub.c.unvan, bakiye.label("bakiye"))
            .where(kosul)
            .order_by(bakiye.desc(), sub.c.unvan, sub.c.cari_id)
            .limit(EN_BUYUK_SAYISI)
        )
    ).all()
    return [CariOzetSatir(cari_id=r.cari_id, unvan=r.unvan, bakiye=Decimal(r.bakiye)) for r in satirlar]


async def _cari_ozet(session: AsyncSession) -> CariOzet:
    sub = _cari_bakiye_alt_sorgu()
    alacak_kosul = sub.c.bakiye > 0
    borc_kosul = sub.c.bakiye < 0
    alacak_toplam, alacak_adet, borc_toplam, borc_adet = (
        await session.execute(
            select(
                func.coalesce(func.sum(case((alacak_kosul, sub.c.bakiye), else_=0)), 0),
                func.count(case((alacak_kosul, 1))),
                func.coalesce(func.sum(case((borc_kosul, -sub.c.bakiye), else_=0)), 0),
                func.count(case((borc_kosul, 1))),
            ).select_from(sub)
        )
    ).one()
    return CariOzet(
        alacaklar=CariOzetGrup(
            toplam=Decimal(alacak_toplam),
            adet=int(alacak_adet),
            en_buyuk=await _en_buyuk_cariler(session, sub, alacak=True),
        ),
        borclar=CariOzetGrup(
            toplam=Decimal(borc_toplam),
            adet=int(borc_adet),
            en_buyuk=await _en_buyuk_cariler(session, sub, alacak=False),
        ),
    )


async def _donem_fatura(session: AsyncSession, baslangic: date, bitis: date) -> DonemFatura:
    rows = (
        await session.execute(
            select(Fatura.tip, func.count(Fatura.id), func.coalesce(func.sum(Fatura.genel_toplam_tl), 0))
            .where(Fatura.durum == "onayli", Fatura.tarih >= baslangic, Fatura.tarih < bitis)
            .group_by(Fatura.tip)
        )
    ).all()
    ozet = {r[0]: (int(r[1]), Decimal(r[2])) for r in rows}
    satis_adet, satis_toplam = ozet.get("satis", (0, ZERO))
    alis_adet, alis_toplam = ozet.get("alis", (0, ZERO))
    return DonemFatura(
        baslangic=baslangic,
        bitis=bitis,
        satis_adet=satis_adet,
        satis_toplam_tl=satis_toplam,
        alis_adet=alis_adet,
        alis_toplam_tl=alis_toplam,
    )


async def _fatura_ozet(session: AsyncSession, bugun: date) -> FaturaOzet:
    bu_bas = _ay_basi(bugun)
    bu_bit = _sonraki_ay_basi(bugun)
    gecen_bas = _ay_basi(bu_bas - timedelta(days=1))
    return FaturaOzet(
        bu_ay=await _donem_fatura(session, bu_bas, bu_bit),
        gecen_ay=await _donem_fatura(session, gecen_bas, bu_bas),
    )


async def _cek_ozet(session: AsyncSession, bugun: date) -> CekOzet:
    bitis = bugun + timedelta(days=CEK_VADE_GUN)
    rows = (
        await session.execute(
            select(CekSenet.tur, func.count(CekSenet.id), func.coalesce(func.sum(CekSenet.tutar), 0))
            .where(CekSenet.durum.in_(ACIK_DURUMLAR), CekSenet.vade <= bitis)
            .group_by(CekSenet.tur)
            .order_by(CekSenet.tur)
        )
    ).all()
    turler = [CekTurOzet(tur=r[0], adet=int(r[1]), toplam=Decimal(r[2])) for r in rows]
    return CekOzet(
        bitis=bitis,
        adet=sum(t.adet for t in turler),
        toplam=sum((t.toplam for t in turler), ZERO),
        turler=turler,
    )


async def _stok_ozet(session: AsyncSession) -> StokOzet:
    sub = (
        select(
            Urun.id.label("urun_id"),
            Urun.kod.label("kod"),
            Urun.ad.label("ad"),
            func.coalesce(func.sum(StokHareket.miktar), 0).label("bakiye"),
        )
        .outerjoin(StokHareket, StokHareket.urun_id == Urun.id)
        .where(Urun.tip == "stoklu")
        .group_by(Urun.id, Urun.kod, Urun.ad)
        .subquery()
    )
    adet = await session.scalar(select(func.count()).select_from(sub).where(sub.c.bakiye < 0))
    rows = (
        await session.execute(
            select(sub.c.urun_id, sub.c.kod, sub.c.ad, sub.c.bakiye)
            .where(sub.c.bakiye < 0)
            .order_by(sub.c.bakiye, sub.c.kod, sub.c.urun_id)
            .limit(NEGATIF_STOK_LIMIT)
        )
    ).all()
    return StokOzet(
        negatif_adet=int(adet or 0),
        negatifler=[
            NegatifStokSatir(urun_id=r.urun_id, kod=r.kod, ad=r.ad, bakiye=Decimal(r.bakiye)) for r in rows
        ],
    )


async def _muhasebe_ozet(session: AsyncSession) -> MuhasebeOzet:
    aktif = await session.scalar(select(MuhasebeAyar.id).limit(1)) is not None
    if not aktif:
        return MuhasebeOzet(aktif=False, bekleyen_fatura_adet=0)
    bekleyen = await session.scalar(
        select(func.count(Fatura.id))
        .select_from(Fatura)
        .outerjoin(
            YevmiyeFis,
            and_(YevmiyeFis.kaynak_tip == "fatura", YevmiyeFis.kaynak_id == Fatura.id),
        )
        .where(Fatura.durum == "onayli", YevmiyeFis.id.is_(None))
    )
    return MuhasebeOzet(aktif=True, bekleyen_fatura_adet=int(bekleyen or 0))


async def _son_hareketler(session: AsyncSession) -> list[HareketSatir]:
    fatura_rows = (
        await session.execute(
            select(CariHareket.tarih, Fatura.tip, Cari.unvan, CariHareket.aciklama, CariHareket.tutar)
            .join(Cari, Cari.id == CariHareket.cari_id)
            .join(Fatura, Fatura.id == CariHareket.kaynak_id)
            .where(CariHareket.kaynak_tip == "fatura")
            .order_by(CariHareket.tarih.desc(), CariHareket.id.desc())
            .limit(SON_HAREKET_LIMIT)
        )
    ).all()
    kasa_rows = (
        await session.execute(
            select(
                HesapHareket.tarih,
                HesapHareket.tip,
                Cari.unvan,
                HesapHareket.aciklama,
                HesapHareket.tutar,
                Hesap.para_birimi,
            )
            .join(Hesap, Hesap.id == HesapHareket.hesap_id)
            .join(Cari, Cari.id == HesapHareket.cari_id)
            .order_by(HesapHareket.tarih.desc(), HesapHareket.id.desc())
            .limit(SON_HAREKET_LIMIT)
        )
    ).all()
    cek_rows = (
        await session.execute(
            select(CekHareket.tarih, Cari.unvan, CekHareket.aciklama, CekSenet.tutar, CekSenet.para_birimi)
            .join(CekSenet, CekSenet.id == CekHareket.cek_id)
            .join(Cari, Cari.id == CekSenet.cari_id)
            .where(CekHareket.eski_durum.is_(None))
            .order_by(CekHareket.tarih.desc(), CekHareket.id.desc())
            .limit(SON_HAREKET_LIMIT)
        )
    ).all()
    hareketler = [
        HareketSatir(
            tarih=r.tarih,
            tur=f"fatura_{r.tip}",
            cari_unvan=r.unvan,
            aciklama=r.aciklama,
            tutar=Decimal(r.tutar),
            para_birimi="TRY",
        )
        for r in fatura_rows
    ]
    hareketler += [
        HareketSatir(
            tarih=r.tarih,
            tur="tahsilat" if r.tip == "giris" else "odeme",
            cari_unvan=r.unvan,
            aciklama=r.aciklama,
            tutar=Decimal(r.tutar),
            para_birimi=r.para_birimi,
        )
        for r in kasa_rows
    ]
    hareketler += [
        HareketSatir(
            tarih=r.tarih,
            tur="cek_giris",
            cari_unvan=r.unvan,
            aciklama=r.aciklama,
            tutar=Decimal(r.tutar),
            para_birimi=r.para_birimi,
        )
        for r in cek_rows
    ]
    hareketler.sort(key=lambda h: h.tarih, reverse=True)
    return hareketler[:SON_HAREKET_LIMIT]


async def _ozet_hesapla(session: AsyncSession, bugun: date) -> PanelOzet:
    taslak_adet = await session.scalar(select(func.count(Fatura.id)).where(Fatura.durum == "taslak"))
    return PanelOzet(
        cari=await _cari_ozet(session),
        kasa=await kasa_ozeti(session),
        faturalar=await _fatura_ozet(session, bugun),
        taslak_fatura_adet=int(taslak_adet or 0),
        cekler=await _cek_ozet(session, bugun),
        stok=await _stok_ozet(session),
        muhasebe=await _muhasebe_ozet(session),
        son_hareketler=await _son_hareketler(session),
    )


async def _oturum_tenant(session: AsyncSession) -> str | None:
    tenant = await session.scalar(text("SELECT current_setting('app.tenant_id', true)"))
    return tenant or None


async def ozet(session: AsyncSession, bugun: date | None = None) -> PanelOzet:
    bugun = bugun or istanbul_bugun()
    if not onbellek.etkin():
        return await _ozet_hesapla(session, bugun)
    tenant = await _oturum_tenant(session)
    if tenant is None:
        return await _ozet_hesapla(session, bugun)
    return await onbellek.getir_veya_hesapla(
        tenant,
        f"panel_ozet:{bugun.isoformat()}",
        PanelOzet,
        lambda: _ozet_hesapla(session, bugun),
    )


async def kurulum_durumu(session: AsyncSession, tenant_id: uuid.UUID) -> KurulumDurumu:
    profil = (
        await session.execute(select(FirmaProfili.vkn, FirmaProfili.unvan).limit(1))
    ).first()
    adimlar = [
        KurulumAdim(
            kod="firma_profili",
            tamam=profil is not None and bool(profil.vkn) and bool(profil.unvan),
        ),
        KurulumAdim(kod="kasa_hesabi", tamam=await _var(session, select(Hesap.id))),
        KurulumAdim(kod="ilk_cari", tamam=await _var(session, select(Cari.id))),
        KurulumAdim(kod="ilk_urun", tamam=await _var(session, select(Urun.id))),
        KurulumAdim(kod="muhasebe_baslatildi", tamam=await _var(session, select(MuhasebeAyar.id))),
        KurulumAdim(
            kod="musavir_davet",
            tamam=await _var(session, select(MusavirFirma.id).where(MusavirFirma.tenant_id == tenant_id)),
        ),
        KurulumAdim(
            kod="ilk_fatura",
            tamam=await _var(session, select(Fatura.id).where(Fatura.durum == "onayli")),
        ),
    ]
    tamamlanan = sum(1 for a in adimlar if a.tamam)
    return KurulumDurumu(adimlar=adimlar, tamamlanan=tamamlanan, toplam=len(adimlar))


async def _var(session: AsyncSession, sorgu) -> bool:
    return await session.scalar(sorgu.limit(1)) is not None
