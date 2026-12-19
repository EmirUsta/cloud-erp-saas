from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from pydantic import BaseModel
from sqlalchemy import and_, case, false, func, select, true
from sqlalchemy.sql.elements import ColumnElement
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.muhasebe.models import MuhasebeHesap, YevmiyeFis, YevmiyeKalem
from app.modules.muhasebe.service import hesap_getir

ZERO = Decimal("0")
BORC_NORMAL_TIPLER = frozenset({"varlik", "gider", "maliyet"})
GRUP_ADLARI: dict[str, str] = {
    "1": "Dönen Varlıklar",
    "2": "Duran Varlıklar",
    "3": "Kısa Vadeli Yabancı Kaynaklar",
    "4": "Uzun Vadeli Yabancı Kaynaklar",
    "5": "Özkaynaklar",
    "6": "Gelir Tablosu Hesapları",
    "7": "Maliyet Hesapları",
    "8": "Serbest Bölüm",
    "9": "Nazım Hesaplar",
}


class MizanSatir(BaseModel):
    hesap_kod: str
    hesap_ad: str
    hesap_tip: str
    acilis_borc: Decimal
    acilis_alacak: Decimal
    donem_borc: Decimal
    donem_alacak: Decimal
    kapanis_borc: Decimal
    kapanis_alacak: Decimal


class MizanToplam(BaseModel):
    acilis_borc: Decimal
    acilis_alacak: Decimal
    donem_borc: Decimal
    donem_alacak: Decimal
    kapanis_borc: Decimal
    kapanis_alacak: Decimal


class MizanRapor(BaseModel):
    baslangic: date | None
    bitis: date | None
    tum: bool
    satirlar: list[MizanSatir]
    toplam: MizanToplam
    dengeli: bool


class DefterSatir(BaseModel):
    tarih: date
    yil: int
    fis_no: int
    fis_id: uuid.UUID
    aciklama: str | None
    kaynak_tip: str
    borc: Decimal
    alacak: Decimal
    bakiye: Decimal
    bakiye_yonu: str


class DefterKebir(BaseModel):
    hesap_kod: str
    hesap_ad: str
    hesap_tip: str
    normal_bakiye: str
    bakiye_formulu: str
    baslangic: date | None
    bitis: date | None
    acilis_bakiyesi: Decimal
    acilis_yonu: str
    toplam_borc: Decimal
    toplam_alacak: Decimal
    kapanis_bakiyesi: Decimal
    kapanis_yonu: str
    satirlar: list[DefterSatir]


class YevmiyeKalemOut(BaseModel):
    sira: int
    hesap_kod: str
    hesap_ad: str
    borc: Decimal
    alacak: Decimal
    aciklama: str | None


class YevmiyeFisOut(BaseModel):
    id: uuid.UUID
    yil: int
    fis_no: int
    tarih: date
    aciklama: str | None
    kaynak_tip: str
    ters_fis_id: uuid.UUID | None
    kalemler: list[YevmiyeKalemOut]
    toplam_borc: Decimal
    toplam_alacak: Decimal


class YevmiyeRapor(BaseModel):
    baslangic: date | None
    bitis: date | None
    fisler: list[YevmiyeFisOut]
    toplam_borc: Decimal
    toplam_alacak: Decimal
    dengeli: bool


class GrupOzet(BaseModel):
    grup: str
    ad: str
    hesap_sayisi: int
    borc: Decimal
    alacak: Decimal
    bakiye: Decimal
    bakiye_yonu: str


class HesapOzeti(BaseModel):
    gruplar: list[GrupOzet]
    toplam_borc: Decimal
    toplam_alacak: Decimal
    dengeli: bool


def _tarih_kosulu(baslangic: date | None, bitis: date | None) -> ColumnElement[bool]:
    kosullar: list[ColumnElement[bool]] = [true()]
    if baslangic is not None:
        kosullar.append(YevmiyeFis.tarih >= baslangic)
    if bitis is not None:
        kosullar.append(YevmiyeFis.tarih <= bitis)
    return and_(*kosullar)


def _acilis_kosulu(baslangic: date | None) -> ColumnElement[bool]:
    return YevmiyeFis.tarih < baslangic if baslangic is not None else false()


def _bitis_kosulu(bitis: date | None) -> ColumnElement[bool]:
    return YevmiyeFis.tarih <= bitis if bitis is not None else true()


def _borc_alacak(net: Decimal) -> tuple[Decimal, Decimal]:
    if net > ZERO:
        return net, ZERO
    return ZERO, -net


def _net_yon(bakiye: Decimal) -> str:
    if bakiye == ZERO:
        return "sifir"
    return "borc" if bakiye > ZERO else "alacak"


def _normal_yon(tutar: Decimal, normal: str) -> str:
    if tutar == ZERO:
        return "sifir"
    if tutar > ZERO:
        return normal
    return "alacak" if normal == "borc" else "borc"


