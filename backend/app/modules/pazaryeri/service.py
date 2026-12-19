from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from pydantic import ValidationError
from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import secretbox
from app.core.zaman import bugun_istanbul
from app.domain.money import ZERO, round_amount, round_unit_price
from app.modules.cari.kimlik import ad_soyad_ayir, kimlik_hatasi
from app.modules.cari.models import Cari
from app.modules.cari.schemas import CariCreate
from app.modules.fatura import service as fatura_service
from app.modules.fatura.schemas import FaturaCreate, SatirIn
from app.modules.pazaryeri import providers
from app.modules.pazaryeri.models import PazaryeriBaglanti, PazaryeriSiparis, UrunEsleme
from app.modules.pazaryeri.providers import (
    DURUM_IADE,
    DURUM_IPTAL,
    NormalSiparis,
    ProviderError,
    SiparisMusteri,
    get_provider,
)
from app.modules.pazaryeri.schemas import (
    SENKRON_MAKS_GUN,
    BaglantiCreate,
    EslemeCreate,
    FaturalaOut,
    SenkronIstek,
    SenkronOut,
    SiparisOut,
    SiparisSatirOut,
    TopluFaturalaSonuc,
)
from app.modules.stok.models import Urun

SENKRON_VARSAYILAN_GUN = 7
SIPARIS_UNIQUE = "uq_pazaryeri_siparisleri_siparis"
GIDER_BILGISI = (
    "Komisyon ve kargo bilgi amaçlı kaydedildi; gider faturası veya fişi oluşturulmadı. "
    "Gerekirse muhasebe ekranından gider kaydı açın."
)


class PazaryeriError(Exception):
    pass


class NotFoundError(PazaryeriError):
    pass


class StateError(PazaryeriError):
    pass


class ValidationFailure(PazaryeriError):
    pass


class EslemesizSatirlar(PazaryeriError):
    def __init__(self, liste: list[dict[str, Any]]) -> None:
        super().__init__(f"{len(liste)} sipariş satırı ürüne eşlenmemiş")
        self.liste = liste


def _maske(son4: str | None) -> str | None:
    return f"****{son4}" if son4 else None


def _baglanti_bilgileri(row: PazaryeriBaglanti) -> dict[str, str | None]:
    try:
        return json.loads(secretbox.coz(row.api_bilgileri_sifreli))
    except (ValueError, json.JSONDecodeError) as exc:
        raise StateError("Bağlantı bilgileri çözülemedi") from exc


async def _baglanti_getir(session: AsyncSession, baglanti_id: uuid.UUID) -> PazaryeriBaglanti:
    row = await session.get(PazaryeriBaglanti, baglanti_id)
    if row is None:
        raise NotFoundError("Pazaryeri bağlantısı bulunamadı")
    return row


async def baglanti_ekle(session: AsyncSession, tenant_id: uuid.UUID, data: BaglantiCreate) -> PazaryeriBaglanti:
    gizli = {
        "api_anahtar": data.api_anahtar,
        "api_gizli": data.api_gizli.get_secret_value() if data.api_gizli is not None else None,
    }
    row = PazaryeriBaglanti(
        tenant_id=tenant_id,
        pazaryeri=data.pazaryeri,
        ad=data.ad,
        api_anahtar_son4=data.api_anahtar[-4:] if data.api_anahtar else None,
        api_bilgileri_sifreli=secretbox.sifrele(json.dumps(gizli)),
    )
    session.add(row)
    await session.flush()
    return row


async def baglanti_listele(session: AsyncSession) -> list[PazaryeriBaglanti]:
    stmt = select(PazaryeriBaglanti).order_by(PazaryeriBaglanti.created_at, PazaryeriBaglanti.id)
    return list((await session.scalars(stmt)).all())


async def baglanti_sil(session: AsyncSession, baglanti_id: uuid.UUID) -> None:
    row = await _baglanti_getir(session, baglanti_id)
    await session.delete(row)
    await session.flush()


def baglanti_maske(row: PazaryeriBaglanti) -> str | None:
    return _maske(row.api_anahtar_son4)


