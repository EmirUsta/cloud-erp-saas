from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import and_, case, delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.abonelik.models import Abonelik
from app.modules.banka.models import EkstreSatir
from app.modules.cari.models import Cari
from app.modules.cari_hareket.models import CariHareket
from app.modules.cek.models import CekSenet
from app.modules.cek.service import ACIK_DURUMLAR
from app.modules.fatura.models import Fatura
from app.modules.hatirlatma.models import HatirlatmaTercihi
from app.modules.hatirlatma.saat import ISTANBUL
from app.modules.hatirlatma.schemas import HatirlatmaListe, HatirlatmaOge, TercihSonuc
from app.modules.muhasebe.models import MuhasebeAyar, YevmiyeFis
from app.modules.panel.service import kurulum_durumu

ZERO = Decimal("0")
TASLAK_ESIK_GUN = 7
YUKSEK_ONEM_GUN = 3
KDV_BEYAN_GUNU = 28
ONEM_SIRA = {"yuksek": 0, "orta": 1, "bilgi": 2}
KURULUM_ETIKET = {
    "firma_profili": "firma profili (VKN ve unvan)",
    "kasa_hesabi": "kasa/banka hesabı",
    "ilk_cari": "ilk cari",
    "ilk_urun": "ilk ürün",
    "muhasebe_baslatildi": "muhasebe başlatma",
    "musavir_davet": "müşavir daveti",
    "ilk_fatura": "ilk onaylı fatura",
}
TIP_ETIKET = {"satis": "Satış", "alis": "Alış"}


@dataclass(frozen=True)
class AcikFatura:
    fatura_id: uuid.UUID
    cari_unvan: str
    no: str | None
    vade: date | None
    acik_tutar: Decimal


def _toplam_expr():
    return func.coalesce(Fatura.genel_toplam_tl, Fatura.genel_toplam)


def _bakiye_alt_sorgu():
    imzali = case((CariHareket.tip == "borc", CariHareket.tutar), else_=-CariHareket.tutar)
    return (
        select(Cari.id.label("cari_id"), func.coalesce(func.sum(imzali), 0).label("bakiye"))
        .outerjoin(CariHareket, CariHareket.cari_id == Cari.id)
        .group_by(Cari.id)
        .subquery()
    )


async def _acik_faturalar(session: AsyncSession, tip: str, alacak: bool) -> list[AcikFatura]:
    sub = _bakiye_alt_sorgu()
    kosul = sub.c.bakiye > 0 if alacak else sub.c.bakiye < 0
    bakiyeler = (await session.execute(select(sub.c.cari_id, sub.c.bakiye).where(kosul))).all()
    kalan: dict[uuid.UUID, Decimal] = {
        r.cari_id: Decimal(r.bakiye) if alacak else -Decimal(r.bakiye) for r in bakiyeler
    }
    if not kalan:
        return []
    satirlar = (
        await session.execute(
            select(Fatura.id, Fatura.cari_id, Fatura.no, Fatura.vade_tarihi, Cari.unvan, _toplam_expr().label("toplam"))
            .join(Cari, Cari.id == Fatura.cari_id)
            .where(Fatura.durum == "onayli", Fatura.tip == tip, Fatura.cari_id.in_(list(kalan)))
            .order_by(Fatura.cari_id, Fatura.tarih.desc(), Fatura.created_at.desc(), Fatura.id.desc())
        )
    ).all()
    acik: list[AcikFatura] = []
    for r in satirlar:
        bekleyen = kalan.get(r.cari_id, ZERO)
        if bekleyen <= ZERO:
            continue
        pay = min(Decimal(r.toplam), bekleyen)
        kalan[r.cari_id] = bekleyen - pay
        if r.vade_tarihi is not None:
            acik.append(AcikFatura(r.id, r.unvan, r.no, r.vade_tarihi, pay))
    return acik


