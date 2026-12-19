from __future__ import annotations

import logging
import re
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

import httpx
from pydantic import ValidationError
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import secretbox
from app.core.config import get_settings
from app.core.db import set_tenant
from app.core.hatalar import FirmaProfiliEksik
from app.core.kuyruk import KaliciIsHatasi, get_isci_sessionmaker, is_ekle, isleyici, son_hata_isleyicisi
from app.core.zaman import bugun_istanbul
from app.domain.invoice import Fatura as DomainFatura
from app.domain.invoice import FaturaTipi, Profil, Satir
from app.domain.tax import DiscountType
from app.domain.ubl_tr import PostaKodluTaraf, build_invoice_xml
from app.domain.units import birim_kodu
from app.modules.efatura.models import EfaturaEntegratorAyari, EfaturaGonderim, FirmaProfili
from app.modules.efatura.nilvera import (
    BULUNAMADI,
    ETTN_REF_ONEKI,
    NILVERA_UCLAR,
    ZAMAN_ASIMI_SANIYE,
    NilveraProvider,
)
from app.modules.efatura.providers import MOCK_ORTAMLAR, EfaturaProvider, GonderimSonuc, ProviderError, get_provider
from app.modules.efatura.schemas import EntegratorIn, FirmaProfiliBase, FirmaProfiliIn
from app.modules.fatura import service as fatura_service
from app.modules.fatura.models import Fatura
from app.modules.fatura.schemas import TarafBilgi
from app.modules.stok.models import Urun

logger = logging.getLogger("app.efatura")

GIB_NO_PATTERN = re.compile(r"^[A-Z0-9]{3}20[0-9]{2}[0-9]{9}$")
_NO_PARTS = re.compile(r"^([A-Z0-9]{1,3}?)(20[0-9]{2})([0-9]{1,9})$")

AKTIF_DURUMLAR = ("kabul", "gonderildi", "kuyrukta", "gonderiliyor")
AYARSIZ_MESAJ = "e-Fatura entegratör ayarı yapılmamış"
AYARSIZ_SAGLAYICI = "tanimsiz"

DURUM_GECISLERI: dict[str, frozenset[str]] = {
    "kuyrukta": frozenset({"gonderiliyor", "hata"}),
    "gonderiliyor": frozenset({"gonderildi", "kabul", "reddedildi", "hata"}),
    "gonderildi": frozenset({"kabul", "reddedildi"}),
    "kabul": frozenset(),
    "reddedildi": frozenset(),
    "hata": frozenset({"kuyrukta", "gonderiliyor"}),
}


def gecis_gecerli_mi(eski: str, yeni: str) -> bool:
    return eski == yeni or yeni in DURUM_GECISLERI.get(eski, frozenset())


def _ettn_ref(ettn: uuid.UUID) -> str:
    return f"{ETTN_REF_ONEKI}{ettn}"


class NotFoundError(Exception):
    pass


class ConflictError(Exception):
    pass


class ValidationFailure(Exception):
    pass


class EntegratorAyarsiz(ProviderError):
    pass


async def get_profil(session: AsyncSession) -> FirmaProfili | None:
    return (await session.scalars(select(FirmaProfili))).first()


async def put_profil(session: AsyncSession, tenant_id: uuid.UUID, gonderilen: dict[str, Any]) -> FirmaProfili:
    profil = await get_profil(session)
    try:
        if profil is None:
            dogrulanmis = FirmaProfiliIn.model_validate(gonderilen)
            profil = FirmaProfili(tenant_id=tenant_id, **dogrulanmis.model_dump())
            session.add(profil)
        else:
            mevcut = {alan: getattr(profil, alan) for alan in FirmaProfiliBase.model_fields}
            dogrulanmis = FirmaProfiliIn.model_validate({**mevcut, **gonderilen})
            for key in gonderilen:
                setattr(profil, key, getattr(dogrulanmis, key))
    except ValidationError as exc:
        raise ValidationFailure(exc.errors()[0]["msg"]) from None
    await session.flush()
    return profil


def gib_fatura_no(no: str) -> str:
    if GIB_NO_PATTERN.match(no):
        return no
    parts = _NO_PARTS.match(no)
    if parts is None:
        return no
    seri, yil, sira = parts.groups()
    return f"{seri.ljust(3, '0')}{yil}{sira.zfill(9)}"


def _ettn(fatura_id: uuid.UUID) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"erp-fatura:{fatura_id}")


