from __future__ import annotations

import uuid
from decimal import ROUND_HALF_UP, Decimal

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.tax import DiscountType, LineInput, compute_document, compute_line
from app.modules.cari.models import Cari
from app.modules.fatura import service as fatura_service
from app.modules.fatura.schemas import FaturaCreate, SatirIn
from app.modules.gelen_fatura import arsiv
from app.modules.gelen_fatura.errors import GelenFaturaHata
from app.modules.gelen_fatura.models import (
    DURUM_AKTARILDI,
    DURUM_ONIZLEME,
    GelenFatura,
    GelenUrunEslemesi,
)
from app.modules.gelen_fatura.parser import GelenSatir, GelenVeri, parse_ubl
from app.modules.gelen_fatura.schemas import (
    AktarIstek,
    AktarYanit,
    GelenFaturaOzet,
    Mutabakat,
    OnizlemeIcerik,
    OnizlemeSatir,
    OnizlemeSonuc,
    OnizlemeYanit,
    SaticiOzet,
    TedarikciOzet,
    ToplamOzet,
    UrunOneri,
)
from app.modules.stok.models import Urun

TRY = "TRY"
TEDARIKCI = "tedarikci"
ULKE = "Türkiye"
BIRIM_KUANTUM = Decimal("0.0001")
TUTAR_KUANTUM = Decimal("0.01")


def _kes(deger: str | None, uzunluk: int) -> str | None:
    if deger is None:
        return None
    return deger[:uzunluk]


def _kes4(deger: Decimal) -> Decimal:
    return deger.quantize(BIRIM_KUANTUM, rounding=ROUND_HALF_UP)


def _tutar_metni(deger: Decimal) -> str:
    return format(deger.quantize(TUTAR_KUANTUM, rounding=ROUND_HALF_UP), "f")


def _satir_girdisi(satir: GelenSatir, urun_id: uuid.UUID | None) -> SatirIn:
    pay, payda = satir.tevkifat if satir.tevkifat is not None else (None, None)
    try:
        return SatirIn(
            urun_id=urun_id,
            aciklama=satir.ad,
            miktar=_kes4(satir.miktar),
            birim=satir.birim_kodu,
            birim_fiyat=_kes4(satir.birim_fiyat),
            iskonto_tutar=_kes4(satir.iskonto_tutar) if satir.iskonto_tutar is not None else None,
            kdv_orani=satir.kdv_orani,
            tevkifat_pay=pay,
            tevkifat_payda=payda,
            tevkifat_kodu=satir.tevkifat_kodu,
            istisna_kodu=satir.istisna_kodu,
            istisna_sebebi=satir.istisna_sebebi,
        )
    except ValidationError as exc:
        raise GelenFaturaHata(422, f"Satır {satir.sira}: {exc.errors()[0]['msg']}")


def _taslak_genel_toplam(girdiler: list[SatirIn]) -> Decimal:
    hesaplar = []
    for girdi in girdiler:
        if girdi.iskonto_tutar is not None:
            tip, deger = DiscountType.AMOUNT, girdi.iskonto_tutar
        else:
            tip, deger = DiscountType.NONE, Decimal("0")
        withholding = (
            (girdi.tevkifat_pay, girdi.tevkifat_payda) if girdi.tevkifat_pay is not None else None
        )
        try:
            hesaplar.append(
                compute_line(
                    LineInput(
                        quantity=girdi.miktar,
                        unit_price=girdi.birim_fiyat,
                        kdv_rate=Decimal(girdi.kdv_orani),
                        discount_type=tip,
                        discount_value=deger,
                        withholding=withholding,
                    )
                )
            )
        except ValueError as exc:
            raise GelenFaturaHata(422, f"Satır hesaplanamadı: {exc}")
    return compute_document(hesaplar).grand_total


