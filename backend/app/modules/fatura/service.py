from __future__ import annotations

import uuid
from collections.abc import Awaitable, Sequence
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import TypeVar

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy import update as sql_update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.zaman import bugun_istanbul
from app.domain.invoice import tl_tutarlari
from app.domain.tax import DiscountType, LineInput, LineTotals, compute_document, compute_line
from app.domain.money import ZERO, round_amount
from app.modules.beyan.stopaj import stopaj_hesapla
from app.modules.cari.models import Cari
from app.modules.cari_hareket import service as cari_service
from app.modules.doviz import service as doviz_service
from app.modules.doviz.errors import DovizError
from app.modules.doviz.tcmb import TcmbClient
from app.modules.efatura.models import FirmaProfili
from app.modules.fatura.models import Fatura, FaturaSatir, FaturaSayac
from app.modules.fatura.schemas import FaturaOut, SatirIn, TarafBilgi, tarih_araligi_kontrol
from app.modules.irsaliye.models import Irsaliye
from app.modules.muhasebe import oto
from app.modules.muhasebe import service as muhasebe_service
from app.modules.stok import service as stok_service
from app.modules.stok.models import Urun

PREFIX = {"satis": "SAT", "alis": "ALS"}
TURKIYE = "Türkiye"
_GorunumT = TypeVar("_GorunumT", bound=BaseModel)


async def _muhasebe_kancasi(islem: Awaitable[object]) -> None:
    try:
        await islem
    except muhasebe_service.StateError as exc:
        raise StateError(str(exc))
    except ValueError as exc:
        raise ValidationFailure(str(exc))


async def _donem_kontrolu(session: AsyncSession, tenant_id: uuid.UUID, tarih: date, mesaj: str) -> None:
    try:
        await muhasebe_service.donem_kontrol(session, tenant_id, tarih, mesaj)
    except muhasebe_service.StateError as exc:
        raise StateError(str(exc))


class NotFoundError(Exception):
    pass


class StateError(Exception):
    pass


class ValidationFailure(Exception):
    pass


async def _urunleri_yukle(session: AsyncSession, items: list[SatirIn]) -> dict[uuid.UUID, Urun]:
    ids = {item.urun_id for item in items if item.urun_id is not None}
    if not ids:
        return {}
    rows = await session.scalars(select(Urun).where(Urun.id.in_(ids)))
    return {urun.id: urun for urun in rows}


def build_satirlar(
    tenant_id: uuid.UUID,
    items: list[SatirIn],
    depo_ids: list[uuid.UUID] | None = None,
    urunler: dict[uuid.UUID, Urun] | None = None,
) -> list[FaturaSatir]:
    urunler = urunler or {}
    rows: list[FaturaSatir] = []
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
            if kdv_orani != 0 and (item.istisna_kodu is not None or item.istisna_sebebi is not None):
                raise ValidationFailure(f"Satır {i + 1}: istisna yalnızca KDV %0 satırda kullanılabilir")
        if item.iskonto_yuzde is not None:
            dtype, dval = DiscountType.PERCENT, item.iskonto_yuzde
        elif item.iskonto_tutar is not None:
            dtype, dval = DiscountType.AMOUNT, item.iskonto_tutar
        else:
            dtype, dval = DiscountType.NONE, ZERO
        withholding = (
            (item.tevkifat_pay, item.tevkifat_payda) if item.tevkifat_pay is not None else None
        )
        try:
            totals = compute_line(
                LineInput(
                    quantity=item.miktar,
                    unit_price=item.birim_fiyat,
                    kdv_rate=kdv_orani,
                    discount_type=dtype,
                    discount_value=dval,
                    withholding=withholding,
                )
            )
            stopaj_orani, stopaj_tutar = (
                stopaj_hesapla(totals.taxable, item.stopaj_turu)
                if item.stopaj_turu is not None
                else (None, ZERO)
            )
        except ValueError as exc:
            raise ValidationFailure(str(exc))
        rows.append(
            FaturaSatir(
                tenant_id=tenant_id,
                sira=i,
                urun_id=item.urun_id,
                depo_id=depo_ids[i] if depo_ids is not None else None,
                aciklama=aciklama,
                miktar=item.miktar,
                birim=item.birim,
                birim_fiyat=totals.unit_price,
                iskonto_yuzde=item.iskonto_yuzde,
                iskonto_tutar=item.iskonto_tutar,
                kdv_orani=kdv_orani,
                tevkifat_pay=item.tevkifat_pay,
                tevkifat_payda=item.tevkifat_payda,
                tevkifat_kodu=item.tevkifat_kodu,
                istisna_kodu=item.istisna_kodu,
                istisna_sebebi=item.istisna_sebebi,
                brut_tutar=totals.gross,
                iskonto_hesap=totals.discount,
                matrah=totals.taxable,
                kdv_tutar=totals.kdv,
                tevkifat_tutar=totals.withholding_kdv,
                toplam=totals.total,
                stopaj_turu=item.stopaj_turu,
                stopaj_orani=stopaj_orani,
                stopaj_tutar=stopaj_tutar,
            )
        )
    return rows


