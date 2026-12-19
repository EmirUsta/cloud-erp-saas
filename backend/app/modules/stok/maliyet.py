from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.money import ZERO, round_amount, round_unit_price
from app.modules.fatura.models import Fatura
from app.modules.muhasebe.models import StokMaliyetHareketi
from app.modules.stok.models import StokHareket, Urun

GIRIS = "giris"
CIKIS = "cikis"
KAYNAK_FATURA = "fatura"
KAYNAK_FATURA_IPTAL = "fatura_iptal"
ONAYLI = "onayli"


@dataclass(frozen=True)
class MaliyetDurumu:
    miktar: Decimal = ZERO
    deger: Decimal = ZERO

    @property
    def ortalama(self) -> Decimal | None:
        if self.miktar <= ZERO:
            return None
        return self.deger / self.miktar


def girdi(durum: MaliyetDurumu, miktar: Decimal, tutar: Decimal) -> MaliyetDurumu:
    if durum.miktar > ZERO:
        return MaliyetDurumu(durum.miktar + miktar, durum.deger + tutar)
    return MaliyetDurumu(miktar, tutar)


def cikis(durum: MaliyetDurumu, miktar: Decimal) -> tuple[MaliyetDurumu, Decimal, Decimal]:
    maliyetli = min(miktar, durum.miktar) if durum.miktar > ZERO else ZERO
    maliyetsiz = miktar - maliyetli
    if maliyetli == ZERO:
        tutar = ZERO
    elif maliyetli == durum.miktar:
        tutar = round_amount(durum.deger)
    else:
        tutar = round_amount(durum.deger * maliyetli / durum.miktar)
    kalan = durum.miktar - miktar
    if kalan <= ZERO:
        return MaliyetDurumu(), tutar, maliyetsiz
    return MaliyetDurumu(kalan, max(durum.deger - tutar, ZERO)), tutar, maliyetsiz


def iptal_cikis(durum: MaliyetDurumu, miktar: Decimal, tutar: Decimal) -> MaliyetDurumu:
    kalan = durum.miktar - miktar
    if kalan <= ZERO:
        return MaliyetDurumu()
    return MaliyetDurumu(kalan, max(durum.deger - tutar, ZERO))


class _Defter:
    def __init__(self, session: AsyncSession, tenant_id: uuid.UUID) -> None:
        self._session = session
        self._tenant_id = tenant_id
        self._durumlar: dict[uuid.UUID, MaliyetDurumu] = {}

    async def durum(self, urun_id: uuid.UUID) -> MaliyetDurumu:
        if urun_id not in self._durumlar:
            son = (
                await self._session.execute(
                    select(StokMaliyetHareketi.miktar_sonra, StokMaliyetHareketi.deger_sonra)
                    .where(
                        StokMaliyetHareketi.tenant_id == self._tenant_id,
                        StokMaliyetHareketi.urun_id == urun_id,
                    )
                    .order_by(StokMaliyetHareketi.seq.desc())
                    .limit(1)
                )
            ).first()
            self._durumlar[urun_id] = (
                MaliyetDurumu() if son is None else MaliyetDurumu(son.miktar_sonra, son.deger_sonra)
            )
        return self._durumlar[urun_id]

    async def yaz(
        self,
        *,
        urun_id: uuid.UUID,
        satir_id: uuid.UUID,
        tip: str,
        kaynak_tip: str,
        kaynak_id: uuid.UUID,
        miktar: Decimal,
        tutar: Decimal,
        maliyetsiz_miktar: Decimal,
        yeni: MaliyetDurumu,
    ) -> None:
        self._session.add(
            StokMaliyetHareketi(
                tenant_id=self._tenant_id,
                urun_id=urun_id,
                satir_id=satir_id,
                tip=tip,
                kaynak_tip=kaynak_tip,
                kaynak_id=kaynak_id,
                miktar=miktar,
                tutar=tutar,
                maliyetsiz_miktar=maliyetsiz_miktar,
                miktar_sonra=yeni.miktar,
                deger_sonra=yeni.deger,
            )
        )
        await self._session.flush()
        self._durumlar[urun_id] = yeni