def _mutabakat(odenecek: Decimal, taslak: Decimal, para_birimi: str) -> Mutabakat:
    fark = odenecek - taslak
    if fark == 0:
        return Mutabakat(odenecek_tutar=odenecek, taslak_genel_toplam=taslak, fark=fark, uyari=False, mesaj=None)
    mesaj = (
        f"XML ödenecek tutar {_tutar_metni(odenecek)} {para_birimi}, taslak genel toplamı "
        f"{_tutar_metni(taslak)} {para_birimi}; fark {_tutar_metni(fark)} {para_birimi} "
        "(kuruş yuvarlamaları dahil)"
    )
    return Mutabakat(odenecek_tutar=odenecek, taslak_genel_toplam=taslak, fark=fark, uyari=True, mesaj=mesaj)


async def _cari_bul(session: AsyncSession, vkn: str) -> Cari | None:
    return await session.scalar(select(Cari).where(Cari.vergi_no == vkn))


async def _mevcut_kayit(session: AsyncSession, ettn: str) -> GelenFatura | None:
    return await session.scalar(select(GelenFatura).where(GelenFatura.ettn == ettn))


async def _hafiza_urunu(session: AsyncSession, tedarikci_id: uuid.UUID, satici_kodu: str) -> Urun | None:
    stmt = (
        select(Urun)
        .join(GelenUrunEslemesi, GelenUrunEslemesi.urun_id == Urun.id)
        .where(
            GelenUrunEslemesi.tedarikci_id == tedarikci_id,
            GelenUrunEslemesi.satici_kodu == satici_kodu,
            Urun.aktif.is_(True),
        )
    )
    return await session.scalar(stmt)


async def _onerileri(
    session: AsyncSession, tedarikci_id: uuid.UUID | None, satirlar: list[GelenSatir]
) -> dict[int, UrunOneri]:
    kodlar = {s.satici_kodu for s in satirlar if s.satici_kodu}
    hafiza: dict[str, Urun] = {}
    if tedarikci_id is not None and kodlar:
        hafiza_satirlar = await session.execute(
            select(GelenUrunEslemesi.satici_kodu, Urun)
            .join(Urun, Urun.id == GelenUrunEslemesi.urun_id)
            .where(
                GelenUrunEslemesi.tedarikci_id == tedarikci_id,
                GelenUrunEslemesi.satici_kodu.in_(kodlar),
                Urun.aktif.is_(True),
            )
        )
        hafiza = {kod: urun for kod, urun in hafiza_satirlar.all()}
    kod_urunleri: dict[str, Urun] = {}
    if kodlar:
        kod_satirlar = await session.scalars(select(Urun).where(Urun.kod.in_(kodlar), Urun.aktif.is_(True)))
        kod_urunleri = {urun.kod: urun for urun in kod_satirlar.all()}
    adlar = {s.ad.lower() for s in satirlar if s.satici_kodu not in hafiza and s.satici_kodu not in kod_urunleri}
    ad_urunleri: dict[str, Urun] = {}
    if adlar:
        ad_satirlar = await session.execute(
            select(func.lower(Urun.ad).label("ad_kucuk"), Urun)
            .where(func.lower(Urun.ad).in_(adlar), Urun.aktif.is_(True))
            .order_by(Urun.created_at, Urun.id)
        )
        for ad_kucuk, urun in ad_satirlar.all():
            ad_urunleri.setdefault(ad_kucuk, urun)

    sonuc: dict[int, UrunOneri] = {}
    for satir in satirlar:
        aday: tuple[Urun, str] | None = None
        if satir.satici_kodu and satir.satici_kodu in hafiza:
            aday = (hafiza[satir.satici_kodu], "hafiza")
        elif satir.satici_kodu and satir.satici_kodu in kod_urunleri:
            aday = (kod_urunleri[satir.satici_kodu], "kod")
        elif satir.ad.lower() in ad_urunleri:
            aday = (ad_urunleri[satir.ad.lower()], "ad")
        if aday is not None:
            urun, kaynak = aday
            sonuc[satir.sira] = UrunOneri(urun_id=urun.id, kod=urun.kod, ad=urun.ad, kaynak=kaynak)
    return sonuc