def _stopaj_tip_kontrol(tip: str, satirlar: list[FaturaSatir]) -> None:
    if tip != "alis" and any(s.stopaj_turu is not None for s in satirlar):
        raise ValidationFailure("Stopaj yalnızca alış faturasında kullanılabilir")


def _stopaj_toplam(satirlar: list[FaturaSatir]) -> Decimal:
    return sum((s.stopaj_tutar or ZERO for s in satirlar), ZERO)


def _taslak_kur_alanlari(
    para_birimi: str, tarih: date, kur: Decimal | None
) -> tuple[Decimal | None, str | None, date | None]:
    if para_birimi == doviz_service.TRY:
        if kur is not None and kur != Decimal(1):
            raise ValidationFailure("TRY faturada kur girilemez")
        return Decimal(1), "sabit", tarih
    if kur is not None:
        return kur, "elle", tarih
    return None, None, None


def _taslak_doviz_guncelle(fatura: Fatura, data) -> None:
    sset = data.model_fields_set
    if "para_birimi" in sset and data.para_birimi is None:
        raise ValidationFailure("para_birimi boş olamaz")
    pb = data.para_birimi if "para_birimi" in sset else fatura.para_birimi
    if "kur" in sset:
        girdi = data.kur
    elif pb == fatura.para_birimi and fatura.kur_kaynak == "elle":
        girdi = fatura.kur
    else:
        girdi = None
    fatura.para_birimi = pb
    fatura.kur, fatura.kur_kaynak, fatura.kur_tarihi = _taslak_kur_alanlari(pb, fatura.tarih, girdi)


def _apply_tl(fatura: Fatura, satirlar: list[FaturaSatir]) -> None:
    if fatura.kur is None:
        for satir in satirlar:
            satir.matrah_tl = satir.kdv_tl = satir.tevkifat_tl = satir.stopaj_tl = None
        fatura.matrah_tl = fatura.kdv_toplam_tl = fatura.tevkifat_toplam_tl = fatura.genel_toplam_tl = None
        fatura.stopaj_toplam_tl = None
        return
    for satir in satirlar:
        tevkifat = (satir.tevkifat_pay, satir.tevkifat_payda) if satir.tevkifat_pay is not None else None
        tl = tl_tutarlari(satir.matrah, Decimal(satir.kdv_orani), tevkifat, fatura.kur)
        satir.matrah_tl, satir.kdv_tl, satir.tevkifat_tl = tl.matrah, tl.kdv, tl.tevkifat
        satir.stopaj_tl = (
            round_amount(satir.matrah_tl * satir.stopaj_orani / Decimal(100))
            if satir.stopaj_orani is not None
            else None
        )
    fatura.matrah_tl = sum((s.matrah_tl for s in satirlar), ZERO)
    fatura.kdv_toplam_tl = sum((s.kdv_tl for s in satirlar), ZERO)
    fatura.tevkifat_toplam_tl = sum((s.tevkifat_tl for s in satirlar), ZERO)
    fatura.stopaj_toplam_tl = sum((s.stopaj_tl or ZERO for s in satirlar), ZERO)
    fatura.genel_toplam_tl = (
        fatura.matrah_tl + fatura.kdv_toplam_tl - fatura.tevkifat_toplam_tl - fatura.stopaj_toplam_tl
    )


