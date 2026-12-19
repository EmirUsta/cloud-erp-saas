from __future__ import annotations

import uuid
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from decimal import Decimal

from sqlalchemy import and_, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.cari.models import Cari
from app.modules.cari_hareket.models import CariHareket
from app.modules.fatura.models import Fatura
from app.modules.kasa.models import Hesap, HesapHareket
from app.modules.rapor.schemas import (
    CariBakiye,
    Ekstre,
    EkstreSatir,
    KasaHesapBakiye,
    KasaOzeti,
    ParaBirimiToplam,
    OzetSatir,
    SatisOzeti,
    StokDepoBakiye,
    StokDurum,
    StokDurumu,
    TipOzet,
)
from app.modules.stok.models import Depo, StokHareket, Urun

ZERO = Decimal("0")
TRY = "TRY"
ISTANBUL = ZoneInfo("Europe/Istanbul")


def _start(d: date) -> datetime:
    return datetime.combine(d, time.min, tzinfo=ISTANBUL)


def _end(d: date) -> datetime:
    return datetime.combine(d + timedelta(days=1), time.min, tzinfo=ISTANBUL)


FATURA_KAYNAKLARI = frozenset({"fatura", "fatura_iptal"})
EKSTRE_KAYNAK_ETIKET = {"tahsilat": "Tahsilat", "odeme": "Ödeme", "acilis": "Açılış"}
EKSTRE_TIP_ETIKET = {"borc": "Borç", "alacak": "Alacak"}


def _ekstre_aciklama(h: CariHareket, fatura_nolari: dict[uuid.UUID, str | None]) -> str | None:
    if h.aciklama is not None:
        return h.aciklama
    if h.kaynak_tip in FATURA_KAYNAKLARI:
        etiket = "Fatura iptali" if h.kaynak_tip == "fatura_iptal" else "Fatura"
        no = fatura_nolari.get(h.kaynak_id)
        return f"{etiket} {no}" if no else etiket
    if h.kaynak_tip in EKSTRE_KAYNAK_ETIKET:
        return EKSTRE_KAYNAK_ETIKET[h.kaynak_tip]
    return EKSTRE_TIP_ETIKET.get(h.tip)


async def cari_ekstre(
    session: AsyncSession, cari: Cari, baslangic: date | None, bitis: date | None
) -> Ekstre:
    signed = case((CariHareket.tip == "borc", CariHareket.tutar), else_=-CariHareket.tutar)
    acilis = ZERO
    if baslangic is not None:
        acilis = Decimal(
            await session.scalar(
                select(func.coalesce(func.sum(signed), 0)).where(
                    CariHareket.cari_id == cari.id, CariHareket.tarih < _start(baslangic)
                )
            )
        )
    yuruyen = func.sum(signed).over(
        order_by=(CariHareket.tarih, CariHareket.created_at, CariHareket.id)
    ).label("yuruyen")
    stmt = select(CariHareket, yuruyen).where(CariHareket.cari_id == cari.id)
    if baslangic is not None:
        stmt = stmt.where(CariHareket.tarih >= _start(baslangic))
    if bitis is not None:
        stmt = stmt.where(CariHareket.tarih < _end(bitis))
    stmt = stmt.order_by(CariHareket.tarih, CariHareket.created_at, CariHareket.id)
    sonuc = [(h, Decimal(y)) for h, y in (await session.execute(stmt)).all()]
    rows = [h for h, _ in sonuc]
    fatura_ids = {h.kaynak_id for h in rows if h.aciklama is None and h.kaynak_id and h.kaynak_tip in FATURA_KAYNAKLARI}
    fatura_nolari: dict[uuid.UUID, str | None] = {}
    if fatura_ids:
        fatura_nolari = dict(
            (await session.execute(select(Fatura.id, Fatura.no).where(Fatura.id.in_(fatura_ids)))).all()
        )
    toplam_borc = ZERO
    toplam_alacak = ZERO
    satirlar: list[EkstreSatir] = []
    doviz_var = any(h.para_birimi != TRY for h in rows)
    for h, yuruyen_toplam in sonuc:
        borc = h.tutar if h.tip == "borc" else ZERO
        alacak = h.tutar if h.tip == "alacak" else ZERO
        bakiye = acilis + yuruyen_toplam
        toplam_borc += borc
        toplam_alacak += alacak
        dovizli = h.para_birimi != TRY
        satirlar.append(
            EkstreSatir(
                tarih=h.tarih,
                tip=h.tip,
                aciklama=_ekstre_aciklama(h, fatura_nolari),
                borc=borc,
                alacak=alacak,
                bakiye=bakiye,
                para_birimi=h.para_birimi,
                doviz_borc=(h.doviz_tutar if h.tip == "borc" else ZERO) if dovizli else None,
                doviz_alacak=(h.doviz_tutar if h.tip == "alacak" else ZERO) if dovizli else None,
                kur=h.kur if dovizli else None,
            )
        )
    kapanis = satirlar[-1].bakiye if satirlar else acilis
    return Ekstre(
        cari_id=cari.id,
        unvan=cari.unvan,
        baslangic=baslangic,
        bitis=bitis,
        acilis_bakiyesi=acilis,
        toplam_borc=toplam_borc,
        toplam_alacak=toplam_alacak,
        kapanis_bakiyesi=kapanis,
        doviz_kolonlari=doviz_var,
        satirlar=satirlar,
    )