def _saklama_bitis(today: date) -> date:
    try:
        return today.replace(year=today.year + 10)
    except ValueError:
        return today.replace(year=today.year + 10, day=28)


async def _load_fatura(session: AsyncSession, fatura_id: uuid.UUID) -> Fatura:
    stmt = select(Fatura).where(Fatura.id == fatura_id).execution_options(populate_existing=True)
    fatura = (await session.scalars(stmt)).first()
    if fatura is None:
        raise NotFoundError("Fatura bulunamadı")
    return fatura


def _to_domain(
    fatura: Fatura,
    satici_bilgi: TarafBilgi,
    alici_bilgi: TarafBilgi,
    urun_kodlari: dict[uuid.UUID, str],
    urun_adlari: dict[uuid.UUID, str],
) -> DomainFatura:
    try:
        satici = PostaKodluTaraf(
            unvan=satici_bilgi.unvan,
            vergi_no=satici_bilgi.vergi_no or "",
            vergi_dairesi=satici_bilgi.vergi_dairesi or "",
            adres=satici_bilgi.adres or "",
            sehir=satici_bilgi.il or "",
            ilce=satici_bilgi.ilce or "",
            ulke=satici_bilgi.ulke,
            email=satici_bilgi.email or "",
            telefon=satici_bilgi.telefon or "",
            ad=satici_bilgi.ad or "",
            soyad=satici_bilgi.soyad or "",
            posta_kodu=satici_bilgi.posta_kodu or "",
        )
        alici = PostaKodluTaraf(
            unvan=alici_bilgi.unvan,
            vergi_no=alici_bilgi.vergi_no or "",
            vergi_dairesi=alici_bilgi.vergi_dairesi or "",
            adres=alici_bilgi.adres or "",
            sehir=alici_bilgi.il or "",
            ilce=alici_bilgi.ilce or "",
            ulke=alici_bilgi.ulke or "Türkiye",
            email=alici_bilgi.email or "",
            telefon=alici_bilgi.telefon or "",
            ad=alici_bilgi.ad or "",
            soyad=alici_bilgi.soyad or "",
            posta_kodu=alici_bilgi.posta_kodu or "",
        )
    except ValueError as exc:
        raise ValidationFailure(str(exc))
    satirlar: list[Satir] = []
    for s in fatura.satirlar:
        if s.iskonto_yuzde is not None:
            dtype, dval = DiscountType.PERCENT, s.iskonto_yuzde
        elif s.iskonto_tutar is not None:
            dtype, dval = DiscountType.AMOUNT, s.iskonto_tutar
        else:
            dtype, dval = DiscountType.NONE, Decimal("0")
        tevkifat = (s.tevkifat_pay, s.tevkifat_payda) if s.tevkifat_pay is not None else None
        tevkifat_kodu = ""
        if tevkifat is not None:
            if not s.tevkifat_kodu:
                raise ValidationFailure(f"Satır {s.sira + 1}: tevkifatlı satırda tevkifat_kodu zorunlu")
            tevkifat_kodu = s.tevkifat_kodu
        if s.kdv_orani == 0 and not s.istisna_kodu:
            raise ValidationFailure(f"Satır {s.sira + 1}: KDV %0 satırda istisna_kodu zorunlu")
        urun_adi = urun_adlari.get(s.urun_id, "") if s.urun_id is not None else ""
        satirlar.append(
            Satir(
                ad=s.aciklama or urun_adi or "Kalem",
                miktar=s.miktar,
                birim_fiyat=s.birim_fiyat,
                kdv_orani=Decimal(s.kdv_orani),
                birim_kodu=birim_kodu(s.birim),
                iskonto_tipi=dtype,
                iskonto=dval,
                tevkifat=tevkifat,
                tevkifat_kodu=tevkifat_kodu,
                urun_kodu=urun_kodlari.get(s.urun_id, "") if s.urun_id is not None else "",
                istisna_kodu=s.istisna_kodu or "",
                istisna_sebebi=s.istisna_sebebi or "",
            )
        )
    return DomainFatura(
        no=gib_fatura_no(fatura.no or ""),
        tarih=fatura.tarih,
        satici=satici,
        alici=alici,
        satirlar=satirlar,
        tip=FaturaTipi.SATIS,
        profil=Profil.E_ARSIV if len(alici.vergi_no) == 11 else Profil.E_FATURA,
        para_birimi=fatura.para_birimi,
        kur=fatura.kur,
        uuid=str(_ettn(fatura.id)),
        vade_tarihi=fatura.vade_tarihi,
        notlar=[fatura.aciklama] if fatura.aciklama else [],
    )