def apply_totals(fatura: Fatura, satirlar: list[FaturaSatir]) -> None:
    doc = compute_document(
        LineTotals(
            unit_price=s.birim_fiyat,
            gross=s.brut_tutar,
            discount=s.iskonto_hesap,
            taxable=s.matrah,
            kdv_rate=Decimal(s.kdv_orani),
            kdv=s.kdv_tutar,
            withholding_kdv=s.tevkifat_tutar,
            payable_kdv=s.kdv_tutar - s.tevkifat_tutar,
            total=s.toplam,
        )
        for s in satirlar
    )
    fatura.matrah = doc.taxable
    fatura.kdv_toplam = doc.kdv
    fatura.tevkifat_toplam = doc.withholding_kdv
    fatura.stopaj_toplam = _stopaj_toplam(satirlar)
    fatura.genel_toplam = doc.grand_total - fatura.stopaj_toplam
    _apply_tl(fatura, satirlar)


async def _aktif_depo_dogrula(session: AsyncSession, tenant_id: uuid.UUID, depo_id: uuid.UUID) -> None:
    try:
        await stok_service.aktif_depo(session, tenant_id, depo_id)
    except stok_service.DepoError as exc:
        raise ValidationFailure(str(exc))


async def _depo_ids(
    session: AsyncSession, tenant_id: uuid.UUID, items: list[SatirIn], header_depo_id: uuid.UUID | None
) -> list[uuid.UUID]:
    if header_depo_id is not None:
        await _aktif_depo_dogrula(session, tenant_id, header_depo_id)
    varsayilan: uuid.UUID | None = None
    ids: list[uuid.UUID] = []
    for item in items:
        secilen = item.depo_id if item.depo_id is not None else header_depo_id
        if secilen is None:
            if varsayilan is None:
                varsayilan = (await stok_service.varsayilan_depo(session, tenant_id)).id
            secilen = varsayilan
        else:
            await _aktif_depo_dogrula(session, tenant_id, secilen)
        ids.append(secilen)
    return ids


async def _onay_depolari(session: AsyncSession, tenant_id: uuid.UUID, satirlar: list[FaturaSatir]) -> None:
    for satir in satirlar:
        if satir.urun_id is None:
            continue
        if satir.depo_id is None:
            satir.depo_id = (await stok_service.varsayilan_depo(session, tenant_id)).id
        else:
            await _aktif_depo_dogrula(session, tenant_id, satir.depo_id)


async def ensure_cari(session: AsyncSession, cari_id: uuid.UUID) -> None:
    if await session.get(Cari, cari_id) is None:
        raise NotFoundError("Cari not found")


def cari_taraf(cari: Cari) -> TarafBilgi:
    return TarafBilgi(
        unvan=cari.unvan,
        vergi_no=cari.vergi_no,
        vergi_dairesi=cari.vergi_dairesi,
        adres=cari.adres,
        il=cari.il,
        ilce=cari.ilce,
        posta_kodu=cari.posta_kodu,
        ulke=cari.ulke or TURKIYE,
        email=cari.email,
        telefon=cari.telefon,
        ad=cari.ad,
        soyad=cari.soyad,
    )


def profil_taraf(profil: FirmaProfili) -> TarafBilgi:
    return TarafBilgi(
        unvan=profil.unvan,
        vergi_no=profil.vkn,
        vergi_dairesi=profil.vergi_dairesi,
        adres=profil.adres,
        il=profil.il,
        ilce=profil.ilce,
        posta_kodu=profil.posta_kodu,
        ulke=profil.ulke or TURKIYE,
        email=profil.email,
        telefon=profil.telefon,
        ad=profil.ad,
        soyad=profil.soyad,
    )


