from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.hatalar import FirmaProfiliEksik
from app.core.zaman import bugun_istanbul
from app.domain.ubl_irsaliye import Irsaliye as DomainIrsaliye
from app.domain.ubl_irsaliye import IrsaliyeSatir as DomainSatir
from app.domain.ubl_irsaliye import TeslimatAdresi, build_despatch_xml
from app.domain.ubl_tr import PostaKodluTaraf, tckn_gecerli_mi
from app.domain.units import birim_kodu
from app.modules.cari.models import Cari
from app.modules.efatura.service import GIB_NO_PATTERN
from app.modules.fatura import service as fatura_service
from app.modules.fatura.models import Fatura, FaturaSatir
from app.modules.fatura.schemas import SatirIn, TarafBilgi
from app.modules.irsaliye.models import Irsaliye, IrsaliyeSatir, IrsaliyeSayac
from app.modules.irsaliye.schemas import IrsaliyeCreate, IrsaliyeOut, IrsaliyeSatirIn, IrsaliyeTip, IrsaliyeUpdate
from app.modules.muhasebe import service as muhasebe_service
from app.modules.stok import service as stok_service
from app.modules.stok.models import Urun
from app.modules.stok.schemas import UrunTip

PREFIX = "IRS"
KAYNAK_TIP = "irsaliye"
KAYNAK_TIP_IPTAL = "irsaliye_iptal"
ISTANBUL = ZoneInfo("Europe/Istanbul")
XML_DURUMLAR = ("onayli", "faturalandi")
TESLIMAT_ALANLARI = ("teslimat_adres", "teslimat_il", "teslimat_ilce", "teslimat_posta_kodu")


class NotFoundError(Exception):
    pass


class StateError(Exception):
    pass


class ValidationFailure(Exception):
    pass


async def _donem_kontrolu(session: AsyncSession, tenant_id: uuid.UUID, tarih: date, mesaj: str) -> None:
    try:
        await muhasebe_service.donem_kontrol(session, tenant_id, tarih, mesaj)
    except muhasebe_service.StateError as exc:
        raise StateError(str(exc))


async def _cari_dogrula(session: AsyncSession, cari_id: uuid.UUID) -> Cari:
    cari = await session.get(Cari, cari_id)
    if cari is None:
        raise NotFoundError("Cari not found")
    return cari


def _cari_teslimat(cari: Cari) -> dict[str, str | None]:
    return {
        "teslimat_adres": cari.adres,
        "teslimat_il": cari.il,
        "teslimat_ilce": cari.ilce,
        "teslimat_posta_kodu": cari.posta_kodu,
    }


def _dolu_veya_varsayilan(girdi: str | None, varsayilan: str | None) -> str | None:
    if girdi is not None and girdi.strip():
        return girdi.strip()
    return varsayilan


def _sofor_dogrula(sofor_adi: str | None, sofor_tckn: str | None) -> None:
    adi = (sofor_adi or "").strip()
    tckn = (sofor_tckn or "").strip()
    if not adi and not tckn:
        return
    if not adi:
        raise ValidationFailure("Şoför TCKN için şoför adı ve soyadı zorunludur")
    if not tckn:
        raise ValidationFailure("Şoför verildiğinde şoför TCKN zorunludur")
    if not tckn_gecerli_mi(tckn):
        raise ValidationFailure("Şoför TCKN geçersiz")


async def _depo_sec(session: AsyncSession, tenant_id: uuid.UUID, depo_id: uuid.UUID | None) -> uuid.UUID:
    try:
        if depo_id is None:
            return (await stok_service.varsayilan_depo(session, tenant_id)).id
        return (await stok_service.aktif_depo(session, tenant_id, depo_id)).id
    except stok_service.DepoNotFound as exc:
        raise NotFoundError(str(exc))
    except stok_service.DepoError as exc:
        raise ValidationFailure(str(exc))


def _satir_rows(tenant_id: uuid.UUID, items: list[IrsaliyeSatirIn]) -> list[IrsaliyeSatir]:
    return [
        IrsaliyeSatir(
            tenant_id=tenant_id,
            sira=i,
            urun_id=item.urun_id,
            miktar=item.miktar,
            birim=item.birim,
            birim_fiyat=item.birim_fiyat,
            aciklama=item.aciklama,
        )
        for i, item in enumerate(items)
    ]


async def _urunleri_getir(session: AsyncSession, ids: set[uuid.UUID]) -> dict[uuid.UUID, Urun]:
    if not ids:
        return {}
    rows = await session.scalars(select(Urun).where(Urun.id.in_(ids)))
    return {urun.id: urun for urun in rows}


