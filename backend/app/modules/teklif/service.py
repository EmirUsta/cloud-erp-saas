from __future__ import annotations

import base64
import uuid
from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import kuyruk
from app.core.hatalar import FirmaProfiliEksik
from app.core.zaman import bugun_istanbul
from app.domain.money import ZERO
from app.domain.tax import DiscountType, LineInput, LineTotals, compute_document, compute_line
from app.modules.cari.models import Cari
from app.modules.efatura.models import FirmaProfili
from app.modules.fatura import service as fatura_service
from app.modules.fatura.models import FaturaSatir
from app.modules.fatura.schemas import TarafBilgi
from app.modules.fatura_belge.pdf import PDF_MIME
from app.modules.stok.models import Urun
from app.modules.teklif.models import Teklif, TeklifSatir, TeklifSayac
from app.modules.teklif.schemas import TeklifCreate, TeklifOut, TeklifSatirIn, TeklifUpdate

PREFIX = "TKL"


class NotFoundError(Exception):
    pass


class StateError(Exception):
    pass


class ValidationFailure(Exception):
    pass


async def _urunleri_yukle(
    session: AsyncSession, tenant_id: uuid.UUID, items: Sequence[TeklifSatirIn]
) -> dict[uuid.UUID, Urun]:
    ids = {item.urun_id for item in items if item.urun_id is not None}
    if not ids:
        return {}
    rows = (
        await session.scalars(select(Urun).where(Urun.tenant_id == tenant_id, Urun.id.in_(ids)))
    ).all()
    urunler = {urun.id: urun for urun in rows}
    if len(urunler) != len(ids):
        raise ValidationFailure("Ürün bulunamadı")
    return urunler


async def _satirlar_hesapla(
    session: AsyncSession, tenant_id: uuid.UUID, items: Sequence[TeklifSatirIn]
) -> list[tuple[TeklifSatir, LineTotals]]:
    urunler = await _urunleri_yukle(session, tenant_id, items)
    sonuc: list[tuple[TeklifSatir, LineTotals]] = []
    for i, item in enumerate(items):
        urun = urunler.get(item.urun_id) if item.urun_id is not None else None
        aciklama = item.aciklama
        if urun is not None and not (aciklama or "").strip():
            aciklama = urun.ad
        kdv_orani = item.kdv_orani
        if kdv_orani is None:
            if urun is None:
                raise ValidationFailure("kdv_orani zorunlu (urun_id verilmediğinde)")
            kdv_orani = urun.kdv_orani
        if item.iskonto_orani is not None:
            dtype, dval = DiscountType.PERCENT, item.iskonto_orani
        else:
            dtype, dval = DiscountType.NONE, ZERO
        try:
            totals = compute_line(
                LineInput(
                    quantity=item.miktar,
                    unit_price=item.birim_fiyat,
                    kdv_rate=Decimal(kdv_orani),
                    discount_type=dtype,
                    discount_value=dval,
                )
            )
        except ValueError as exc:
            raise ValidationFailure(f"Satır {i + 1}: {exc}")
        satir = TeklifSatir(
            tenant_id=tenant_id,
            sira=i,
            urun_id=item.urun_id,
            aciklama=aciklama,
            miktar=item.miktar,
            birim=item.birim,
            birim_fiyat=totals.unit_price,
            iskonto_orani=item.iskonto_orani,
            kdv_orani=kdv_orani,
            brut_tutar=totals.gross,
            iskonto_tutar=totals.discount,
            matrah=totals.taxable,
            kdv_tutar=totals.kdv,
            toplam=totals.total,
        )
        sonuc.append((satir, totals))
    return sonuc


def _toplamlari_uygula(teklif: Teklif, pairs: Sequence[tuple[TeklifSatir, LineTotals]]) -> None:
    doc = compute_document(totals for _, totals in pairs)
    teklif.ara_toplam = doc.gross
    teklif.iskonto_toplam = doc.discount
    teklif.kdv_toplam = doc.kdv
    teklif.genel_toplam = doc.grand_total


def _gecerlilik_kontrol(tarih: date, gecerlilik: date | None) -> None:
    if gecerlilik is not None and gecerlilik < tarih:
        raise ValidationFailure("Geçerlilik tarihi teklif tarihinden önce olamaz")


async def next_no(session: AsyncSession, tenant_id: uuid.UUID, yil: int) -> str:
    stmt = (
        pg_insert(TeklifSayac)
        .values(id=uuid.uuid4(), tenant_id=tenant_id, yil=yil, son_no=1)
        .on_conflict_do_update(constraint="uq_teklif_sayaclari", set_={"son_no": TeklifSayac.son_no + 1})
        .returning(TeklifSayac.son_no)
    )
    son_no = (await session.execute(stmt)).scalar_one()
    return f"{PREFIX}{yil}{son_no:09d}"


async def ensure_cari(session: AsyncSession, cari_id: uuid.UUID) -> None:
    if await session.get(Cari, cari_id) is None:
        raise NotFoundError("Cari not found")