def _taraf_dokum(taraf: TarafBilgi | None) -> dict[str, str | None] | None:
    return taraf.model_dump(mode="json") if taraf is not None else None


async def _canli_taraflar_toplu(
    session: AsyncSession, belgeler: Sequence[Fatura | Irsaliye]
) -> tuple[TarafBilgi | None, dict[uuid.UUID, TarafBilgi]]:
    cari_ids = {belge.cari_id for belge in belgeler}
    cariler: dict[uuid.UUID, Cari] = {}
    if cari_ids:
        rows = await session.scalars(select(Cari).where(Cari.id.in_(cari_ids)))
        cariler = {cari.id: cari for cari in rows}
    if len(cariler) != len(cari_ids):
        raise NotFoundError("Cari not found")
    profil = (await session.scalars(select(FirmaProfili))).first()
    firma = profil_taraf(profil) if profil is not None else None
    return firma, {cari_id: cari_taraf(cari) for cari_id, cari in cariler.items()}


async def _canli_taraflar(
    session: AsyncSession, belge: Fatura | Irsaliye
) -> tuple[TarafBilgi | None, TarafBilgi]:
    firma, karsilar = await _canli_taraflar_toplu(session, [belge])
    return firma, karsilar[belge.cari_id]


async def anlik_goruntu_al(session: AsyncSession, belge: Fatura | Irsaliye) -> None:
    firma, karsi = await _canli_taraflar(session, belge)
    satici, alici = (firma, karsi) if belge.tip == "satis" else (karsi, firma)
    belge.satici_bilgi = _taraf_dokum(satici)
    belge.alici_bilgi = _taraf_dokum(alici)


async def belge_taraflari_toplu(
    session: AsyncSession, belgeler: Sequence[Fatura | Irsaliye]
) -> list[tuple[TarafBilgi | None, TarafBilgi | None]]:
    taslaklar = [belge for belge in belgeler if belge.durum == "taslak"]
    firma: TarafBilgi | None = None
    karsilar: dict[uuid.UUID, TarafBilgi] = {}
    if taslaklar:
        firma, karsilar = await _canli_taraflar_toplu(session, taslaklar)
    sonuc: list[tuple[TarafBilgi | None, TarafBilgi | None]] = []
    for belge in belgeler:
        if belge.durum != "taslak":
            satici = TarafBilgi.model_validate(belge.satici_bilgi) if belge.satici_bilgi is not None else None
            alici = TarafBilgi.model_validate(belge.alici_bilgi) if belge.alici_bilgi is not None else None
            sonuc.append((satici, alici))
            continue
        karsi = karsilar[belge.cari_id]
        sonuc.append((firma, karsi) if belge.tip == "satis" else (karsi, firma))
    return sonuc


async def belge_taraflari(
    session: AsyncSession, belge: Fatura | Irsaliye
) -> tuple[TarafBilgi | None, TarafBilgi | None]:
    return (await belge_taraflari_toplu(session, [belge]))[0]


async def belge_gorunumleri(
    session: AsyncSession, belgeler: Sequence[Fatura | Irsaliye], model: type[_GorunumT]
) -> list[_GorunumT]:
    taraflar = await belge_taraflari_toplu(session, belgeler)
    outs: list[_GorunumT] = []
    for belge, (satici, alici) in zip(belgeler, taraflar, strict=True):
        out = model.model_validate(belge)
        out.satici_bilgi, out.alici_bilgi = satici, alici
        outs.append(out)
    return outs


async def gorunum(session: AsyncSession, fatura: Fatura) -> FaturaOut:
    return (await belge_gorunumleri(session, [fatura], FaturaOut))[0]


async def gorunumler(session: AsyncSession, faturalar: Sequence[Fatura]) -> list[FaturaOut]:
    return await belge_gorunumleri(session, faturalar, FaturaOut)


async def load(session: AsyncSession, fatura_id: uuid.UUID, lock: bool = False) -> Fatura:
    stmt = select(Fatura).where(Fatura.id == fatura_id).execution_options(populate_existing=True)
    if lock:
        stmt = stmt.with_for_update(of=Fatura)
    fatura = (await session.scalars(stmt)).first()
    if fatura is None:
        raise NotFoundError("Fatura not found")
    return fatura