async def _satir_urunleri_dogrula(session: AsyncSession, items: list[IrsaliyeSatirIn]) -> None:
    ids = {item.urun_id for item in items}
    urunler = await _urunleri_getir(session, ids)
    if len(urunler) != len(ids):
        raise NotFoundError("Urun not found")
    if any(urun.tip == UrunTip.hizmet.value for urun in urunler.values()):
        raise ValidationFailure("Hizmet ürünü irsaliyeye eklenemez")


async def _no_uret(session: AsyncSession, tenant_id: uuid.UUID, yil: int) -> str:
    stmt = (
        pg_insert(IrsaliyeSayac)
        .values(id=uuid.uuid4(), tenant_id=tenant_id, yil=yil, son_no=1)
        .on_conflict_do_update(constraint="uq_irsaliye_sayaclari", set_={"son_no": IrsaliyeSayac.son_no + 1})
        .returning(IrsaliyeSayac.son_no)
    )
    son_no = (await session.execute(stmt)).scalar_one()
    return f"{PREFIX}{yil}{son_no:09d}"


async def gorunum(session: AsyncSession, irsaliye: Irsaliye) -> IrsaliyeOut:
    return (await fatura_service.belge_gorunumleri(session, [irsaliye], IrsaliyeOut))[0]


async def gorunumler(session: AsyncSession, irsaliyeler: Sequence[Irsaliye]) -> list[IrsaliyeOut]:
    return await fatura_service.belge_gorunumleri(session, irsaliyeler, IrsaliyeOut)


async def load(session: AsyncSession, irsaliye_id: uuid.UUID, lock: bool = False) -> Irsaliye:
    stmt = select(Irsaliye).where(Irsaliye.id == irsaliye_id).execution_options(populate_existing=True)
    if lock:
        stmt = stmt.with_for_update(of=Irsaliye)
    irsaliye = (await session.scalars(stmt)).first()
    if irsaliye is None:
        raise NotFoundError("Irsaliye not found")
    return irsaliye


async def create(session: AsyncSession, tenant_id: uuid.UUID, data: IrsaliyeCreate) -> Irsaliye:
    cari = await _cari_dogrula(session, data.cari_id)
    await _satir_urunleri_dogrula(session, data.satirlar)
    depo_id = await _depo_sec(session, tenant_id, data.depo_id)
    _sofor_dogrula(data.sofor_adi, data.sofor_tckn)
    varsayilan = _cari_teslimat(cari)
    teslimat = {
        alan: _dolu_veya_varsayilan(getattr(data, alan), varsayilan[alan]) for alan in TESLIMAT_ALANLARI
    }
    irsaliye = Irsaliye(
        tenant_id=tenant_id,
        tip=data.tip.value,
        durum="taslak",
        no=data.no,
        cari_id=data.cari_id,
        depo_id=depo_id,
        tarih=data.tarih or bugun_istanbul(),
        sevk_tarihi=data.sevk_tarihi,
        teslim_alan=data.teslim_alan,
        arac_plaka=data.arac_plaka,
        sofor_adi=data.sofor_adi,
        sofor_tckn=data.sofor_tckn,
        aciklama=data.aciklama,
        **teslimat,
    )
    irsaliye.satirlar = _satir_rows(tenant_id, data.satirlar)
    session.add(irsaliye)
    await session.flush()
    return await load(session, irsaliye.id)