async def _cari_vadeleri(session: AsyncSession, bugun: date, bitis: date, alacak: bool) -> list[HatirlatmaOge]:
    tip = "satis" if alacak else "alis"
    tur = "alacak_vade" if alacak else "borc_vade"
    ogeler: list[HatirlatmaOge] = []
    for f in await _acik_faturalar(session, tip, alacak):
        if f.vade is None or f.vade > bitis:
            continue
        gecmis = f.vade < bugun
        taraf = "alacak" if alacak else "borç"
        durum = "Vadesi geçmiş" if gecmis else "Vadesi yaklaşan"
        ogeler.append(
            HatirlatmaOge(
                anahtar=f"{tur}:{f.fatura_id}",
                tur=tur,
                onem="yuksek" if gecmis else "orta",
                baslik=f"{durum} {taraf}: {f.cari_unvan}",
                aciklama=(
                    f"{TIP_ETIKET[tip]} faturası {f.no or '-'}, vade {f.vade.strftime('%d.%m.%Y')}. "
                    "Cari bakiyesi kapanmamış olduğu için açık sayıldı (FIFO yaklaşımı)."
                ),
                tutar=f.acik_tutar,
                tarih=f.vade,
                baglanti=f"/fatura/{f.fatura_id}",
            )
        )
    return ogeler


async def _cek_vadeleri(session: AsyncSession, bugun: date, bitis: date) -> list[HatirlatmaOge]:
    satirlar = (
        await session.execute(
            select(CekSenet.id, CekSenet.tur, CekSenet.no, CekSenet.vade, CekSenet.tutar, CekSenet.para_birimi, Cari.unvan)
            .join(Cari, Cari.id == CekSenet.cari_id)
            .where(CekSenet.durum.in_(ACIK_DURUMLAR), CekSenet.vade <= bitis)
            .order_by(CekSenet.vade, CekSenet.id)
        )
    ).all()
    return [
        HatirlatmaOge(
            anahtar=f"cek_vade:{r.id}",
            tur="cek_vade",
            onem="yuksek" if r.vade < bugun else "orta",
            baslik=(
                f"Çek/senet vadesi {'geçti' if r.vade < bugun else 'yaklaşıyor'}: {r.unvan}"
            ),
            aciklama=f"{r.tur} no {r.no}, {r.para_birimi}",
            tutar=Decimal(r.tutar),
            tarih=r.vade,
            baglanti=f"/cek/{r.id}",
        )
        for r in satirlar
    ]


async def _taslaklar(session: AsyncSession, bugun: date) -> list[HatirlatmaOge]:
    esik = bugun - timedelta(days=TASLAK_ESIK_GUN)
    satirlar = (
        await session.execute(
            select(Fatura.id, Fatura.tip, Fatura.tarih, _toplam_expr().label("toplam"), Cari.unvan)
            .join(Cari, Cari.id == Fatura.cari_id)
            .where(Fatura.durum == "taslak", Fatura.tarih <= esik)
            .order_by(Fatura.tarih, Fatura.id)
        )
    ).all()
    return [
        HatirlatmaOge(
            anahtar=f"taslak_fatura:{r.id}",
            tur="taslak_fatura",
            onem="orta",
            baslik=f"Taslak fatura bekliyor: {r.unvan}",
            aciklama=(
                f"{TIP_ETIKET[r.tip]} faturası {r.tarih.strftime('%d.%m.%Y')} tarihinden beri taslakta; "
                f"{TASLAK_ESIK_GUN} günden eski."
            ),
            tutar=Decimal(r.toplam),
            tarih=r.tarih,
            baglanti=f"/fatura/{r.id}",
        )
        for r in satirlar
    ]


async def _muhasebe_bekleyen(session: AsyncSession, bugun: date) -> list[HatirlatmaOge]:
    if await session.scalar(select(MuhasebeAyar.id).limit(1)) is None:
        return []
    adet, ilk = (
        await session.execute(
            select(func.count(Fatura.id), func.min(Fatura.tarih))
            .select_from(Fatura)
            .outerjoin(
                YevmiyeFis,
                and_(YevmiyeFis.kaynak_tip == "fatura", YevmiyeFis.kaynak_id == Fatura.id),
            )
            .where(Fatura.durum == "onayli", YevmiyeFis.id.is_(None))
        )
    ).one()
    if not adet:
        return []
    return [
        HatirlatmaOge(
            anahtar="muhasebe_bekleyen",
            tur="muhasebe_bekleyen",
            onem="orta",
            baslik=f"{adet} onaylı fatura muhasebeleştirilmedi",
            aciklama="Muhasebe fişi oluşturulmamış onaylı faturalar var.",
            tutar=None,
            tarih=ilk or bugun,
            baglanti="/muhasebe",
        )
    ]