async def create(session: AsyncSession, tenant_id: uuid.UUID, data) -> Fatura:
    await ensure_cari(session, data.cari_id)
    depo_ids = await _depo_ids(session, tenant_id, data.satirlar, data.depo_id)
    urunler = await _urunleri_yukle(session, data.satirlar)
    satirlar = build_satirlar(tenant_id, data.satirlar, depo_ids, urunler)
    _stopaj_tip_kontrol(data.tip.value, satirlar)
    tarih = data.tarih or bugun_istanbul()
    kur, kur_kaynak, kur_tarihi = _taslak_kur_alanlari(data.para_birimi, tarih, data.kur)
    fatura = Fatura(
        tenant_id=tenant_id,
        tip=data.tip.value,
        durum="taslak",
        cari_id=data.cari_id,
        tarih=tarih,
        vade_tarihi=data.vade_tarihi,
        para_birimi=data.para_birimi,
        kur=kur,
        kur_kaynak=kur_kaynak,
        kur_tarihi=kur_tarihi,
        aciklama=data.aciklama,
    )
    fatura.satirlar = satirlar
    apply_totals(fatura, satirlar)
    session.add(fatura)
    await session.flush()
    return await load(session, fatura.id)


async def update(session: AsyncSession, tenant_id: uuid.UUID, fatura_id: uuid.UUID, data) -> Fatura:
    fatura = await load(session, fatura_id, lock=True)
    if fatura.durum != "taslak":
        raise StateError("Only taslak can be modified")
    if (data.satirlar is not None or data.depo_id is not None) and _irsaliyeli_mi(fatura):
        raise StateError("Irsaliyeden olusturulan faturanin satirlari veya deposu degistirilemez")
    fields = data.model_dump(exclude_unset=True, exclude={"satirlar", "depo_id", "para_birimi", "kur"})
    if fields.get("cari_id") is not None:
        await ensure_cari(session, fields["cari_id"])
    for key, value in fields.items():
        if key in ("tarih", "cari_id") and value is None:
            continue
        setattr(fatura, key, value)
    doviz_degisti = bool({"para_birimi", "kur", "tarih"} & data.model_fields_set)
    if doviz_degisti:
        _taslak_doviz_guncelle(fatura, data)
    if data.satirlar is not None:
        depo_ids = await _depo_ids(session, tenant_id, data.satirlar, data.depo_id)
        urunler = await _urunleri_yukle(session, data.satirlar)
        satirlar = build_satirlar(tenant_id, data.satirlar, depo_ids, urunler)
        _stopaj_tip_kontrol(fatura.tip, satirlar)
        fatura.satirlar = satirlar
        apply_totals(fatura, satirlar)
    else:
        if data.depo_id is not None:
            await _aktif_depo_dogrula(session, tenant_id, data.depo_id)
            for satir in fatura.satirlar:
                satir.depo_id = data.depo_id
        if doviz_degisti:
            apply_totals(fatura, fatura.satirlar)
    await session.flush()
    return await load(session, fatura_id)


def _irsaliyeli_mi(fatura: Fatura) -> bool:
    return any(satir.irsaliye_satir_id is not None for satir in fatura.satirlar)


async def _irsaliyeleri_serbest_birak(session: AsyncSession, fatura_id: uuid.UUID) -> None:
    await session.execute(
        sql_update(Irsaliye)
        .where(Irsaliye.fatura_id == fatura_id)
        .values(durum="onayli", fatura_id=None)
        .execution_options(synchronize_session=False)
    )