async def build_xml(session: AsyncSession, fatura_id: uuid.UUID) -> tuple[Fatura, bytes]:
    fatura = await _load_fatura(session, fatura_id)
    if fatura.tip != "satis":
        raise ValidationFailure("Yalnızca satış faturası e-Fatura olarak gönderilebilir")
    if fatura.durum != "onayli":
        raise ValidationFailure("Yalnızca onaylı fatura e-Fatura olarak gönderilebilir")
    satici, alici = await fatura_service.belge_taraflari(session, fatura)
    if satici is None:
        raise FirmaProfiliEksik()
    if alici is None or not alici.vergi_no:
        raise ValidationFailure("Carinin vergi_no alanı boş")
    urun_ids = {s.urun_id for s in fatura.satirlar if s.urun_id is not None}
    urun_kodlari: dict[uuid.UUID, str] = {}
    urun_adlari: dict[uuid.UUID, str] = {}
    if urun_ids:
        rows = await session.execute(select(Urun.id, Urun.kod, Urun.ad).where(Urun.id.in_(urun_ids)))
        for urun_id, kod, ad in rows:
            urun_kodlari[urun_id] = kod
            urun_adlari[urun_id] = ad
    domain = _to_domain(fatura, satici, alici, urun_kodlari, urun_adlari)
    try:
        xml = build_invoice_xml(domain)
    except ValueError as exc:
        raise ValidationFailure(str(exc))
    return fatura, xml


async def list_gonderimler(session: AsyncSession, fatura_id: uuid.UUID) -> list[EfaturaGonderim]:
    await _load_fatura(session, fatura_id)
    stmt = (
        select(EfaturaGonderim)
        .where(EfaturaGonderim.fatura_id == fatura_id)
        .order_by(EfaturaGonderim.created_at, EfaturaGonderim.id)
    )
    return list((await session.scalars(stmt)).all())


async def entegrator_ayari(session: AsyncSession) -> EfaturaEntegratorAyari | None:
    return (await session.scalars(select(EfaturaEntegratorAyari))).first()


def _nilvera_adresi(ortam: str) -> str:
    settings = get_settings()
    return settings.nilvera_api_url_test if ortam == "test" else settings.nilvera_api_url_canli


def _anahtar_coz(ayar: EfaturaEntegratorAyari) -> str | None:
    if not ayar.api_anahtar_sifreli:
        return None
    try:
        return secretbox.coz(ayar.api_anahtar_sifreli)
    except ValueError as exc:
        raise ProviderError("e-Fatura entegratör anahtarı çözülemedi, anahtarı yeniden girin") from exc


def _ayardan_saglayici(ayar: EfaturaEntegratorAyari) -> EfaturaProvider:
    if ayar.saglayici == "mock":
        return get_provider("mock")
    provider = get_provider(ayar.saglayici, api_anahtar=_anahtar_coz(ayar))
    if isinstance(provider, NilveraProvider):
        provider._base_url = _nilvera_adresi(ayar.ortam)
    return provider


async def gonderim_saglayicisi(session: AsyncSession) -> EfaturaProvider:
    ayar = await entegrator_ayari(session)
    if ayar is None:
        if get_settings().app_env in MOCK_ORTAMLAR:
            return get_provider()
        raise EntegratorAyarsiz(AYARSIZ_MESAJ)
    return _ayardan_saglayici(ayar)


async def put_entegrator(session: AsyncSession, tenant_id: uuid.UUID, data: EntegratorIn) -> EfaturaEntegratorAyari:
    if data.saglayici == "mock" and get_settings().app_env not in MOCK_ORTAMLAR:
        raise ValidationFailure("mock entegratör yalnızca geliştirme ve test ortamında kullanılabilir")
    anahtar = data.api_anahtar.get_secret_value().strip() if data.api_anahtar is not None else ""
    ayar = await entegrator_ayari(session)
    mevcut_sifreli = ayar.api_anahtar_sifreli if ayar is not None else None
    if data.saglayici == "nilvera" and not anahtar and not mevcut_sifreli:
        raise ValidationFailure("Nilvera için API anahtarı gerekli")
    if ayar is None:
        ayar = EfaturaEntegratorAyari(tenant_id=tenant_id)
        session.add(ayar)
    ayar.saglayici = data.saglayici
    ayar.ortam = data.ortam
    ayar.etiket = data.etiket or None
    ayar.aktif = data.aktif
    ayar.guncelleme = datetime.now(timezone.utc)
    if anahtar:
        ayar.api_anahtar_sifreli = secretbox.sifrele(anahtar)
        ayar.api_anahtar_son4 = anahtar[-4:]
    await session.flush()
    return ayar