async def load(session: AsyncSession, teklif_id: uuid.UUID, lock: bool = False) -> Teklif:
    stmt = select(Teklif).where(Teklif.id == teklif_id).execution_options(populate_existing=True)
    if lock:
        stmt = stmt.with_for_update(of=Teklif)
    teklif = (await session.scalars(stmt)).first()
    if teklif is None:
        raise NotFoundError("Teklif not found")
    return teklif


async def create(
    session: AsyncSession, tenant_id: uuid.UUID, kullanici_id: uuid.UUID, data: TeklifCreate
) -> Teklif:
    await ensure_cari(session, data.cari_id)
    tarih = data.tarih or bugun_istanbul()
    _gecerlilik_kontrol(tarih, data.gecerlilik_tarihi)
    pairs = await _satirlar_hesapla(session, tenant_id, data.satirlar)
    teklif = Teklif(
        tenant_id=tenant_id,
        no=await next_no(session, tenant_id, tarih.year),
        cari_id=data.cari_id,
        tarih=tarih,
        gecerlilik_tarihi=data.gecerlilik_tarihi,
        durum="taslak",
        para_birimi=data.para_birimi,
        notlar=data.notlar,
        olusturan_user_id=kullanici_id,
    )
    teklif.satirlar = [satir for satir, _ in pairs]
    _toplamlari_uygula(teklif, pairs)
    session.add(teklif)
    await session.flush()
    return await load(session, teklif.id)


async def update(session: AsyncSession, tenant_id: uuid.UUID, teklif_id: uuid.UUID, data: TeklifUpdate) -> Teklif:
    teklif = await load(session, teklif_id, lock=True)
    if teklif.durum != "taslak":
        raise StateError("Yalnız taslak teklif düzenlenebilir")
    fields = data.model_dump(exclude_unset=True, exclude={"satirlar"})
    if fields.get("cari_id") is not None:
        await ensure_cari(session, fields["cari_id"])
    for key, value in fields.items():
        if key in ("tarih", "cari_id") and value is None:
            continue
        setattr(teklif, key, value)
    _gecerlilik_kontrol(teklif.tarih, teklif.gecerlilik_tarihi)
    if data.satirlar is not None:
        pairs = await _satirlar_hesapla(session, tenant_id, data.satirlar)
        teklif.satirlar = [satir for satir, _ in pairs]
        _toplamlari_uygula(teklif, pairs)
    await session.flush()
    return await load(session, teklif_id)


async def _firma_profili(session: AsyncSession) -> FirmaProfili | None:
    return (await session.scalars(select(FirmaProfili))).first()


async def _snapshot_al(session: AsyncSession, teklif: Teklif) -> None:
    cari = await session.get(Cari, teklif.cari_id)
    if cari is None:
        raise NotFoundError("Cari not found")
    profil = await _firma_profili(session)
    satici = fatura_service.profil_taraf(profil) if profil is not None else None
    teklif.satici_bilgi = satici.model_dump(mode="json") if satici is not None else None
    teklif.alici_bilgi = fatura_service.cari_taraf(cari).model_dump(mode="json")


async def gonder(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    teklif_id: uuid.UUID,
    *,
    eposta: bool = False,
    alici: str | None = None,
    mesaj: str | None = None,
) -> Teklif:
    teklif = await load(session, teklif_id, lock=True)
    if teklif.durum != "taslak":
        raise StateError("Yalnız taslak teklif gönderilebilir")
    hedef: str | None = None
    if eposta:
        cari = await session.get(Cari, teklif.cari_id)
        if cari is None:
            raise NotFoundError("Cari not found")
        hedef = alici or cari.email
        if not hedef:
            raise ValidationFailure("Carinin e-posta adresi yok")
    await _snapshot_al(session, teklif)
    teklif.durum = "gonderildi"
    await session.flush()
    if eposta and hedef is not None:
        await _eposta_kuyruga_al(session, tenant_id, teklif_id, hedef, mesaj)
    return await load(session, teklif_id)


async def _eposta_kuyruga_al(
    session: AsyncSession, tenant_id: uuid.UUID, teklif_id: uuid.UUID, alici: str, mesaj: str | None
) -> None:
    from app.modules.teklif import pdf

    teklif, icerik = await pdf.pdf_olustur(session, teklif_id)
    satici = TarafBilgi.model_validate(teklif.satici_bilgi)
    await kuyruk.is_ekle(
        session,
        "eposta_gonder",
        {
            "alici": alici,
            "konu": f"{satici.unvan} - Teklif {teklif.no}",
            "metin": mesaj or f"Sayın yetkili, {teklif.no} numaralı teklifimiz ekte sunulmuştur.",
            "ekler": [
                {
                    "ad": f"Teklif-{teklif.no}.pdf",
                    "mime": PDF_MIME,
                    "icerik_b64": base64.b64encode(icerik).decode("ascii"),
                }
            ],
        },
        tenant_id=tenant_id,
    )