async def cari_bakiyeler(
    session: AsyncSession, sadece_bakiyeli: bool, limit: int | None = None, offset: int = 0
) -> list[CariBakiye]:
    borc = func.coalesce(func.sum(case((CariHareket.tip == "borc", CariHareket.tutar), else_=0)), 0)
    alacak = func.coalesce(func.sum(case((CariHareket.tip == "alacak", CariHareket.tutar), else_=0)), 0)
    stmt = (
        select(Cari.id, Cari.unvan, borc.label("borc"), alacak.label("alacak"))
        .outerjoin(CariHareket, CariHareket.cari_id == Cari.id)
        .group_by(Cari.id, Cari.unvan)
        .order_by(Cari.unvan, Cari.id)
    )
    if sadece_bakiyeli:
        stmt = stmt.having(borc != alacak)
    if limit is not None:
        stmt = stmt.limit(limit).offset(offset)
    result = await session.execute(stmt)
    return [
        CariBakiye(
            cari_id=r.id,
            unvan=r.unvan,
            borc=Decimal(r.borc),
            alacak=Decimal(r.alacak),
            bakiye=Decimal(r.borc) - Decimal(r.alacak),
        )
        for r in result
    ]


async def stok_durumu(session: AsyncSession, depo_id: uuid.UUID | None = None) -> StokDurumu:
    bakiye = func.coalesce(func.sum(StokHareket.miktar), 0)
    join_on = [StokHareket.urun_id == Urun.id]
    if depo_id is not None:
        join_on.append(StokHareket.depo_id == depo_id)
    stmt = (
        select(Urun.id, Urun.kod, Urun.ad, Urun.birim, Urun.satis_fiyati, bakiye.label("bakiye"))
        .outerjoin(StokHareket, and_(*join_on))
        .where(Urun.tip == "stoklu")
        .group_by(Urun.id)
        .order_by(Urun.kod)
    )
    kirilim_stmt = (
        select(
            StokHareket.urun_id,
            Depo.id.label("depo_id"),
            Depo.kod,
            Depo.ad,
            func.sum(StokHareket.miktar).label("bakiye"),
        )
        .join(Depo, Depo.id == StokHareket.depo_id)
        .group_by(StokHareket.urun_id, Depo.id, Depo.kod, Depo.ad)
        .order_by(Depo.kod, Depo.id)
    )
    if depo_id is not None:
        kirilim_stmt = kirilim_stmt.where(StokHareket.depo_id == depo_id)
    kirilim: dict[uuid.UUID, list[StokDepoBakiye]] = {}
    for k in await session.execute(kirilim_stmt):
        kirilim.setdefault(k.urun_id, []).append(
            StokDepoBakiye(depo_id=k.depo_id, kod=k.kod, ad=k.ad, bakiye=Decimal(k.bakiye))
        )
    satirlar = [
        StokDurum(
            urun_id=r.id,
            kod=r.kod,
            ad=r.ad,
            birim=r.birim,
            bakiye=Decimal(r.bakiye),
            satis_fiyati=r.satis_fiyati,
            deger=Decimal(r.bakiye) * r.satis_fiyati,
            depolar=kirilim.get(r.id, []),
        )
        for r in await session.execute(stmt)
    ]
    return StokDurumu(
        satirlar=satirlar, toplam_deger=sum((s.deger for s in satirlar), ZERO), depo_id=depo_id
    )


async def satis_ozeti(session: AsyncSession, baslangic: date | None, bitis: date | None) -> SatisOzeti:
    ay = func.to_char(Fatura.tarih, "YYYY-MM")
    stmt = (
        select(
            Fatura.tip,
            ay.label("donem"),
            func.sum(Fatura.matrah).label("matrah"),
            func.sum(Fatura.kdv_toplam).label("kdv"),
            func.sum(Fatura.genel_toplam).label("toplam"),
        )
        .where(Fatura.durum == "onayli")
        .group_by(Fatura.tip, ay)
        .order_by(ay)
    )
    if baslangic is not None:
        stmt = stmt.where(Fatura.tarih >= baslangic)
    if bitis is not None:
        stmt = stmt.where(Fatura.tarih <= bitis)
    buckets: dict[str, list[OzetSatir]] = {"satis": [], "alis": []}
    for r in await session.execute(stmt):
        buckets[r.tip].append(
            OzetSatir(donem=r.donem, matrah=r.matrah, kdv=r.kdv, toplam=r.toplam)
        )

    def build(items: list[OzetSatir]) -> TipOzet:
        return TipOzet(
            matrah=sum((i.matrah for i in items), ZERO),
            kdv=sum((i.kdv for i in items), ZERO),
            toplam=sum((i.toplam for i in items), ZERO),
            aylik=items,
        )

    return SatisOzeti(
        baslangic=baslangic, bitis=bitis, satis=build(buckets["satis"]), alis=build(buckets["alis"])
    )


async def kasa_ozeti(session: AsyncSession) -> KasaOzeti:
    signed = case((HesapHareket.tip == "giris", HesapHareket.tutar), else_=-HesapHareket.tutar)
    bakiye = func.coalesce(func.sum(signed), 0)
    stmt = (
        select(Hesap.id, Hesap.ad, Hesap.tip, Hesap.para_birimi, bakiye.label("bakiye"))
        .outerjoin(HesapHareket, HesapHareket.hesap_id == Hesap.id)
        .group_by(Hesap.id)
        .order_by(Hesap.ad, Hesap.id)
    )
    hesaplar = [
        KasaHesapBakiye(
            hesap_id=r.id, ad=r.ad, tip=r.tip, para_birimi=r.para_birimi, bakiye=Decimal(r.bakiye)
        )
        for r in await session.execute(stmt)
    ]
    toplamlar: dict[str, Decimal] = {}
    for h in hesaplar:
        toplamlar[h.para_birimi] = toplamlar.get(h.para_birimi, ZERO) + h.bakiye
    return KasaOzeti(
        hesaplar=hesaplar,
        toplamlar=[ParaBirimiToplam(para_birimi=k, toplam=v) for k, v in sorted(toplamlar.items())],
    )