async def mizan(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    baslangic: date | None,
    bitis: date | None,
    tum: bool,
) -> MizanRapor:
    donem = _tarih_kosulu(baslangic, bitis)
    acilis_sum = func.coalesce(
        func.sum(case((_acilis_kosulu(baslangic), YevmiyeKalem.borc - YevmiyeKalem.alacak), else_=ZERO)),
        ZERO,
    )
    donem_borc = func.coalesce(func.sum(case((donem, YevmiyeKalem.borc), else_=ZERO)), ZERO)
    donem_alacak = func.coalesce(func.sum(case((donem, YevmiyeKalem.alacak), else_=ZERO)), ZERO)
    hareket = func.count(case((_bitis_kosulu(bitis), YevmiyeKalem.id)))
    rows = (
        await session.execute(
            select(
                MuhasebeHesap.kod,
                MuhasebeHesap.ad,
                MuhasebeHesap.tip,
                acilis_sum,
                donem_borc,
                donem_alacak,
                hareket,
            )
            .select_from(MuhasebeHesap)
            .outerjoin(
                YevmiyeKalem,
                and_(YevmiyeKalem.hesap_id == MuhasebeHesap.id, YevmiyeKalem.tenant_id == tenant_id),
            )
            .outerjoin(
                YevmiyeFis,
                and_(YevmiyeFis.id == YevmiyeKalem.fis_id, YevmiyeFis.tenant_id == tenant_id),
            )
            .where(MuhasebeHesap.tenant_id == tenant_id)
            .group_by(MuhasebeHesap.id, MuhasebeHesap.kod, MuhasebeHesap.ad, MuhasebeHesap.tip)
            .order_by(MuhasebeHesap.kod)
        )
    ).all()

    satirlar: list[MizanSatir] = []
    for kod, ad, tip, acilis_net, d_borc, d_alacak, hareket_sayisi in rows:
        if not tum and hareket_sayisi == 0:
            continue
        acilis_net = Decimal(acilis_net)
        kapanis_net = acilis_net + Decimal(d_borc) - Decimal(d_alacak)
        a_borc, a_alacak = _borc_alacak(acilis_net)
        k_borc, k_alacak = _borc_alacak(kapanis_net)
        satirlar.append(
            MizanSatir(
                hesap_kod=kod,
                hesap_ad=ad,
                hesap_tip=tip,
                acilis_borc=a_borc,
                acilis_alacak=a_alacak,
                donem_borc=Decimal(d_borc),
                donem_alacak=Decimal(d_alacak),
                kapanis_borc=k_borc,
                kapanis_alacak=k_alacak,
            )
        )

    toplam = MizanToplam(
        acilis_borc=sum((s.acilis_borc for s in satirlar), ZERO),
        acilis_alacak=sum((s.acilis_alacak for s in satirlar), ZERO),
        donem_borc=sum((s.donem_borc for s in satirlar), ZERO),
        donem_alacak=sum((s.donem_alacak for s in satirlar), ZERO),
        kapanis_borc=sum((s.kapanis_borc for s in satirlar), ZERO),
        kapanis_alacak=sum((s.kapanis_alacak for s in satirlar), ZERO),
    )
    dengeli = (
        toplam.acilis_borc == toplam.acilis_alacak
        and toplam.donem_borc == toplam.donem_alacak
        and toplam.kapanis_borc == toplam.kapanis_alacak
    )
    return MizanRapor(
        baslangic=baslangic,
        bitis=bitis,
        tum=tum,
        satirlar=satirlar,
        toplam=toplam,
        dengeli=dengeli,
    )


async def defter_kebir(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    hesap_kod: str,
    baslangic: date | None,
    bitis: date | None,
) -> DefterKebir:
    hesap = await hesap_getir(session, tenant_id, hesap_kod)
    normal = "borc" if hesap.tip in BORC_NORMAL_TIPLER else "alacak"
    isaret = 1 if normal == "borc" else -1

    acilis_ham = await session.scalar(
        select(func.coalesce(func.sum(YevmiyeKalem.borc - YevmiyeKalem.alacak), ZERO))
        .select_from(YevmiyeKalem)
        .join(YevmiyeFis, YevmiyeFis.id == YevmiyeKalem.fis_id)
        .where(
            YevmiyeKalem.tenant_id == tenant_id,
            YevmiyeKalem.hesap_id == hesap.id,
            YevmiyeFis.tenant_id == tenant_id,
            _acilis_kosulu(baslangic),
        )
    )
    acilis = isaret * Decimal(acilis_ham)

    hareketler = (
        await session.execute(
            select(
                YevmiyeFis.tarih,
                YevmiyeFis.yil,
                YevmiyeFis.fis_no,
                YevmiyeFis.id,
                YevmiyeFis.aciklama,
                YevmiyeFis.kaynak_tip,
                YevmiyeKalem.borc,
                YevmiyeKalem.alacak,
            )
            .select_from(YevmiyeFis)
            .join(YevmiyeKalem, YevmiyeKalem.fis_id == YevmiyeFis.id)
            .where(
                YevmiyeFis.tenant_id == tenant_id,
                YevmiyeKalem.tenant_id == tenant_id,
                YevmiyeKalem.hesap_id == hesap.id,
                _tarih_kosulu(baslangic, bitis),
            )
            .order_by(YevmiyeFis.tarih, YevmiyeFis.yil, YevmiyeFis.fis_no, YevmiyeKalem.sira)
        )
    ).all()

    bakiye = acilis
    satirlar: list[DefterSatir] = []
    toplam_borc = ZERO
    toplam_alacak = ZERO
    for tarih, yil, fis_no, fis_id, aciklama, kaynak_tip, borc, alacak in hareketler:
        borc = Decimal(borc)
        alacak = Decimal(alacak)
        toplam_borc += borc
        toplam_alacak += alacak
        bakiye += isaret * (borc - alacak)
        satirlar.append(
            DefterSatir(
                tarih=tarih,
                yil=yil,
                fis_no=fis_no,
                fis_id=fis_id,
                aciklama=aciklama,
                kaynak_tip=kaynak_tip,
                borc=borc,
                alacak=alacak,
                bakiye=bakiye,
                bakiye_yonu=_normal_yon(bakiye, normal),
            )
        )

    return DefterKebir(
        hesap_kod=hesap.kod,
        hesap_ad=hesap.ad,
        hesap_tip=hesap.tip,
        normal_bakiye=normal,
        bakiye_formulu="borc-alacak" if normal == "borc" else "alacak-borc",
        baslangic=baslangic,
        bitis=bitis,
        acilis_bakiyesi=acilis,
        acilis_yonu=_normal_yon(acilis, normal),
        toplam_borc=toplam_borc,
        toplam_alacak=toplam_alacak,
        kapanis_bakiyesi=bakiye,
        kapanis_yonu=_normal_yon(bakiye, normal),
        satirlar=satirlar,
    )