async def kabul(session: AsyncSession, teklif_id: uuid.UUID) -> Teklif:
    teklif = await load(session, teklif_id, lock=True)
    if teklif.durum != "gonderildi":
        raise StateError("Yalnız gönderilmiş teklif kabul edilebilir")
    if teklif.gecerlilik_tarihi is not None and teklif.gecerlilik_tarihi < bugun_istanbul():
        raise ValidationFailure("Teklifin geçerlilik süresi dolmuş")
    teklif.durum = "kabul"
    await session.flush()
    return await load(session, teklif_id)


async def ret(session: AsyncSession, teklif_id: uuid.UUID) -> Teklif:
    teklif = await load(session, teklif_id, lock=True)
    if teklif.durum != "gonderildi":
        raise StateError("Yalnız gönderilmiş teklif reddedilebilir")
    teklif.durum = "ret"
    await session.flush()
    return await load(session, teklif_id)


async def faturala(session: AsyncSession, tenant_id: uuid.UUID, teklif_id: uuid.UUID) -> Teklif:
    teklif = await load(session, teklif_id, lock=True)
    if teklif.fatura_id is not None or teklif.durum == "faturalandi":
        raise StateError("Teklif zaten faturalandı")
    if teklif.durum != "kabul":
        raise StateError("Yalnız kabul edilmiş teklif faturalanabilir")
    satirlar = [
        FaturaSatir(
            tenant_id=tenant_id,
            sira=satir.sira,
            urun_id=satir.urun_id,
            aciklama=satir.aciklama,
            miktar=satir.miktar,
            birim=satir.birim,
            birim_fiyat=satir.birim_fiyat,
            iskonto_yuzde=satir.iskonto_orani,
            kdv_orani=satir.kdv_orani,
            brut_tutar=satir.brut_tutar,
            iskonto_hesap=satir.iskonto_tutar,
            matrah=satir.matrah,
            kdv_tutar=satir.kdv_tutar,
            tevkifat_tutar=ZERO,
            toplam=satir.toplam,
            stopaj_tutar=ZERO,
        )
        for satir in teklif.satirlar
    ]
    fatura = await fatura_service.taslak_olustur(session, tenant_id, "satis", teklif.cari_id, satirlar)
    teklif.fatura_id = fatura.id
    teklif.durum = "faturalandi"
    await session.flush()
    return await load(session, teklif_id)


async def taraflar(session: AsyncSession, teklif: Teklif) -> tuple[TarafBilgi, TarafBilgi]:
    if teklif.satici_bilgi is not None and teklif.alici_bilgi is not None:
        return TarafBilgi.model_validate(teklif.satici_bilgi), TarafBilgi.model_validate(teklif.alici_bilgi)
    profil = await _firma_profili(session)
    if profil is None:
        raise FirmaProfiliEksik()
    cari = await session.get(Cari, teklif.cari_id)
    if cari is None:
        raise NotFoundError("Cari not found")
    return fatura_service.profil_taraf(profil), fatura_service.cari_taraf(cari)


async def gorunumler(session: AsyncSession, teklifler: Sequence[Teklif]) -> list[TeklifOut]:
    cari_ids = {t.cari_id for t in teklifler if t.satici_bilgi is None or t.alici_bilgi is None}
    cariler: dict[uuid.UUID, Cari] = {}
    if cari_ids:
        cariler = {c.id: c for c in await session.scalars(select(Cari).where(Cari.id.in_(cari_ids)))}
    profil = await _firma_profili(session) if cari_ids else None
    outs: list[TeklifOut] = []
    for teklif in teklifler:
        out = TeklifOut.model_validate(teklif)
        if teklif.satici_bilgi is not None and teklif.alici_bilgi is not None:
            out.satici_bilgi = TarafBilgi.model_validate(teklif.satici_bilgi)
            out.alici_bilgi = TarafBilgi.model_validate(teklif.alici_bilgi)
        else:
            cari = cariler.get(teklif.cari_id)
            if cari is None:
                raise NotFoundError("Cari not found")
            out.alici_bilgi = fatura_service.cari_taraf(cari)
            out.satici_bilgi = fatura_service.profil_taraf(profil) if profil is not None else None
        outs.append(out)
    return outs


async def gorunum(session: AsyncSession, teklif: Teklif) -> TeklifOut:
    return (await gorunumler(session, [teklif]))[0]


async def liste(
    session: AsyncSession,
    *,
    durum: str | None,
    cari_id: uuid.UUID | None,
    q: str | None,
    limit: int,
    offset: int,
) -> list[Teklif]:
    stmt = select(Teklif).order_by(Teklif.created_at, Teklif.id).limit(limit).offset(offset)
    if durum is not None:
        stmt = stmt.where(Teklif.durum == durum)
    if cari_id is not None:
        stmt = stmt.where(Teklif.cari_id == cari_id)
    if q:
        desen = f"%{_like_kacis(q.strip())}%"
        stmt = stmt.where(
            or_(
                Teklif.no.ilike(desen, escape="\\"),
                Teklif.cari_id.in_(select(Cari.id).where(Cari.unvan.ilike(desen, escape="\\"))),
            )
        )
    return list((await session.scalars(stmt)).all())


def _like_kacis(metin: str) -> str:
    return metin.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