async def _banka_bekleyen(session: AsyncSession, bugun: date) -> list[HatirlatmaOge]:
    adet, ilk = (
        await session.execute(
            select(func.count(EkstreSatir.id), func.min(EkstreSatir.tarih)).where(EkstreSatir.durum == "bekliyor")
        )
    ).one()
    if not adet:
        return []
    return [
        HatirlatmaOge(
            anahtar="banka_ekstre",
            tur="banka_ekstre",
            onem="orta",
            baslik=f"{adet} banka ekstre satırı onay bekliyor",
            aciklama="Ekstre satırları eşleştirilmeyi veya yok sayılmayı bekliyor.",
            tutar=None,
            tarih=ilk or bugun,
            baglanti="/banka",
        )
    ]


async def _kurulum(session: AsyncSession, tenant_id: uuid.UUID, bugun: date) -> list[HatirlatmaOge]:
    durum = await kurulum_durumu(session, tenant_id)
    eksik = [KURULUM_ETIKET.get(a.kod, a.kod) for a in durum.adimlar if not a.tamam]
    if not eksik:
        return []
    return [
        HatirlatmaOge(
            anahtar="kurulum_eksik",
            tur="kurulum_eksik",
            onem="bilgi",
            baslik=f"Kurulum: {len(eksik)} adım eksik",
            aciklama="Eksik adımlar: " + ", ".join(eksik) + ".",
            tutar=None,
            tarih=bugun,
            baglanti="/kurulum",
        )
    ]


def _kdv_beyan(bugun: date, bitis: date) -> list[HatirlatmaOge]:
    aylar = [(bugun.year, bugun.month)]
    sonraki = (bugun.replace(day=28) + timedelta(days=4)).replace(day=1)
    aylar.append((sonraki.year, sonraki.month))
    ogeler: list[HatirlatmaOge] = []
    for yil, ay in aylar:
        son_gun = date(yil, ay, KDV_BEYAN_GUNU)
        if not bugun <= son_gun <= bitis:
            continue
        ogeler.append(
            HatirlatmaOge(
                anahtar=f"kdv_beyan:{yil:04d}-{ay:02d}",
                tur="kdv_beyan",
                onem="yuksek" if (son_gun - bugun).days <= YUKSEK_ONEM_GUN else "orta",
                baslik=f"KDV beyan son günü: {son_gun.strftime('%d.%m.%Y')}",
                aciklama=(
                    "Her ayın 28'i sabit kural olarak gösterilir. Tarihi ve beyan yükümlülüğünü "
                    "müşavirinizle teyit edin."
                ),
                tutar=None,
                tarih=son_gun,
                baglanti="/muhasebe",
            )
        )
    return ogeler


async def _deneme(session: AsyncSession, bugun: date, bitis: date) -> list[HatirlatmaOge]:
    abonelik = await session.scalar(select(Abonelik).limit(1))
    if abonelik is None or abonelik.durum != "deneme" or abonelik.deneme_bitis is None:
        return []
    son_gun = abonelik.deneme_bitis.astimezone(ISTANBUL).date()
    if son_gun > bitis:
        return []
    if son_gun < bugun:
        baslik = "Deneme süreniz bitti"
    elif son_gun == bugun:
        baslik = "Deneme süreniz bugün bitiyor"
    else:
        baslik = "Deneme süreniz yaklaşıyor"
    return [
        HatirlatmaOge(
            anahtar="deneme_bitis",
            tur="deneme_bitis",
            onem="yuksek" if son_gun <= bugun + timedelta(days=YUKSEK_ONEM_GUN) else "orta",
            baslik=baslik,
            aciklama=f"Deneme süresi {son_gun.strftime('%d.%m.%Y')} tarihinde sona eriyor. Planınızı abonelik ekranından seçin.",
            tutar=None,
            tarih=son_gun,
            baglanti="/abonelik",
        )
    ]