def _nilvera_istemci(anahtar: str, ortam: str) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=_nilvera_adresi(ortam),
        headers={"Authorization": f"Bearer {anahtar}", "Accept": "application/json"},
        timeout=ZAMAN_ASIMI_SANIYE,
    )


async def entegrator_test(session: AsyncSession) -> tuple[bool, str]:
    ayar = await entegrator_ayari(session)
    if ayar is None:
        raise NotFoundError(AYARSIZ_MESAJ)
    if ayar.saglayici == "mock":
        return True, "Mock entegratör hazır"
    profil = await get_profil(session)
    if profil is None:
        raise ValidationFailure("Önce firma profili tanımlayın, bağlantı testi için VKN gerekli")
    anahtar = _anahtar_coz(ayar)
    if not anahtar:
        raise ValidationFailure("Kayıtlı API anahtarı yok")
    try:
        async with _nilvera_istemci(anahtar, ayar.ortam) as istemci:
            yanit = await istemci.get(NILVERA_UCLAR["mukellef_sorgu"].format(vkn=profil.vkn))
    except httpx.TransportError:
        return False, "Nilvera'ya ulaşılamadı"
    if yanit.status_code == 200:
        return True, "Nilvera bağlantısı başarılı, VKN e-Fatura mükellefi"
    if yanit.status_code == 404:
        return True, "Nilvera bağlantısı başarılı, VKN e-Fatura mükellefi değil (e-Arşiv kullanılacak)"
    if yanit.status_code == 401:
        return False, "Nilvera API anahtarı geçersiz"
    return False, f"Nilvera yanıt vermedi (HTTP {yanit.status_code})"


async def gonder(session: AsyncSession, tenant_id: uuid.UUID, fatura_id: uuid.UUID) -> EfaturaGonderim:
    await session.execute(select(Fatura.id).where(Fatura.id == fatura_id).with_for_update())
    fatura, xml = await build_xml(session, fatura_id)
    mevcut = (
        await session.scalars(
            select(EfaturaGonderim).where(
                EfaturaGonderim.fatura_id == fatura_id, EfaturaGonderim.durum.in_(AKTIF_DURUMLAR)
            )
        )
    ).first()
    if mevcut is not None:
        raise ConflictError("Fatura için kabul edilmiş veya bekleyen gönderim var")
    ettn = _ettn(fatura_id)
    try:
        provider = await gonderim_saglayicisi(session)
    except EntegratorAyarsiz as exc:
        kayit = EfaturaGonderim(
            tenant_id=tenant_id,
            fatura_id=fatura_id,
            ettn=ettn,
            xml=xml.decode("utf-8"),
            durum="hata",
            saglayici=AYARSIZ_SAGLAYICI,
            saglayici_ref=None,
            mesaj=str(exc),
            saklama_bitis=_saklama_bitis(bugun_istanbul()),
        )
        session.add(kayit)
        await session.flush()
        return kayit
    kayit = EfaturaGonderim(
        tenant_id=tenant_id,
        fatura_id=fatura_id,
        ettn=ettn,
        xml=xml.decode("utf-8"),
        durum="kuyrukta",
        saglayici=provider.name,
        saglayici_ref=None,
        mesaj=None,
        saklama_bitis=_saklama_bitis(bugun_istanbul()),
    )
    session.add(kayit)
    await session.flush()
    await is_ekle(
        session,
        "efatura_gonder",
        {"gonderim_id": str(kayit.id), "fatura_no": gib_fatura_no(fatura.no or "")},
        tenant_id=tenant_id,
    )
    return kayit


async def _durum_yaz(
    tenant_id: uuid.UUID,
    gonderim_id: uuid.UUID,
    beklenen: str,
    yeni: str,
    alanlar: dict[str, Any] | None = None,
) -> bool:
    if not gecis_gecerli_mi(beklenen, yeni):
        logger.warning("e-Fatura durum geçişi reddedildi (id=%s %s->%s)", gonderim_id, beklenen, yeni)
        return False
    async with get_isci_sessionmaker()() as oturum:
        async with oturum.begin():
            await set_tenant(oturum, tenant_id)
            sonuc = await oturum.execute(
                update(EfaturaGonderim)
                .where(EfaturaGonderim.id == gonderim_id, EfaturaGonderim.durum == beklenen)
                .values(durum=yeni, **(alanlar or {}))
            )
    if sonuc.rowcount != 1:
        logger.warning("e-Fatura durum güncellemesi uygulanmadı (id=%s beklenen=%s)", gonderim_id, beklenen)
        return False
    return True