async def _girdi_kaydet(
    defter: _Defter,
    urun_id: uuid.UUID,
    satir_id: uuid.UUID,
    miktar: Decimal,
    tutar: Decimal,
    kaynak_tip: str,
    kaynak_id: uuid.UUID,
) -> None:
    yeni = girdi(await defter.durum(urun_id), miktar, tutar)
    await defter.yaz(
        urun_id=urun_id,
        satir_id=satir_id,
        tip=GIRIS,
        kaynak_tip=kaynak_tip,
        kaynak_id=kaynak_id,
        miktar=miktar,
        tutar=tutar,
        maliyetsiz_miktar=ZERO,
        yeni=yeni,
    )


async def _cikis_kaydet(
    defter: _Defter,
    urun_id: uuid.UUID,
    satir_id: uuid.UUID,
    miktar: Decimal,
    kaynak_tip: str,
    kaynak_id: uuid.UUID,
) -> Decimal:
    yeni, tutar, maliyetsiz = cikis(await defter.durum(urun_id), miktar)
    await defter.yaz(
        urun_id=urun_id,
        satir_id=satir_id,
        tip=CIKIS,
        kaynak_tip=kaynak_tip,
        kaynak_id=kaynak_id,
        miktar=miktar,
        tutar=tutar,
        maliyetsiz_miktar=maliyetsiz,
        yeni=yeni,
    )
    return tutar


async def _hizmet_urun_idleri(
    session: AsyncSession, tenant_id: uuid.UUID, urun_idleri: set[uuid.UUID]
) -> set[uuid.UUID]:
    if not urun_idleri:
        return set()
    rows = await session.scalars(
        select(Urun.id).where(
            Urun.tenant_id == tenant_id,
            Urun.id.in_(urun_idleri),
            Urun.tip == "hizmet",
        )
    )
    return set(rows.all())


async def onay_kaydet(session: AsyncSession, tenant_id: uuid.UUID, fatura: Fatura) -> Decimal:
    defter = _Defter(session, tenant_id)
    smm = ZERO
    hizmet_idleri = await _hizmet_urun_idleri(
        session,
        tenant_id,
        {satir.urun_id for satir in fatura.satirlar if satir.urun_id is not None},
    )
    for satir in fatura.satirlar:
        if satir.urun_id is None or satir.urun_id in hizmet_idleri:
            continue
        if fatura.tip == "satis":
            smm += await _cikis_kaydet(
                defter, satir.urun_id, satir.id, satir.miktar, KAYNAK_FATURA, fatura.id
            )
            continue
        if satir.matrah_tl is None:
            raise ValueError("Alış satırının TL tutarı hesaplanmamış")
        await _girdi_kaydet(
            defter, satir.urun_id, satir.id, satir.miktar, satir.matrah_tl, KAYNAK_FATURA, fatura.id
        )
    return smm


async def iptal_kaydet(session: AsyncSession, tenant_id: uuid.UUID, fatura: Fatura) -> None:
    rows = (
        await session.scalars(
            select(StokMaliyetHareketi)
            .where(
                StokMaliyetHareketi.tenant_id == tenant_id,
                StokMaliyetHareketi.kaynak_tip == KAYNAK_FATURA,
                StokMaliyetHareketi.kaynak_id == fatura.id,
            )
            .order_by(StokMaliyetHareketi.seq.desc())
        )
    ).all()
    defter = _Defter(session, tenant_id)
    for row in rows:
        durum = await defter.durum(row.urun_id)
        if row.tip == GIRIS:
            yeni = iptal_cikis(durum, row.miktar, row.tutar)
            ters_tip = CIKIS
        else:
            yeni = girdi(durum, row.miktar, row.tutar)
            ters_tip = GIRIS
        await defter.yaz(
            urun_id=row.urun_id,
            satir_id=row.satir_id,
            tip=ters_tip,
            kaynak_tip=KAYNAK_FATURA_IPTAL,
            kaynak_id=fatura.id,
            miktar=row.miktar,
            tutar=row.tutar,
            maliyetsiz_miktar=ZERO,
            yeni=yeni,
        )