async def yevmiye(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    baslangic: date | None,
    bitis: date | None,
) -> YevmiyeRapor:
    fisler = (
        await session.scalars(
            select(YevmiyeFis)
            .where(YevmiyeFis.tenant_id == tenant_id, _tarih_kosulu(baslangic, bitis))
            .order_by(YevmiyeFis.yil, YevmiyeFis.fis_no)
        )
    ).all()

    cikti: list[YevmiyeFisOut] = []
    for fis in fisler:
        kalemler = [
            YevmiyeKalemOut(
                sira=k.sira,
                hesap_kod=k.hesap.kod,
                hesap_ad=k.hesap.ad,
                borc=k.borc,
                alacak=k.alacak,
                aciklama=k.aciklama,
            )
            for k in fis.kalemler
        ]
        cikti.append(
            YevmiyeFisOut(
                id=fis.id,
                yil=fis.yil,
                fis_no=fis.fis_no,
                tarih=fis.tarih,
                aciklama=fis.aciklama,
                kaynak_tip=fis.kaynak_tip,
                ters_fis_id=fis.ters_fis_id,
                kalemler=kalemler,
                toplam_borc=sum((k.borc for k in kalemler), ZERO),
                toplam_alacak=sum((k.alacak for k in kalemler), ZERO),
            )
        )

    toplam_borc = sum((f.toplam_borc for f in cikti), ZERO)
    toplam_alacak = sum((f.toplam_alacak for f in cikti), ZERO)
    return YevmiyeRapor(
        baslangic=baslangic,
        bitis=bitis,
        fisler=cikti,
        toplam_borc=toplam_borc,
        toplam_alacak=toplam_alacak,
        dengeli=toplam_borc == toplam_alacak,
    )


async def hesap_ozeti(session: AsyncSession, tenant_id: uuid.UUID) -> HesapOzeti:
    grup = func.substr(MuhasebeHesap.kod, 1, 1)
    rows = (
        await session.execute(
            select(
                grup,
                func.count(MuhasebeHesap.id.distinct()),
                func.coalesce(func.sum(YevmiyeKalem.borc), ZERO),
                func.coalesce(func.sum(YevmiyeKalem.alacak), ZERO),
            )
            .select_from(MuhasebeHesap)
            .outerjoin(
                YevmiyeKalem,
                and_(YevmiyeKalem.hesap_id == MuhasebeHesap.id, YevmiyeKalem.tenant_id == tenant_id),
            )
            .where(MuhasebeHesap.tenant_id == tenant_id)
            .group_by(grup)
        )
    ).all()
    veri = {g: (int(n), Decimal(b), Decimal(a)) for g, n, b, a in rows}

    gruplar: list[GrupOzet] = []
    for g in sorted(set(GRUP_ADLARI) | set(veri)):
        n, b, a = veri.get(g, (0, ZERO, ZERO))
        bakiye = b - a
        gruplar.append(
            GrupOzet(
                grup=g,
                ad=GRUP_ADLARI.get(g, "Diğer"),
                hesap_sayisi=n,
                borc=b,
                alacak=a,
                bakiye=bakiye,
                bakiye_yonu=_net_yon(bakiye),
            )
        )

    toplam_borc = sum((x.borc for x in gruplar), ZERO)
    toplam_alacak = sum((x.alacak for x in gruplar), ZERO)
    return HesapOzeti(
        gruplar=gruplar,
        toplam_borc=toplam_borc,
        toplam_alacak=toplam_alacak,
        dengeli=toplam_borc == toplam_alacak,
    )