async def update(
    session: AsyncSession, tenant_id: uuid.UUID, irsaliye_id: uuid.UUID, data: IrsaliyeUpdate
) -> Irsaliye:
    irsaliye = await load(session, irsaliye_id, lock=True)
    if irsaliye.durum != "taslak":
        raise StateError("Only taslak can be modified")
    sset = data.model_fields_set
    if "no" in sset:
        if irsaliye.tip == IrsaliyeTip.satis.value:
            raise ValidationFailure("Satış irsaliyesinin numarası onayda otomatik atanır")
        if data.no is None:
            raise ValidationFailure("Alış irsaliyesinde belge no zorunludur")
        irsaliye.no = data.no
    sofor_adi = data.sofor_adi if "sofor_adi" in sset else irsaliye.sofor_adi
    sofor_tckn = data.sofor_tckn if "sofor_tckn" in sset else irsaliye.sofor_tckn
    _sofor_dogrula(sofor_adi, sofor_tckn)
    yeni_cari = await _cari_dogrula(session, data.cari_id) if data.cari_id is not None else None
    if yeni_cari is not None:
        irsaliye.cari_id = data.cari_id
    if data.depo_id is not None:
        irsaliye.depo_id = await _depo_sec(session, tenant_id, data.depo_id)
    if data.tarih is not None:
        irsaliye.tarih = data.tarih
    for campo in ("sevk_tarihi", "teslim_alan", "arac_plaka", "sofor_adi", "sofor_tckn", "aciklama"):
        if campo in sset:
            setattr(irsaliye, campo, getattr(data, campo))
    if yeni_cari is not None or any(alan in sset for alan in TESLIMAT_ALANLARI):
        cari = yeni_cari or await session.get(Cari, irsaliye.cari_id)
        varsayilan = _cari_teslimat(cari)
        for alan in TESLIMAT_ALANLARI:
            if alan in sset or yeni_cari is not None:
                girdi = getattr(data, alan) if alan in sset else None
                setattr(irsaliye, alan, _dolu_veya_varsayilan(girdi, varsayilan[alan]))
    if data.satirlar is not None:
        await _satir_urunleri_dogrula(session, data.satirlar)
        irsaliye.satirlar = _satir_rows(tenant_id, data.satirlar)
    await session.flush()
    return await load(session, irsaliye_id)


async def _stok_hareketleri(session: AsyncSession, tenant_id: uuid.UUID, irsaliye: Irsaliye, iptal: bool) -> None:
    satis = irsaliye.tip == IrsaliyeTip.satis.value
    yon = ("giris" if satis else "cikis") if iptal else ("cikis" if satis else "giris")
    kaynak = KAYNAK_TIP_IPTAL if iptal else KAYNAK_TIP
    for satir in irsaliye.satirlar:
        await stok_service.add_hareket(
            session,
            tenant_id,
            satir.urun_id,
            satir.miktar,
            yon,
            kaynak_tip=kaynak,
            kaynak_id=irsaliye.id,
            aciklama=irsaliye.no,
            depo_id=irsaliye.depo_id,
        )


KILIT_CAKISMASI_MESAJI = "İşlem eşzamanlı bir işlemle çakıştı, lütfen tekrar deneyin"


async def onayla(session: AsyncSession, tenant_id: uuid.UUID, irsaliye_id: uuid.UUID) -> Irsaliye:
    try:
        return await _onayla(session, tenant_id, irsaliye_id)
    except DBAPIError as exc:
        if stok_service.kilit_cakismasi_mi(exc):
            raise StateError(KILIT_CAKISMASI_MESAJI) from exc
        raise


async def _onayla(session: AsyncSession, tenant_id: uuid.UUID, irsaliye_id: uuid.UUID) -> Irsaliye:
    irsaliye = await load(session, irsaliye_id, lock=True)
    if irsaliye.durum != "taslak":
        raise StateError("Only taslak can be approved")
    await _donem_kontrolu(
        session,
        tenant_id,
        irsaliye.tarih,
        "Dönem kilitli: bu irsaliyenin dönemi kapatılmış. Onay için önce dönem kilidini açın.",
    )
    if irsaliye.tip == IrsaliyeTip.satis.value:
        irsaliye.no = await _no_uret(session, tenant_id, irsaliye.tarih.year)
    await stok_service.urunleri_kilitle(session, tenant_id, (s.urun_id for s in irsaliye.satirlar))
    if irsaliye.tip == IrsaliyeTip.satis.value:
        try:
            await stok_service.stok_kontrol(
                session,
                tenant_id,
                ((s.urun_id, irsaliye.depo_id, s.miktar) for s in irsaliye.satirlar),
            )
        except stok_service.StokYetersiz as exc:
            raise StateError(str(exc)) from exc
    await fatura_service.anlik_goruntu_al(session, irsaliye)
    irsaliye.durum = "onayli"
    await _stok_hareketleri(session, tenant_id, irsaliye, iptal=False)
    await session.flush()
    return await load(session, irsaliye_id)


async def iptal(session: AsyncSession, tenant_id: uuid.UUID, irsaliye_id: uuid.UUID) -> Irsaliye:
    try:
        return await _iptal(session, tenant_id, irsaliye_id)
    except DBAPIError as exc:
        if stok_service.kilit_cakismasi_mi(exc):
            raise StateError(KILIT_CAKISMASI_MESAJI) from exc
        raise