async def _icerik(
    session: AsyncSession,
    gelen_id: uuid.UUID,
    veri: GelenVeri,
    durum: str,
    fatura_id: uuid.UUID | None,
    cari: Cari | None,
) -> OnizlemeIcerik:
    satirlar: list[OnizlemeSatir] = []
    girdiler: list[SatirIn] = []
    tedarikci_id = cari.id if cari is not None else None
    oneriler = await _onerileri(session, tedarikci_id, veri.satirlar)
    for satir in veri.satirlar:
        girdiler.append(_satir_girdisi(satir, None))
        satirlar.append(
            OnizlemeSatir(
                sira=satir.sira,
                ad=satir.ad,
                satici_kodu=satir.satici_kodu,
                miktar=satir.miktar,
                birim_kodu=satir.birim_kodu,
                birim_fiyat=satir.birim_fiyat,
                iskonto_tutar=satir.iskonto_tutar,
                kdv_orani=satir.kdv_orani,
                tevkifat_kodu=satir.tevkifat_kodu,
                tevkifat_pay=satir.tevkifat[0] if satir.tevkifat else None,
                tevkifat_payda=satir.tevkifat[1] if satir.tevkifat else None,
                istisna_kodu=satir.istisna_kodu,
                istisna_sebebi=satir.istisna_sebebi,
                oneri=oneriler.get(satir.sira),
            )
        )
    taslak = _taslak_genel_toplam(girdiler)
    satici = veri.satici
    return OnizlemeIcerik(
        gelen_fatura_id=gelen_id,
        durum=durum,
        fatura_id=fatura_id,
        ettn=veri.ettn,
        fatura_no=veri.fatura_no,
        tarih=veri.tarih,
        profil=veri.profil,
        tip=veri.tip,
        para_birimi=veri.para_birimi,
        kur=veri.kur,
        satici=SaticiOzet(
            vkn=satici.vkn,
            unvan=satici.unvan,
            vergi_dairesi=satici.vergi_dairesi,
            adres=satici.adres,
            ilce=satici.ilce,
            il=satici.il,
        ),
        tedarikci=TedarikciOzet(
            id=cari.id if cari is not None else None,
            unvan=cari.unvan if cari is not None else satici.unvan,
            vergi_no=satici.vkn,
            yeni=cari is None,
        ),
        satirlar=satirlar,
        toplam=ToplamOzet(
            matrah=veri.matrah,
            kdv=veri.kdv_toplam,
            tevkifat=veri.tevkifat_toplam,
            odenecek=veri.odenecek,
        ),
        mutabakat=_mutabakat(veri.odenecek, taslak, veri.para_birimi),
        uyarilar=list(veri.uyarilar),
    )


async def _tek_onizle(
    session: AsyncSession, tenant_id: uuid.UUID, dosya_adi: str, icerik: bytes
) -> OnizlemeSonuc:
    veri = parse_ubl(icerik)
    if veri.odenecek < 0:
        raise GelenFaturaHata(422, "Negatif ödenecek tutarlı fatura desteklenmez")
    mevcut = await _mevcut_kayit(session, veri.ettn)
    if mevcut is not None:
        mesaj = (
            "Bu fatura daha önce taslağa aktarılmış"
            if mevcut.durum == DURUM_AKTARILDI
            else "Bu fatura zaten önizlemede"
        )
        raise GelenFaturaHata(409, mesaj, mevcut.id)

    gelen_id = uuid.uuid4()
    cari = await _cari_bul(session, veri.satici.vkn)
    icerik_yaniti = await _icerik(session, gelen_id, veri, DURUM_ONIZLEME, None, cari)
    kayit = GelenFatura(
        id=gelen_id,
        tenant_id=tenant_id,
        ettn=veri.ettn,
        dosya_adi=dosya_adi[:255],
        fatura_no=veri.fatura_no,
        tarih=veri.tarih,
        profil=veri.profil,
        tip=veri.tip,
        para_birimi=veri.para_birimi,
        satici_vkn=veri.satici.vkn,
        satici_unvan=veri.satici.unvan[:255],
        odenecek_tutar=veri.odenecek,
        durum=DURUM_ONIZLEME,
        cari_id=cari.id if cari is not None else None,
        xml_ham=icerik,
    )
    try:
        async with session.begin_nested():
            session.add(kayit)
            await session.flush()
    except IntegrityError:
        raise GelenFaturaHata(409, "Bu fatura daha önce içe aktarılmış")
    return OnizlemeSonuc(dosya=dosya_adi, durum="onizleme", gelen_fatura_id=gelen_id, onizleme=icerik_yaniti)