def _satir_kaydi(satir: Any) -> dict[str, Any]:
    return {
        "barkod": satir.barkod,
        "stok_kodu": satir.stok_kodu,
        "ad": satir.ad,
        "miktar": str(satir.miktar),
        "birim_fiyat": str(satir.birim_fiyat),
        "kdv_orani": satir.kdv_orani,
        "komisyon": str(satir.komisyon),
        "kargo": str(satir.kargo),
    }


def _siparis_degerleri(tenant_id: uuid.UUID, baglanti: PazaryeriBaglanti, s: NormalSiparis) -> dict[str, Any]:
    satirlar = [_satir_kaydi(x) for x in s.satirlar]
    toplam = round_amount(sum((x.miktar * x.birim_fiyat for x in s.satirlar), ZERO))
    if not s.satirlar:
        durum, hata = "hata", "Sipariş satırı yok"
    elif s.durum in (DURUM_IPTAL, DURUM_IADE):
        durum, hata = "iptal", None
    else:
        durum, hata = "yeni", None
    return {
        "tenant_id": tenant_id,
        "baglanti_id": baglanti.id,
        "pazaryeri": baglanti.pazaryeri,
        "siparis_no": s.siparis_no,
        "siparis_tarihi": s.tarih,
        "pazaryeri_durumu": s.pazaryeri_durumu,
        "durum": durum,
        "hata_mesaji": hata,
        "musteri_ad": s.musteri.ad,
        "musteri_tckn_vkn": s.musteri.tckn_vkn,
        "musteri_adres": s.musteri.adres,
        "toplam_kdv_dahil": toplam,
        "komisyon_tutari": round_amount(s.komisyon),
        "kargo_tutari": round_amount(s.kargo),
        "satirlar": satirlar,
        "ham": s.ham,
        "iptal_uyari": False,
    }