async def _tercihler(session: AsyncSession, user_id: uuid.UUID) -> dict[str, tuple[bool, date | None]]:
    satirlar = (
        await session.execute(
            select(HatirlatmaTercihi.anahtar, HatirlatmaTercihi.gizle, HatirlatmaTercihi.ertele_bitis).where(
                HatirlatmaTercihi.user_id == user_id
            )
        )
    ).all()
    return {r.anahtar: (r.gizle, r.ertele_bitis) for r in satirlar}


def _gizli_mi(tercih: tuple[bool, date | None] | None, bugun: date) -> bool:
    if tercih is None:
        return False
    gizle, ertele_bitis = tercih
    return gizle or (ertele_bitis is not None and ertele_bitis > bugun)


async def liste(
    session: AsyncSession, tenant_id: uuid.UUID, user_id: uuid.UUID, bugun: date, gun: int
) -> HatirlatmaListe:
    bitis = bugun + timedelta(days=gun)
    ogeler: list[HatirlatmaOge] = []
    ogeler += await _cari_vadeleri(session, bugun, bitis, alacak=True)
    ogeler += await _cari_vadeleri(session, bugun, bitis, alacak=False)
    ogeler += await _cek_vadeleri(session, bugun, bitis)
    ogeler += await _taslaklar(session, bugun)
    ogeler += await _muhasebe_bekleyen(session, bugun)
    ogeler += await _banka_bekleyen(session, bugun)
    ogeler += await _kurulum(session, tenant_id, bugun)
    ogeler += _kdv_beyan(bugun, bitis)
    ogeler += await _deneme(session, bugun, bitis)

    tercihler = await _tercihler(session, user_id)
    gorunen = [o for o in ogeler if not _gizli_mi(tercihler.get(o.anahtar), bugun)]
    gorunen.sort(key=lambda o: (ONEM_SIRA[o.onem], o.tarih, o.tur, o.anahtar))
    return HatirlatmaListe(bugun=bugun, gun=gun, toplam=len(gorunen), ogeler=gorunen)


async def ertele(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    bugun: date,
    anahtar: str,
    gun: int,
) -> TercihSonuc:
    bitis = bugun + timedelta(days=gun)
    ekle = pg_insert(HatirlatmaTercihi).values(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        user_id=user_id,
        anahtar=anahtar,
        gizle=False,
        ertele_bitis=bitis,
    )
    await session.execute(
        ekle.on_conflict_do_update(
            index_elements=["tenant_id", "user_id", "anahtar"],
            set_={
                "gizle": False,
                "ertele_bitis": ekle.excluded.ertele_bitis,
                "guncelleme_zamani": func.now(),
            },
        )
    )
    return TercihSonuc(anahtar=anahtar, gizle=False, ertele_bitis=bitis)


async def gizle(
    session: AsyncSession, tenant_id: uuid.UUID, user_id: uuid.UUID, anahtar: str
) -> TercihSonuc:
    ekle = pg_insert(HatirlatmaTercihi).values(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        user_id=user_id,
        anahtar=anahtar,
        gizle=True,
        ertele_bitis=None,
    )
    await session.execute(
        ekle.on_conflict_do_update(
            index_elements=["tenant_id", "user_id", "anahtar"],
            set_={
                "gizle": True,
                "ertele_bitis": None,
                "guncelleme_zamani": func.now(),
            },
        )
    )
    return TercihSonuc(anahtar=anahtar, gizle=True, ertele_bitis=None)


async def tercihi_kaldir(session: AsyncSession, user_id: uuid.UUID, anahtar: str) -> None:
    await session.execute(
        delete(HatirlatmaTercihi).where(
            HatirlatmaTercihi.user_id == user_id, HatirlatmaTercihi.anahtar == anahtar
        )
    )