async def onizle(
    session: AsyncSession, tenant_id: uuid.UUID, dosya_adi: str, icerik: bytes
) -> OnizlemeYanit:
    ayiklama = arsiv.ayikla(dosya_adi, icerik)
    if not ayiklama.zip_mi:
        ad, xml = ayiklama.dosyalar[0]
        return OnizlemeYanit(sonuclar=[await _tek_onizle(session, tenant_id, ad, xml)])

    sonuclar: list[OnizlemeSonuc] = []
    for ad, xml in ayiklama.dosyalar:
        try:
            sonuclar.append(await _tek_onizle(session, tenant_id, ad, xml))
        except GelenFaturaHata as exc:
            sonuclar.append(
                OnizlemeSonuc(
                    dosya=ad,
                    durum="mukerrer" if exc.status == 409 else "hata",
                    gelen_fatura_id=exc.gelen_fatura_id,
                    hata=exc.mesaj,
                )
            )
    return OnizlemeYanit(sonuclar=sonuclar)


async def _kayit_getir(session: AsyncSession, gelen_id: uuid.UUID, kilitle: bool = False) -> GelenFatura:
    stmt = select(GelenFatura).where(GelenFatura.id == gelen_id)
    if kilitle:
        stmt = stmt.with_for_update()
    kayit = await session.scalar(stmt)
    if kayit is None:
        raise GelenFaturaHata(404, "Gelen fatura bulunamadı")
    return kayit


async def goster(session: AsyncSession, gelen_id: uuid.UUID) -> OnizlemeIcerik:
    kayit = await _kayit_getir(session, gelen_id)
    veri = parse_ubl(bytes(kayit.xml_ham))
    cari = await _cari_bul(session, veri.satici.vkn)
    return await _icerik(session, kayit.id, veri, kayit.durum, kayit.fatura_id, cari)


async def listele(
    session: AsyncSession, durum: str | None, limit: int, offset: int
) -> list[GelenFaturaOzet]:
    stmt = select(GelenFatura).order_by(GelenFatura.created_at.desc(), GelenFatura.id).limit(limit).offset(offset)
    if durum is not None:
        stmt = stmt.where(GelenFatura.durum == durum)
    kayitlar = (await session.scalars(stmt)).all()
    return [GelenFaturaOzet.model_validate(k) for k in kayitlar]


async def _tedarikci_olustur(session: AsyncSession, tenant_id: uuid.UUID, veri: GelenVeri) -> Cari:
    satici = veri.satici
    cari = Cari(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        unvan=_kes(satici.unvan, 255) or satici.vkn,
        vergi_no=satici.vkn,
        tip=TEDARIKCI,
        adres=satici.adres,
        il=_kes(satici.il, 64),
        ilce=_kes(satici.ilce, 64),
        vergi_dairesi=_kes(satici.vergi_dairesi, 128),
        ulke=ULKE,
    )
    try:
        async with session.begin_nested():
            session.add(cari)
            await session.flush()
    except IntegrityError:
        raise GelenFaturaHata(409, "Tedarikçi aynı anda oluşturuldu, lütfen tekrar deneyin")
    return cari


def _secimler(istek: AktarIstek) -> dict[int, uuid.UUID | None]:
    if istek.satirlar is None:
        return {}
    return {s.sira: s.urun_id for s in istek.satirlar}