async def fatura_smm_tutari(session: AsyncSession, tenant_id: uuid.UUID, fatura_id: uuid.UUID) -> Decimal:
    toplam = await session.scalar(
        select(func.coalesce(func.sum(StokMaliyetHareketi.tutar), 0)).where(
            StokMaliyetHareketi.tenant_id == tenant_id,
            StokMaliyetHareketi.kaynak_tip == KAYNAK_FATURA,
            StokMaliyetHareketi.kaynak_id == fatura_id,
            StokMaliyetHareketi.tip == CIKIS,
        )
    )
    return Decimal(toplam)


@dataclass(frozen=True)
class StokMaliyetSatiri:
    urun: Urun
    miktar: Decimal
    ortalama_maliyet: Decimal | None
    stok_degeri: Decimal


async def stok_maliyet_raporu(session: AsyncSession, tenant_id: uuid.UUID) -> list[StokMaliyetSatiri]:
    bakiye_rows = await session.execute(
        select(StokHareket.urun_id, func.sum(StokHareket.miktar))
        .where(StokHareket.tenant_id == tenant_id)
        .group_by(StokHareket.urun_id)
    )
    bakiye = {row[0]: Decimal(row[1]) for row in bakiye_rows}
    son_seq = (
        select(
            StokMaliyetHareketi.urun_id.label("urun_id"),
            func.max(StokMaliyetHareketi.seq).label("son_seq"),
        )
        .where(StokMaliyetHareketi.tenant_id == tenant_id)
        .group_by(StokMaliyetHareketi.urun_id)
        .subquery()
    )
    son_rows = await session.execute(
        select(
            StokMaliyetHareketi.urun_id,
            StokMaliyetHareketi.miktar_sonra,
            StokMaliyetHareketi.deger_sonra,
        ).join(
            son_seq,
            and_(
                StokMaliyetHareketi.urun_id == son_seq.c.urun_id,
                StokMaliyetHareketi.seq == son_seq.c.son_seq,
            ),
        )
    )
    son = {row.urun_id: MaliyetDurumu(row.miktar_sonra, row.deger_sonra) for row in son_rows}
    urunler = (
        await session.scalars(
            select(Urun)
            .where(Urun.tenant_id == tenant_id, Urun.tip == "stoklu")
            .order_by(Urun.kod, Urun.id)
        )
    ).all()
    satirlar: list[StokMaliyetSatiri] = []
    for urun in urunler:
        miktar = bakiye.get(urun.id, ZERO)
        durum = son.get(urun.id)
        if miktar == ZERO and durum is None:
            continue
        ortalama = durum.ortalama if durum is not None else None
        satirlar.append(
            StokMaliyetSatiri(
                urun=urun,
                miktar=miktar,
                ortalama_maliyet=round_unit_price(ortalama) if ortalama is not None else None,
                stok_degeri=round_amount(durum.deger) if durum is not None else ZERO,
            )
        )
    return satirlar


@dataclass(frozen=True)
class MaliyetsizCikis:
    fatura: Fatura
    urun: Urun
    miktar: Decimal
    maliyetsiz_miktar: Decimal
    tarih: date


async def maliyetsiz_cikislar(session: AsyncSession, tenant_id: uuid.UUID) -> list[MaliyetsizCikis]:
    rows = (
        await session.execute(
            select(StokMaliyetHareketi, Fatura, Urun)
            .join(Fatura, Fatura.id == StokMaliyetHareketi.kaynak_id)
            .join(Urun, Urun.id == StokMaliyetHareketi.urun_id)
            .where(
                StokMaliyetHareketi.tenant_id == tenant_id,
                StokMaliyetHareketi.kaynak_tip == KAYNAK_FATURA,
                StokMaliyetHareketi.tip == CIKIS,
                StokMaliyetHareketi.maliyetsiz_miktar > ZERO,
                Urun.tip == "stoklu",
                Fatura.tenant_id == tenant_id,
                Fatura.durum == ONAYLI,
            )
            .order_by(Fatura.tarih, Fatura.no, StokMaliyetHareketi.seq)
        )
    ).all()
    return [
        MaliyetsizCikis(
            fatura=fatura,
            urun=urun,
            miktar=hareket.miktar,
            maliyetsiz_miktar=hareket.maliyetsiz_miktar,
            tarih=fatura.tarih,
        )
        for hareket, fatura, urun in rows
    ]