@isleyici("efatura_gonder")
async def _efatura_gonder_isleyici(veri: dict[str, Any], session: AsyncSession | None) -> None:
    if session is None:
        raise RuntimeError("efatura_gonder kiracı bağlamı gerektirir")
    gonderim_id = uuid.UUID(veri["gonderim_id"])
    kayit = await session.get(EfaturaGonderim, gonderim_id)
    if kayit is None or kayit.durum not in ("kuyrukta", "gonderiliyor"):
        return
    kiraci = kayit.tenant_id
    try:
        provider = await gonderim_saglayicisi(session)
    except ProviderError as exc:
        if kayit.durum == "kuyrukta":
            await _durum_yaz(kiraci, gonderim_id, "kuyrukta", "hata", {"mesaj": str(exc)})
            return
        raise
    if kayit.durum == "gonderiliyor":
        onceki = await provider.durum_sorgula(kayit.saglayici_ref or _ettn_ref(kayit.ettn))
        if onceki.durum != BULUNAMADI:
            await _durum_yaz(
                kiraci,
                gonderim_id,
                "gonderiliyor",
                onceki.durum,
                {"saglayici": provider.name, "saglayici_ref": onceki.saglayici_ref, "mesaj": onceki.mesaj},
            )
            return
    elif not await _durum_yaz(kiraci, gonderim_id, "kuyrukta", "gonderiliyor"):
        return
    try:
        sonuc = await provider.gonder(kayit.xml.encode("utf-8"), veri["fatura_no"], str(kayit.ettn))
    except ProviderError as exc:
        if exc.yeniden_denenebilir:
            raise
        await _durum_yaz(kiraci, gonderim_id, "gonderiliyor", "hata", {"mesaj": str(exc)})
        raise KaliciIsHatasi(str(exc)) from exc
    await _durum_yaz(
        kiraci,
        gonderim_id,
        "gonderiliyor",
        sonuc.durum,
        {"saglayici": provider.name, "saglayici_ref": sonuc.saglayici_ref, "mesaj": sonuc.mesaj},
    )


@son_hata_isleyicisi("efatura_gonder")
async def _efatura_son_hata(veri: dict[str, Any], session: AsyncSession | None, hata: str) -> None:
    if session is None:
        return
    kayit = await session.get(EfaturaGonderim, uuid.UUID(veri["gonderim_id"]))
    if kayit is None:
        return
    if kayit.durum == "kuyrukta":
        await _durum_yaz(kayit.tenant_id, kayit.id, "kuyrukta", "hata", {"mesaj": hata})
    elif kayit.durum == "gonderiliyor":
        await _durum_yaz(kayit.tenant_id, kayit.id, "gonderiliyor", "gonderiliyor", {"mesaj": hata})


async def durum_guncelle(
    session: AsyncSession, gonderim_id: uuid.UUID, provider: EfaturaProvider
) -> EfaturaGonderim:
    kayit = await session.get(EfaturaGonderim, gonderim_id)
    if kayit is None:
        raise NotFoundError("Gönderim bulunamadı")
    if kayit.saglayici_ref:
        sorgu = kayit.saglayici_ref
    elif kayit.durum == "gonderiliyor":
        sorgu = _ettn_ref(kayit.ettn)
    else:
        raise ValidationFailure("Gönderimin sağlayıcı referansı yok")
    sonuc = await provider.durum_sorgula(sorgu)
    if sonuc.durum == BULUNAMADI:
        sonuc = GonderimSonuc("hata", None, "Sağlayıcıda gönderim bulunamadı, yeniden gönderilebilir")
    if not gecis_gecerli_mi(kayit.durum, sonuc.durum):
        logger.warning("e-Fatura durum geçişi reddedildi (id=%s %s->%s)", gonderim_id, kayit.durum, sonuc.durum)
        return kayit
    kayit.durum = sonuc.durum
    if sonuc.mesaj is not None:
        kayit.mesaj = sonuc.mesaj
    await session.flush()
    return kayit