async def _iptal(session: AsyncSession, tenant_id: uuid.UUID, irsaliye_id: uuid.UUID) -> Irsaliye:
    irsaliye = await load(session, irsaliye_id, lock=True)
    if irsaliye.durum == "faturalandi":
        raise StateError("Faturalanmış irsaliye iptal edilemez")
    if irsaliye.durum == "iptal":
        raise StateError("Irsaliye zaten iptal edilmiş")
    if irsaliye.durum == "onayli":
        await _donem_kontrolu(
            session,
            tenant_id,
            irsaliye.tarih,
            "Dönem kilitli: bu irsaliyenin dönemi kapatılmış. İptal için önce dönem kilidini açın.",
        )
        await stok_service.urunleri_kilitle(session, tenant_id, (s.urun_id for s in irsaliye.satirlar))
        await _stok_hareketleri(session, tenant_id, irsaliye, iptal=True)
    elif irsaliye.durum == "taslak":
        await fatura_service.anlik_goruntu_al(session, irsaliye)
    irsaliye.durum = "iptal"
    await session.flush()
    return await load(session, irsaliye_id)


def _satir_girdisi(urun: Urun, satir: IrsaliyeSatir) -> SatirIn:
    return SatirIn(
        urun_id=satir.urun_id,
        aciklama=satir.aciklama,
        miktar=satir.miktar,
        birim=satir.birim,
        birim_fiyat=satir.birim_fiyat if satir.birim_fiyat is not None else Decimal(0),
        kdv_orani=urun.kdv_orani,
    )


async def faturaya_donustur(session: AsyncSession, tenant_id: uuid.UUID, irsaliye_ids: list[uuid.UUID]) -> Fatura:
    if not irsaliye_ids:
        raise ValidationFailure("En az bir irsaliye seçilmelidir")
    if len(set(irsaliye_ids)) != len(irsaliye_ids):
        raise ValidationFailure("Aynı irsaliye birden fazla kez seçilemez")
    kilitli: dict[uuid.UUID, Irsaliye] = {}
    for irsaliye_id in sorted(irsaliye_ids):
        kilitli[irsaliye_id] = await load(session, irsaliye_id, lock=True)
    irsaliyeler = [kilitli[irsaliye_id] for irsaliye_id in irsaliye_ids]
    for irsaliye in irsaliyeler:
        if irsaliye.durum != "onayli":
            raise StateError(f"Yalnız onaylı irsaliyeler faturalanabilir ({irsaliye.no or irsaliye.id})")
    tipler = {irsaliye.tip for irsaliye in irsaliyeler}
    cariler = {irsaliye.cari_id for irsaliye in irsaliyeler}
    if len(tipler) > 1 or len(cariler) > 1:
        raise ValidationFailure("Tek faturada yalnız aynı cari ve aynı tipteki irsaliyeler birleştirilebilir")

    items: list[SatirIn] = []
    depo_ids: list[uuid.UUID] = []
    kaynak_satirlar: list[IrsaliyeSatir] = []
    urunler = await _urunleri_getir(session, {satir.urun_id for irsaliye in irsaliyeler for satir in irsaliye.satirlar})
    for irsaliye in irsaliyeler:
        for satir in irsaliye.satirlar:
            urun = urunler.get(satir.urun_id)
            if urun is None:
                raise NotFoundError("Urun not found")
            items.append(_satir_girdisi(urun, satir))
            depo_ids.append(irsaliye.depo_id)
            kaynak_satirlar.append(satir)

    fatura_satirlari: list[FaturaSatir] = fatura_service.build_satirlar(tenant_id, items, depo_ids, urunler)
    for fatura_satir, kaynak in zip(fatura_satirlari, kaynak_satirlar, strict=True):
        fatura_satir.irsaliye_satir_id = kaynak.id
    fatura = await fatura_service.taslak_olustur(
        session, tenant_id, tipler.pop(), cariler.pop(), fatura_satirlari
    )
    for irsaliye in irsaliyeler:
        irsaliye.fatura_id = fatura.id
        irsaliye.durum = "faturalandi"
    await session.flush()
    return await fatura_service.load(session, fatura.id)


async def rapor_listesi(
    session: AsyncSession,
    tip: IrsaliyeTip | None,
    durum: str | None,
    cari_id: uuid.UUID | None,
    faturalanmamis: bool,
    limit: int,
    offset: int,
) -> list[Irsaliye]:
    stmt = select(Irsaliye).order_by(Irsaliye.created_at, Irsaliye.id).limit(limit).offset(offset)
    if tip is not None:
        stmt = stmt.where(Irsaliye.tip == tip.value)
    if durum is not None:
        stmt = stmt.where(Irsaliye.durum == durum)
    if cari_id is not None:
        stmt = stmt.where(Irsaliye.cari_id == cari_id)
    if faturalanmamis:
        stmt = stmt.where(Irsaliye.durum == "onayli", Irsaliye.fatura_id.is_(None))
    return list((await session.scalars(stmt)).all())