async def taslak_olustur(
    session: AsyncSession, tenant_id: uuid.UUID, tip: str, cari_id: uuid.UUID, satirlar: list[FaturaSatir]
) -> Fatura:
    tarih = bugun_istanbul()
    kur, kur_kaynak, kur_tarihi = _taslak_kur_alanlari(doviz_service.TRY, tarih, None)
    fatura = Fatura(
        tenant_id=tenant_id,
        tip=tip,
        durum="taslak",
        cari_id=cari_id,
        tarih=tarih,
        para_birimi=doviz_service.TRY,
        kur=kur,
        kur_kaynak=kur_kaynak,
        kur_tarihi=kur_tarihi,
    )
    fatura.satirlar = satirlar
    apply_totals(fatura, satirlar)
    session.add(fatura)
    await session.flush()
    return fatura


async def delete(session: AsyncSession, fatura_id: uuid.UUID) -> None:
    fatura = await load(session, fatura_id, lock=True)
    if fatura.durum != "taslak":
        raise StateError("Only taslak can be deleted")
    await _irsaliyeleri_serbest_birak(session, fatura.id)
    await session.delete(fatura)
    await session.flush()


async def next_no(session: AsyncSession, tenant_id: uuid.UUID, tip: str, yil: int) -> str:
    stmt = (
        pg_insert(FaturaSayac)
        .values(id=uuid.uuid4(), tenant_id=tenant_id, tip=tip, yil=yil, son_no=1)
        .on_conflict_do_update(
            constraint="uq_fatura_sayaclari", set_={"son_no": FaturaSayac.son_no + 1}
        )
        .returning(FaturaSayac.son_no)
    )
    son_no = (await session.execute(stmt)).scalar_one()
    return f"{PREFIX[tip]}{yil}{son_no:09d}"


async def _kur_sabitle(
    session: AsyncSession, tenant_id: uuid.UUID, fatura: Fatura, tcmb: TcmbClient | None
) -> None:
    if fatura.kur is not None:
        return
    if fatura.para_birimi == doviz_service.TRY:
        fatura.kur, fatura.kur_kaynak, fatura.kur_tarihi = Decimal(1), "sabit", fatura.tarih
        return
    try:
        kur, kaynak, gercek = await doviz_service.kur_getir(
            session, tenant_id, fatura.tarih, fatura.para_birimi, "doviz_alis", tcmb=tcmb
        )
    except DovizError as exc:
        raise ValidationFailure(f"Kur bulunamadı: {exc}")
    fatura.kur, fatura.kur_kaynak, fatura.kur_tarihi = kur, kaynak, gercek


KILIT_CAKISMASI_MESAJI = "İşlem eşzamanlı bir işlemle çakıştı, lütfen tekrar deneyin"


async def onayla(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    fatura_id: uuid.UUID,
    *,
    tcmb: TcmbClient | None = None,
) -> Fatura:
    try:
        return await _onayla(session, tenant_id, fatura_id, tcmb=tcmb)
    except DBAPIError as exc:
        if stok_service.kilit_cakismasi_mi(exc):
            raise StateError(KILIT_CAKISMASI_MESAJI) from exc
        raise