async def _secilen_urunleri_dogrula(session: AsyncSession, secimler: dict[int, uuid.UUID | None]) -> None:
    ids = {u for u in secimler.values() if u is not None}
    if not ids:
        return
    bulunan = set((await session.scalars(select(Urun.id).where(Urun.id.in_(ids), Urun.aktif.is_(True)))).all())
    if bulunan != ids:
        raise GelenFaturaHata(422, "Seçilen ürünlerden biri bulunamadı veya pasif")


async def _eslemeyi_kaydet(
    session: AsyncSession, tenant_id: uuid.UUID, tedarikci_id: uuid.UUID, satici_kodu: str, urun_id: uuid.UUID
) -> None:
    stmt = pg_insert(GelenUrunEslemesi).values(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        tedarikci_id=tedarikci_id,
        satici_kodu=satici_kodu,
        urun_id=urun_id,
    )
    stmt = stmt.on_conflict_do_update(
        constraint="uq_gelen_urun_eslemeleri_tedarikci_kod",
        set_={"urun_id": stmt.excluded.urun_id},
    )
    await session.execute(stmt)


async def aktar(
    session: AsyncSession, tenant_id: uuid.UUID, gelen_id: uuid.UUID, istek: AktarIstek
) -> AktarYanit:
    kayit = await _kayit_getir(session, gelen_id, kilitle=True)
    if kayit.durum != DURUM_ONIZLEME:
        raise GelenFaturaHata(409, "Bu fatura zaten taslağa aktarılmış veya reddedilmiş")
    veri = parse_ubl(bytes(kayit.xml_ham))

    cari = await _cari_bul(session, veri.satici.vkn)
    yeni = cari is None
    if cari is None:
        if not istek.yeni_tedarikci_onay:
            raise GelenFaturaHata(422, "Tedarikçi kayıtlı değil; yeni tedarikçi oluşturulmasını onaylayın")
        cari = await _tedarikci_olustur(session, tenant_id, veri)

    secimler = _secimler(istek)
    await _secilen_urunleri_dogrula(session, secimler)
    urun_idleri: dict[int, uuid.UUID | None] = {}
    girdiler: list[SatirIn] = []
    for satir in veri.satirlar:
        if satir.sira in secimler:
            urun_id = secimler[satir.sira]
        else:
            hafiza = (
                await _hafiza_urunu(session, cari.id, satir.satici_kodu) if satir.satici_kodu else None
            )
            urun_id = hafiza.id if hafiza is not None else None
        urun_idleri[satir.sira] = urun_id
        girdiler.append(_satir_girdisi(satir, urun_id))

    try:
        taslak_istek = FaturaCreate(
            tip="alis",
            cari_id=cari.id,
            tarih=veri.tarih,
            para_birimi=veri.para_birimi,
            kur=veri.kur if veri.para_birimi != TRY else None,
            aciklama=f"Gelen fatura {veri.fatura_no} (ETTN {veri.ettn})",
            satirlar=girdiler,
        )
    except ValidationError as exc:
        raise GelenFaturaHata(422, exc.errors()[0]["msg"])
    try:
        fatura = await fatura_service.create(session, tenant_id, taslak_istek)
    except fatura_service.NotFoundError as exc:
        raise GelenFaturaHata(404, str(exc))
    except fatura_service.StateError as exc:
        raise GelenFaturaHata(409, str(exc))
    except fatura_service.ValidationFailure as exc:
        raise GelenFaturaHata(422, str(exc))

    for satir in veri.satirlar:
        urun_id = urun_idleri[satir.sira]
        if urun_id is not None and satir.satici_kodu:
            await _eslemeyi_kaydet(session, tenant_id, cari.id, satir.satici_kodu, urun_id)

    kayit.durum = DURUM_AKTARILDI
    kayit.fatura_id = fatura.id
    kayit.cari_id = cari.id
    await session.flush()

    return AktarYanit(
        gelen_fatura_id=kayit.id,
        fatura_id=fatura.id,
        cari_id=cari.id,
        yeni_tedarikci=yeni,
        taslak_genel_toplam=fatura.genel_toplam,
        mutabakat=_mutabakat(veri.odenecek, fatura.genel_toplam, veri.para_birimi),
        uyarilar=list(veri.uyarilar),
    )