def _ettn(irsaliye_id: uuid.UUID) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"erp-irsaliye:{irsaliye_id}")


def _taraf(bilgi: TarafBilgi) -> PostaKodluTaraf:
    return PostaKodluTaraf(
        unvan=bilgi.unvan,
        vergi_no=bilgi.vergi_no or "",
        vergi_dairesi=bilgi.vergi_dairesi or "",
        adres=bilgi.adres or "",
        sehir=bilgi.il or "",
        ilce=bilgi.ilce or "",
        ulke=bilgi.ulke or "Türkiye",
        email=bilgi.email or "",
        telefon=bilgi.telefon or "",
        ad=bilgi.ad or "",
        soyad=bilgi.soyad or "",
        posta_kodu=bilgi.posta_kodu or "",
    )


def _to_domain(
    irsaliye: Irsaliye, gonderen: TarafBilgi, alici: TarafBilgi, urunler: dict[uuid.UUID, tuple[str, str]]
) -> DomainIrsaliye:
    try:
        teslimat = TeslimatAdresi(
            adres=irsaliye.teslimat_adres or alici.adres or "",
            sehir=irsaliye.teslimat_il or alici.il or "",
            ilce=irsaliye.teslimat_ilce or alici.ilce or "",
            posta_kodu=irsaliye.teslimat_posta_kodu or alici.posta_kodu or "",
            ulke=alici.ulke or "Türkiye",
        )
        satirlar = []
        for satir in irsaliye.satirlar:
            kod, ad = urunler.get(satir.urun_id, ("", ""))
            satirlar.append(
                DomainSatir(
                    ad=satir.aciklama or ad or "Kalem",
                    miktar=satir.miktar,
                    birim_kodu=birim_kodu(satir.birim),
                    urun_kodu=kod,
                )
            )
        return DomainIrsaliye(
            no=irsaliye.no or "",
            tarih=irsaliye.tarih,
            saat=irsaliye.created_at.astimezone(ISTANBUL).time().replace(microsecond=0),
            sevk_tarihi=irsaliye.sevk_tarihi or irsaliye.tarih,
            gonderen=_taraf(gonderen),
            alici=_taraf(alici),
            satirlar=satirlar,
            uuid=str(_ettn(irsaliye.id)),
            plaka=irsaliye.arac_plaka or "",
            sofor_adi=irsaliye.sofor_adi or "",
            sofor_tckn=irsaliye.sofor_tckn or "",
            teslimat=teslimat,
            notlar=[irsaliye.aciklama] if irsaliye.aciklama else [],
        )
    except ValueError as exc:
        raise ValidationFailure(str(exc))


async def build_xml(session: AsyncSession, irsaliye_id: uuid.UUID) -> tuple[Irsaliye, bytes]:
    irsaliye = await load(session, irsaliye_id)
    if irsaliye.tip != IrsaliyeTip.satis.value:
        raise ValidationFailure("Yalnızca satış irsaliyesi e-İrsaliye olarak üretilebilir")
    if irsaliye.durum not in XML_DURUMLAR:
        raise ValidationFailure("Yalnızca onaylı irsaliye e-İrsaliye olarak üretilebilir")
    if irsaliye.no is None or not GIB_NO_PATTERN.match(irsaliye.no):
        raise ValidationFailure("İrsaliye numarası GİB formatında değil")
    gonderen, alici = await fatura_service.belge_taraflari(session, irsaliye)
    if gonderen is None:
        raise FirmaProfiliEksik()
    if alici is None or not alici.vergi_no:
        raise ValidationFailure("Carinin vergi_no alanı boş")
    urun_ids = {s.urun_id for s in irsaliye.satirlar}
    rows = await session.execute(select(Urun.id, Urun.kod, Urun.ad).where(Urun.id.in_(urun_ids)))
    urunler = {row[0]: (row[1], row[2]) for row in rows}
    domain = _to_domain(irsaliye, gonderen, alici, urunler)
    try:
        xml = build_despatch_xml(domain)
    except ValueError as exc:
        raise ValidationFailure(str(exc))
    return irsaliye, xml