async def _siparis_kaydet(
    session: AsyncSession, tenant_id: uuid.UUID, baglanti: PazaryeriBaglanti, s: NormalSiparis
) -> str:
    degerler = _siparis_degerleri(tenant_id, baglanti, s)
    ekle = (
        pg_insert(PazaryeriSiparis)
        .values(id=uuid.uuid4(), **degerler)
        .on_conflict_do_nothing(constraint=SIPARIS_UNIQUE)
        .returning(PazaryeriSiparis.id)
    )
    if (await session.execute(ekle)).scalar_one_or_none() is not None:
        return "yeni"
    mevcut = await session.scalar(
        select(PazaryeriSiparis)
        .where(PazaryeriSiparis.pazaryeri == baglanti.pazaryeri, PazaryeriSiparis.siparis_no == s.siparis_no)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if mevcut is None:
        return "degismedi"
    if mevcut.durum == "faturalandi":
        if degerler["durum"] == "iptal" and not mevcut.iptal_uyari:
            mevcut.iptal_uyari = True
            mevcut.pazaryeri_durumu = s.pazaryeri_durumu
            return "iptal_uyari"
        return "degismedi"
    if mevcut.durum in ("yeni", "hata") and degerler["durum"] != mevcut.durum:
        mevcut.durum = degerler["durum"]
        mevcut.hata_mesaji = degerler["hata_mesaji"]
        mevcut.pazaryeri_durumu = s.pazaryeri_durumu
        mevcut.guncelleme_zamani = datetime.now(timezone.utc)
        return "guncellenen"
    return "degismedi"


def _senkron_araligi(istek: SenkronIstek) -> tuple[date, date]:
    bitis = istek.bitis or bugun_istanbul()
    baslangic = istek.baslangic or bitis - timedelta(days=SENKRON_VARSAYILAN_GUN)
    if bitis < baslangic:
        raise ValidationFailure("bitis baslangictan once olamaz")
    if (bitis - baslangic).days > SENKRON_MAKS_GUN:
        raise ValidationFailure(f"senkron araligi en fazla {SENKRON_MAKS_GUN} gun olabilir")
    return baslangic, bitis


async def senkron(
    session: AsyncSession, tenant_id: uuid.UUID, baglanti_id: uuid.UUID, istek: SenkronIstek
) -> SenkronOut:
    baglanti = await _baglanti_getir(session, baglanti_id)
    if not baglanti.aktif:
        raise StateError("Pazaryeri bağlantısı pasif")
    baslangic, bitis = _senkron_araligi(istek)
    provider = _saglayici(baglanti)
    try:
        siparisler = await provider.siparisleri_getir(baslangic, bitis)
    except ProviderError as exc:
        raise ValidationFailure(str(exc))
    sayac = {"yeni": 0, "guncellenen": 0, "iptal_uyari": 0}
    for siparis in siparisler:
        sonuc = await _siparis_kaydet(session, tenant_id, baglanti, siparis)
        if sonuc in sayac:
            sayac[sonuc] += 1
    baglanti.son_senkron = datetime.now(timezone.utc)
    await session.flush()
    return SenkronOut(
        toplam=len(siparisler),
        yeni=sayac["yeni"],
        guncellenen=sayac["guncellenen"],
        iptal_uyari=sayac["iptal_uyari"],
    )


def _saglayici(baglanti: PazaryeriBaglanti) -> providers.MarketplaceProvider:
    try:
        return get_provider(baglanti.pazaryeri, _baglanti_bilgileri(baglanti))
    except ProviderError as exc:
        raise ValidationFailure(str(exc))


def siparis_out(row: PazaryeriSiparis) -> SiparisOut:
    return SiparisOut(
        id=row.id,
        baglanti_id=row.baglanti_id,
        pazaryeri=row.pazaryeri,
        siparis_no=row.siparis_no,
        siparis_tarihi=row.siparis_tarihi,
        pazaryeri_durumu=row.pazaryeri_durumu,
        durum=row.durum,
        hata_mesaji=row.hata_mesaji,
        musteri_ad=row.musteri_ad,
        musteri_tckn_vkn=row.musteri_tckn_vkn,
        musteri_adres=row.musteri_adres,
        toplam_kdv_dahil=row.toplam_kdv_dahil,
        komisyon_tutari=row.komisyon_tutari,
        kargo_tutari=row.kargo_tutari,
        satirlar=[
            SiparisSatirOut(
                sira=i,
                barkod=s["barkod"],
                stok_kodu=s["stok_kodu"],
                ad=s["ad"],
                miktar=Decimal(s["miktar"]),
                birim_fiyat=Decimal(s["birim_fiyat"]),
                kdv_orani=int(s["kdv_orani"]),
                komisyon=Decimal(s["komisyon"]),
                kargo=Decimal(s["kargo"]),
            )
            for i, s in enumerate(row.satirlar)
        ],
        cari_id=row.cari_id,
        fatura_id=row.fatura_id,
        iptal_uyari=row.iptal_uyari,
    )


async def siparis_getir(session: AsyncSession, siparis_id: uuid.UUID) -> PazaryeriSiparis:
    row = await session.get(PazaryeriSiparis, siparis_id)
    if row is None:
        raise NotFoundError("Pazaryeri siparişi bulunamadı")
    return row


async def siparis_listele(
    session: AsyncSession,
    *,
    durum: str | None = None,
    pazaryeri: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[PazaryeriSiparis]:
    stmt = (
        select(PazaryeriSiparis)
        .order_by(PazaryeriSiparis.siparis_tarihi.desc(), PazaryeriSiparis.siparis_no.desc(), PazaryeriSiparis.id)
        .limit(limit)
        .offset(offset)
    )
    if durum is not None:
        stmt = stmt.where(PazaryeriSiparis.durum == durum)
    if pazaryeri is not None:
        stmt = stmt.where(PazaryeriSiparis.pazaryeri == pazaryeri)
    return list((await session.scalars(stmt)).all())


async def _esleme_bul(
    session: AsyncSession, tenant_id: uuid.UUID, pazaryeri: str, barkod: str | None, stok_kodu: str | None
) -> uuid.UUID | None:
    if barkod:
        urun_id = await session.scalar(
            select(UrunEsleme.urun_id).where(UrunEsleme.pazaryeri == pazaryeri, UrunEsleme.barkod == barkod)
        )
        if urun_id is not None:
            return urun_id
    if stok_kodu:
        urun_id = await session.scalar(
            select(UrunEsleme.urun_id).where(UrunEsleme.pazaryeri == pazaryeri, UrunEsleme.stok_kodu == stok_kodu)
        )
        if urun_id is not None:
            return urun_id
        urun_id = await session.scalar(select(Urun.id).where(Urun.kod == stok_kodu, Urun.aktif.is_(True)))
        if urun_id is not None:
            await session.execute(
                pg_insert(UrunEsleme)
                .values(
                    id=uuid.uuid4(),
                    tenant_id=tenant_id,
                    pazaryeri=pazaryeri,
                    barkod=barkod,
                    stok_kodu=stok_kodu,
                    urun_id=urun_id,
                )
                .on_conflict_do_nothing()
            )
            return urun_id
    return None


def _vergi_no(tckn_vkn: str | None) -> str | None:
    if tckn_vkn and tckn_vkn.isdigit() and len(tckn_vkn) in (10, 11):
        return tckn_vkn
    return None


async def _cari_bul_veya_olustur(session: AsyncSession, tenant_id: uuid.UUID, musteri: SiparisMusteri) -> Cari:
    vergi = _vergi_no(musteri.tckn_vkn)
    ad: str | None = None
    soyad: str | None = None
    if vergi is not None and len(vergi) == 11:
        ad, soyad = ad_soyad_ayir(musteri.ad)
    if vergi is not None and kimlik_hatasi(vergi, ad, soyad) is not None:
        vergi = None
        ad = soyad = None
    if vergi is not None:
        cari = await session.scalar(select(Cari).where(Cari.vergi_no == vergi))
    else:
        cari = await session.scalar(
            select(Cari).where(Cari.vergi_no.is_(None), Cari.tip == "musteri", Cari.unvan == musteri.ad)
        )
    if cari is not None:
        return cari
    try:
        data = CariCreate(unvan=musteri.ad, vergi_no=vergi, tip="musteri", adres=musteri.adres, ad=ad, soyad=soyad)
    except ValidationError as exc:
        raise ValidationFailure(f"Müşteri bilgisi cari olarak kaydedilemedi: {exc.errors()[0]['msg']}")
    cari = Cari(tenant_id=tenant_id, **data.model_dump())
    session.add(cari)
    await session.flush()
    return cari


def kdv_haric_birim(miktar: Decimal, birim_kdv_dahil: Decimal, kdv_orani: int) -> tuple[Decimal, Decimal]:
    toplam = round_amount(miktar * birim_kdv_dahil)
    matrah = round_amount(toplam * 100 / (100 + kdv_orani))
    return matrah, round_unit_price(matrah / miktar)


async def faturala(session: AsyncSession, tenant_id: uuid.UUID, siparis_id: uuid.UUID) -> FaturalaOut:
    siparis = await session.scalar(
        select(PazaryeriSiparis)
        .where(PazaryeriSiparis.id == siparis_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if siparis is None:
        raise NotFoundError("Pazaryeri siparişi bulunamadı")
    if siparis.durum == "iptal":
        raise StateError("İptal veya iade edilmiş sipariş faturalanamaz")
    if siparis.durum == "hata":
        raise StateError(f"Hatalı sipariş faturalanamaz: {siparis.hata_mesaji}")
    if siparis.durum == "faturalandi" and siparis.fatura_id is not None:
        raise StateError("Sipariş zaten faturalandı")

    eslemesiz: list[dict[str, Any]] = []
    urun_idler: list[uuid.UUID] = []
    for i, satir in enumerate(siparis.satirlar):
        urun_id = await _esleme_bul(session, tenant_id, siparis.pazaryeri, satir["barkod"], satir["stok_kodu"])
        if urun_id is None:
            eslemesiz.append({"sira": i, "barkod": satir["barkod"], "stok_kodu": satir["stok_kodu"], "ad": satir["ad"]})
        else:
            urun_idler.append(urun_id)
    if eslemesiz:
        raise EslemesizSatirlar(eslemesiz)

    musteri = SiparisMusteri(ad=siparis.musteri_ad, tckn_vkn=siparis.musteri_tckn_vkn, adres=siparis.musteri_adres)
    cari = await _cari_bul_veya_olustur(session, tenant_id, musteri)

    beklenen_matrah = ZERO
    girdiler: list[SatirIn] = []
    for satir, urun_id in zip(siparis.satirlar, urun_idler):
        miktar = Decimal(satir["miktar"])
        kdv = int(satir["kdv_orani"])
        matrah_satir, birim = kdv_haric_birim(miktar, Decimal(satir["birim_fiyat"]), kdv)
        beklenen_matrah += matrah_satir
        try:
            girdiler.append(
                SatirIn(urun_id=urun_id, aciklama=satir["ad"], miktar=miktar, birim_fiyat=birim, kdv_orani=kdv)
            )
        except ValidationError as exc:
            raise ValidationFailure(f"Sipariş satırı geçersiz: {exc.errors()[0]['msg']}")

    try:
        data = FaturaCreate(
            tip="satis",
            cari_id=cari.id,
            tarih=siparis.siparis_tarihi,
            aciklama=f"{siparis.pazaryeri} sipariş {siparis.siparis_no}",
            satirlar=girdiler,
        )
    except ValidationError as exc:
        raise ValidationFailure(str(exc.errors()[0]["msg"]))
    try:
        fatura = await fatura_service.create(session, tenant_id, data)
    except (fatura_service.NotFoundError, fatura_service.StateError, fatura_service.ValidationFailure) as exc:
        raise ValidationFailure(str(exc))

    siparis.cari_id = cari.id
    siparis.fatura_id = fatura.id
    siparis.durum = "faturalandi"
    siparis.hata_mesaji = None
    await session.flush()
    return FaturalaOut(
        siparis_id=siparis.id,
        fatura_id=fatura.id,
        cari_id=cari.id,
        matrah=fatura.matrah,
        kdv=fatura.kdv_toplam,
        genel_toplam=fatura.genel_toplam,
        komisyon_tutari=siparis.komisyon_tutari,
        kargo_tutari=siparis.kargo_tutari,
        gider_bilgisi=GIDER_BILGISI,
        yuvarlama_farki=fatura.matrah - beklenen_matrah,
    )


async def toplu_faturala(
    session: AsyncSession, tenant_id: uuid.UUID, siparis_ids: list[uuid.UUID]
) -> list[TopluFaturalaSonuc]:
    sonuclar: list[TopluFaturalaSonuc] = []
    for siparis_id in siparis_ids:
        try:
            async with session.begin_nested():
                cikti = await faturala(session, tenant_id, siparis_id)
            sonuclar.append(TopluFaturalaSonuc(siparis_id=siparis_id, basarili=True, fatura_id=cikti.fatura_id))
        except PazaryeriError as exc:
            sonuclar.append(TopluFaturalaSonuc(siparis_id=siparis_id, basarili=False, hata=str(exc)))
    return sonuclar


async def esleme_ekle(session: AsyncSession, tenant_id: uuid.UUID, data: EslemeCreate) -> UrunEsleme:
    urun = await session.get(Urun, data.urun_id)
    if urun is None:
        raise NotFoundError("Ürün bulunamadı")
    kosullar = []
    if data.barkod is not None:
        kosullar.append(UrunEsleme.barkod == data.barkod)
    if data.stok_kodu is not None:
        kosullar.append(UrunEsleme.stok_kodu == data.stok_kodu)
    mevcutlar = list(
        (
            await session.scalars(
                select(UrunEsleme).where(UrunEsleme.pazaryeri == data.pazaryeri, or_(*kosullar))
            )
        ).all()
    )
    if mevcutlar:
        for row in mevcutlar:
            row.urun_id = urun.id
        await session.flush()
        return mevcutlar[0]
    row = UrunEsleme(
        tenant_id=tenant_id,
        pazaryeri=data.pazaryeri,
        barkod=data.barkod,
        stok_kodu=data.stok_kodu,
        urun_id=urun.id,
    )
    session.add(row)
    await session.flush()
    return row


async def esleme_listele(session: AsyncSession, pazaryeri: str | None) -> list[UrunEsleme]:
    stmt = select(UrunEsleme).order_by(UrunEsleme.created_at, UrunEsleme.id)
    if pazaryeri is not None:
        stmt = stmt.where(UrunEsleme.pazaryeri == pazaryeri)
    return list((await session.scalars(stmt)).all())


async def esleme_sil(session: AsyncSession, esleme_id: uuid.UUID) -> None:
    row = await session.get(UrunEsleme, esleme_id)
    if row is None:
        raise NotFoundError("Eşleme bulunamadı")
    await session.delete(row)
    await session.flush()