async def _onayla(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    fatura_id: uuid.UUID,
    *,
    tcmb: TcmbClient | None,
) -> Fatura:
    fatura = await load(session, fatura_id, lock=True)
    if fatura.durum != "taslak":
        raise StateError("Only taslak can be approved")
    await _donem_kontrolu(
        session,
        tenant_id,
        fatura.tarih,
        "Dönem kilitli: bu faturanın dönemi kapatılmış. Onay için önce dönem kilidini açın.",
    )
    from app.modules.abonelik.service import limit_kontrol

    await limit_kontrol(session, tenant_id, "fatura_onay")
    await _kur_sabitle(session, tenant_id, fatura, tcmb)
    try:
        tarih_araligi_kontrol(fatura.tarih)
    except ValueError as exc:
        raise ValidationFailure(str(exc))
    apply_totals(fatura, fatura.satirlar)
    await _onay_depolari(session, tenant_id, fatura.satirlar)
    fatura.no = await next_no(session, tenant_id, fatura.tip, fatura.tarih.year)
    await stok_service.urunleri_kilitle(session, tenant_id, (s.urun_id for s in fatura.satirlar))
    if fatura.tip == "satis":
        try:
            await stok_service.stok_kontrol(
                session,
                tenant_id,
                ((s.urun_id, s.depo_id, s.miktar) for s in fatura.satirlar if s.irsaliye_satir_id is None),
            )
        except stok_service.StokYetersiz as exc:
            raise StateError(str(exc)) from exc
    await anlik_goruntu_al(session, fatura)
    fatura.durum = "onayli"
    fatura.onay_zamani = datetime.now(timezone.utc)
    stok_tip = "cikis" if fatura.tip == "satis" else "giris"
    hizmetler = await stok_service.hizmet_urun_ids(session, tenant_id, (s.urun_id for s in fatura.satirlar))
    try:
        for satir in fatura.satirlar:
            if satir.urun_id is not None and satir.irsaliye_satir_id is None and satir.urun_id not in hizmetler:
                await stok_service.add_hareket(
                    session,
                    tenant_id,
                    satir.urun_id,
                    satir.miktar,
                    stok_tip,
                    kaynak_tip="fatura",
                    kaynak_id=fatura.id,
                    aciklama=fatura.no,
                    depo_id=satir.depo_id,
                )
        if fatura.genel_toplam_tl > 0:
            await cari_service.add_hareket(
                session,
                tenant_id,
                fatura.cari_id,
                "borc" if fatura.tip == "satis" else "alacak",
                fatura.genel_toplam_tl,
                kaynak_tip="fatura",
                kaynak_id=fatura.id,
                aciklama=fatura.no,
            )
        await session.flush()
    except IntegrityError:
        raise ValidationFailure("Invalid reference on fatura satir")
    await _muhasebe_kancasi(oto.fatura_onay_fisi(session, tenant_id, fatura))
    return await load(session, fatura_id)


async def iptal(session: AsyncSession, tenant_id: uuid.UUID, fatura_id: uuid.UUID) -> Fatura:
    try:
        return await _iptal(session, tenant_id, fatura_id)
    except DBAPIError as exc:
        if stok_service.kilit_cakismasi_mi(exc):
            raise StateError(KILIT_CAKISMASI_MESAJI) from exc
        raise


async def _iptal(session: AsyncSession, tenant_id: uuid.UUID, fatura_id: uuid.UUID) -> Fatura:
    fatura = await load(session, fatura_id, lock=True)
    if fatura.durum != "onayli":
        raise StateError("Only onayli can be cancelled")
    await _donem_kontrolu(
        session,
        tenant_id,
        fatura.tarih,
        "Dönem kilitli: bu faturanın dönemi kapatılmış. İptal için önce dönem kilidini açın.",
    )
    await stok_service.urunleri_kilitle(session, tenant_id, (s.urun_id for s in fatura.satirlar))
    fatura.durum = "iptal"
    await _irsaliyeleri_serbest_birak(session, fatura.id)
    stok_tip = "giris" if fatura.tip == "satis" else "cikis"
    hizmetler = await stok_service.hizmet_urun_ids(session, tenant_id, (s.urun_id for s in fatura.satirlar))
    for satir in fatura.satirlar:
        if satir.urun_id is not None and satir.irsaliye_satir_id is None and satir.urun_id not in hizmetler:
            depo_id = satir.depo_id
            if depo_id is None:
                depo_id = (await stok_service.varsayilan_depo(session, tenant_id)).id
            await stok_service.add_hareket(
                session,
                tenant_id,
                satir.urun_id,
                satir.miktar,
                stok_tip,
                kaynak_tip="fatura_iptal",
                kaynak_id=fatura.id,
                aciklama=fatura.no,
                depo_id=depo_id,
            )
    if fatura.genel_toplam_tl > 0:
        await cari_service.add_hareket(
            session,
            tenant_id,
            fatura.cari_id,
            "alacak" if fatura.tip == "satis" else "borc",
            fatura.genel_toplam_tl,
            kaynak_tip="fatura_iptal",
            kaynak_id=fatura.id,
            aciklama=fatura.no,
        )
    await _muhasebe_kancasi(oto.fatura_iptal_fisi(session, tenant_id, fatura))
    await session.flush()
    return await load(session, fatura_id)
