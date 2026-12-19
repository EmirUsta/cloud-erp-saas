from __future__ import annotations

import hashlib
import uuid
from collections import Counter
from datetime import datetime, time, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.banka.matcher import CariAday, Eslestirici, FaturaAday, Oneri
from app.modules.banka.models import EkstreIcerik, EkstreSatir
from app.modules.banka.parser import ParsedRow
from app.modules.cari.models import Cari
from app.modules.fatura.models import Fatura
from app.modules.kasa import service as kasa_service
from app.modules.kasa.models import Hesap


class NotFoundError(Exception):
    pass


class DuplicateFileError(Exception):
    pass


class StateError(Exception):
    pass


class ValidationFailure(Exception):
    pass


def file_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dedupe_key(hesap_id: uuid.UUID, row: ParsedRow, occurrence: int) -> str:
    raw = "\x1f".join(
        [
            str(hesap_id),
            row.tarih.isoformat(),
            format(row.tutar.normalize(), "f"),
            row.aciklama,
            row.referans or "",
            str(occurrence),
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


async def load_adaylar(session: AsyncSession) -> tuple[list[CariAday], list[FaturaAday]]:
    cariler = [
        CariAday(c.id, c.unvan, c.vergi_no) for c in (await session.scalars(select(Cari))).all()
    ]
    faturalar = [
        FaturaAday(f.id, f.no, f.cari_id, f.tip, f.genel_toplam)
        for f in (
            await session.scalars(
                select(Fatura).where(Fatura.durum == "onayli", Fatura.no.is_not(None))
            )
        ).all()
    ]
    return cariler, faturalar


async def ekstre_yukle(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    hesap_id: uuid.UUID,
    dosya_adi: str,
    data: bytes,
    rows: list[ParsedRow],
) -> tuple[EkstreIcerik, int, int, int]:
    if await session.get(Hesap, hesap_id) is None:
        raise NotFoundError("Hesap bulunamadı")
    digest = file_hash(data)
    mevcut = await session.scalar(
        select(EkstreIcerik.id).where(
            EkstreIcerik.hesap_id == hesap_id, EkstreIcerik.dosya_hash == digest
        )
    )
    if mevcut is not None:
        raise DuplicateFileError("Bu dosya bu hesaba zaten yüklenmiş")
    icerik = EkstreIcerik(
        tenant_id=tenant_id,
        hesap_id=hesap_id,
        dosya_adi=dosya_adi[:255],
        dosya_hash=digest,
        satir_sayisi=len(rows),
    )
    session.add(icerik)
    await session.flush()

    cariler, faturalar = await load_adaylar(session)
    eslestirici = Eslestirici(cariler, faturalar)
    sayac: Counter[tuple] = Counter()
    eklenen = 0
    onerili = 0
    for row in rows:
        kimlik = (row.tarih, row.tutar, row.aciklama, row.referans)
        occ = sayac[kimlik]
        sayac[kimlik] += 1
        oneri = eslestirici.eslestir(row.aciklama, row.referans, row.tutar)
        stmt = (
            pg_insert(EkstreSatir)
            .values(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                icerik_id=icerik.id,
                hesap_id=hesap_id,
                tarih=row.tarih,
                aciklama=row.aciklama,
                tutar=row.tutar,
                bakiye=row.bakiye,
                referans=row.referans,
                durum="bekliyor",
                onerilen_cari_id=oneri.cari_id,
                onerilen_fatura_id=oneri.fatura_id,
                guven=oneri.guven,
                dedupe_key=dedupe_key(hesap_id, row, occ),
            )
            .on_conflict_do_nothing(constraint="uq_banka_satir_dedupe")
            .returning(EkstreSatir.id)
        )
        if (await session.execute(stmt)).scalar_one_or_none() is not None:
            eklenen += 1
            if oneri.cari_id is not None:
                onerili += 1
    return icerik, eklenen, len(rows) - eklenen, onerili


async def _load_satir(session: AsyncSession, satir_id: uuid.UUID) -> EkstreSatir:
    satir = await session.scalar(
        select(EkstreSatir).where(EkstreSatir.id == satir_id).with_for_update()
    )
    if satir is None:
        raise NotFoundError("Satır bulunamadı")
    return satir


async def onayla(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    satir_id: uuid.UUID,
    cari_id: uuid.UUID,
    fatura_id: uuid.UUID | None = None,
) -> EkstreSatir:
    satir = await _load_satir(session, satir_id)
    if satir.durum != "bekliyor":
        raise StateError("Satır zaten işlenmiş")
    if fatura_id is not None:
        fatura = await session.get(Fatura, fatura_id)
        if fatura is None:
            raise NotFoundError("Fatura bulunamadı")
        if fatura.cari_id != cari_id:
            raise ValidationFailure("Fatura seçilen cariye ait değil")
    tarih = datetime.combine(satir.tarih, time(0, 0), tzinfo=timezone.utc)
    aciklama = satir.aciklama or None
    try:
        if satir.tutar > 0:
            hareket = await kasa_service.tahsilat(
                session, tenant_id, satir.hesap_id, cari_id, satir.tutar, tarih, aciklama
            )
        else:
            hareket = await kasa_service.odeme(
                session, tenant_id, satir.hesap_id, cari_id, -satir.tutar, tarih, aciklama
            )
    except kasa_service.NotFoundError as exc:
        raise NotFoundError(str(exc))
    except ValueError as exc:
        raise ValidationFailure(str(exc))
    satir.durum = "eslesti"
    satir.kasa_hareket_id = hareket.id
    if fatura_id is not None:
        satir.onerilen_fatura_id = fatura_id
    satir.onerilen_cari_id = cari_id
    await session.flush()
    return satir


async def yoksay(session: AsyncSession, satir_id: uuid.UUID) -> EkstreSatir:
    satir = await _load_satir(session, satir_id)
    if satir.durum != "bekliyor":
        raise StateError("Satır zaten işlenmiş")
    satir.durum = "yok_sayildi"
    await session.flush()
    return satir


async def toplu_onayla(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    esik: Decimal,
    hesap_id: uuid.UUID | None = None,
) -> list[tuple[uuid.UUID, EkstreSatir | None, str | None]]:
    stmt = (
        select(EkstreSatir.id)
        .where(
            EkstreSatir.durum == "bekliyor",
            EkstreSatir.onerilen_cari_id.is_not(None),
            EkstreSatir.guven >= esik,
        )
        .order_by(EkstreSatir.tarih, EkstreSatir.created_at, EkstreSatir.id)
    )
    if hesap_id is not None:
        stmt = stmt.where(EkstreSatir.hesap_id == hesap_id)
    ids = list((await session.scalars(stmt)).all())
    sonuc: list[tuple[uuid.UUID, EkstreSatir | None, str | None]] = []
    for sid in ids:
        try:
            async with session.begin_nested():
                satir = await _load_satir(session, sid)
                if satir.onerilen_cari_id is None:
                    raise StateError("Öneri yok")
                done = await onayla(
                    session, tenant_id, sid, satir.onerilen_cari_id, satir.onerilen_fatura_id
                )
            sonuc.append((sid, done, None))
        except (
            NotFoundError,
            StateError,
            ValidationFailure,
            IntegrityError,
        ) as exc:
            sonuc.append((sid, None, str(exc)))
    return sonuc
