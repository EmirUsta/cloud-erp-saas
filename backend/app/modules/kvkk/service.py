from __future__ import annotations

import hashlib
import json
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import Text, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import verify_dummy, verify_password
from app.modules.cari.models import Cari
from app.modules.fatura.models import Fatura
from app.modules.identity.models import User
from app.modules.irsaliye.models import Irsaliye
from app.modules.kvkk import sabitler
from app.modules.kvkk.models import ANONIMLESTIR, KvkkAydinlatmaMetni, KvkkIslemi
from app.modules.kvkk.schemas import (
    AydinlatmaOut,
    AnonimlestirOut,
    CariOzet,
    FaturaOzet,
    IrsaliyeOzet,
    KisiOzet,
    KisiSorguOut,
    KorunanAlan,
    KvkkIslemOut,
    PazaryeriSiparisOzet,
)
from app.modules.pazaryeri.models import PazaryeriSiparis

ANONIM_CARI_ALANLARI: tuple[str, ...] = (
    "vergi_no",
    "ad",
    "soyad",
    "telefon",
    "email",
    "adres",
    "il",
    "ilce",
    "posta_kodu",
    "vergi_dairesi",
)
KISISEL_ANAHTARLAR = frozenset(
    {
        "soyad",
        "ad_soyad",
        "adsoyad",
        "full_name",
        "fullname",
        "tckn",
        "tckn_vkn",
        "tc_kimlik",
        "tc_kimlik_no",
        "tc_no",
        "tcno",
        "kimlik_no",
        "adres",
        "address",
        "adres1",
        "adres2",
        "acik_adres",
        "telefon",
        "telefon_no",
        "tel",
        "gsm",
        "cep",
        "cep_telefonu",
        "phone",
        "phone_number",
        "email",
        "eposta",
        "e_posta",
        "mail",
    }
)
ADI_ANAHTARLARI = frozenset({"ad", "isim", "name"})
MUSTERI_EBEVEYNLERI = frozenset(
    {"musteri", "alici", "customer", "buyer", "teslimat", "shipping", "billing", "fatura_adresi"}
)
KORUNAN_ALANLAR: tuple[KorunanAlan, ...] = (
    KorunanAlan(
        alan="Faturalar (onaylı ve iptal dahil)",
        neden="Fatura kayıtları VUK kapsamında saklama yükümlülüğüne tabidir; değiştirilmez. "
        "Saklama süresi müşavir/hukukçu teyidi gerektirir.",
    ),
    KorunanAlan(
        alan="e-Fatura XML dosyaları",
        neden="Resmi belge içeriği olarak saklama yükümlülüğü kapsamındadır; değiştirilmez.",
    ),
    KorunanAlan(
        alan="İrsaliyeler",
        neden="Belge saklama yükümlülüğü kapsamında olabilir; değiştirilmez. Müşavir teyidi gerekir.",
    ),
)
ANONIM_UYARI = (
    "Bu işlem geri alınamaz. Onaylı fatura ve e-Fatura XML kayıtları değiştirilmedi; "
    "fatura listesi ve belge görünümleri cari kaydını kullandığı için anonim etiketi gösterebilir."
)


class KvkkError(Exception):
    pass


class NotFoundError(KvkkError):
    pass


class ParolaHatasi(KvkkError):
    pass


@dataclass(frozen=True)
class SorguAnahtari:
    tckn: str | None = None
    email: str | None = None

    def maske(self) -> tuple[str, str]:
        if self.tckn is not None:
            return "tckn", "*" * 7 + self.tckn[-4:]
        ad, _, alan = (self.email or "").partition("@")
        return "email", f"{ad[:1]}***@{alan}"


def _norm(anahtar: str) -> str:
    temiz = unicodedata.normalize("NFKD", anahtar).encode("ascii", "ignore").decode()
    return temiz.lower().replace("-", "_").replace(" ", "_")


def maske_ham(obj: Any, ust: str | None = None, yol: str = "", degisen: list[str] | None = None) -> Any:
    if degisen is None:
        degisen = []
    if isinstance(obj, dict):
        cikti: dict[str, Any] = {}
        for anahtar, deger in obj.items():
            norm = _norm(str(anahtar))
            kisisel = norm in KISISEL_ANAHTARLAR or (norm in ADI_ANAHTARLARI and ust in MUSTERI_EBEVEYNLERI)
            yeni_yol = f"{yol}.{anahtar}" if yol else str(anahtar)
            if kisisel and deger is not None:
                cikti[anahtar] = None
                degisen.append(yeni_yol)
            else:
                cikti[anahtar] = maske_ham(deger, norm, yeni_yol, degisen)
        return cikti
    if isinstance(obj, list):
        return [maske_ham(eleman, ust, yol, degisen) for eleman in obj]
    return obj


def etiket_uret(cari_id: uuid.UUID) -> str:
    return f"Anonim Kişi #{hashlib.sha256(str(cari_id).encode()).hexdigest()[:8]}"


def _siparis_kosulu(anahtar: SorguAnahtari) -> Any:
    ham_metin = cast(PazaryeriSiparis.ham, Text)
    if anahtar.tckn is not None:
        return or_(PazaryeriSiparis.musteri_tckn_vkn == anahtar.tckn, ham_metin.contains(anahtar.tckn))
    return ham_metin.icontains(anahtar.email or "", autoescape=True)


def _cari_kosulu(anahtar: SorguAnahtari) -> Any:
    if anahtar.tckn is not None:
        return Cari.vergi_no == anahtar.tckn
    return func.lower(Cari.email) == (anahtar.email or "").lower()


async def kisi_sorgu(
    session: AsyncSession, tenant_id: uuid.UUID, anahtar: SorguAnahtari
) -> KisiSorguOut:
    dogrudan_cariler = list(
        await session.scalars(select(Cari).where(Cari.tenant_id == tenant_id, _cari_kosulu(anahtar)))
    )
    dogrudan_siparisler = list(
        await session.scalars(
            select(PazaryeriSiparis).where(PazaryeriSiparis.tenant_id == tenant_id, _siparis_kosulu(anahtar))
        )
    )
    cari_idleri = sorted(
        {c.id for c in dogrudan_cariler} | {s.cari_id for s in dogrudan_siparisler if s.cari_id is not None}
    )
    cariler: list[Cari] = []
    faturalar: list[Fatura] = []
    irsaliyeler: list[Irsaliye] = []
    siparisler = dogrudan_siparisler
    if cari_idleri:
        cariler = list(
            await session.scalars(select(Cari).where(Cari.tenant_id == tenant_id, Cari.id.in_(cari_idleri)))
        )
        siparisler = list(
            await session.scalars(
                select(PazaryeriSiparis).where(
                    PazaryeriSiparis.tenant_id == tenant_id,
                    or_(_siparis_kosulu(anahtar), PazaryeriSiparis.cari_id.in_(cari_idleri)),
                )
            )
        )
        faturalar = list(
            await session.scalars(select(Fatura).where(Fatura.tenant_id == tenant_id, Fatura.cari_id.in_(cari_idleri)))
        )
        irsaliyeler = list(
            await session.scalars(
                select(Irsaliye).where(Irsaliye.tenant_id == tenant_id, Irsaliye.cari_id.in_(cari_idleri))
            )
        )
    tur, deger = anahtar.maske()
    cariler_out = [CariOzet.model_validate(c, from_attributes=True) for c in cariler]
    faturalar_out = [FaturaOzet.model_validate(f, from_attributes=True) for f in faturalar]
    irsaliyeler_out = [IrsaliyeOzet.model_validate(i, from_attributes=True) for i in irsaliyeler]
    siparisler_out = [PazaryeriSiparisOzet.model_validate(s, from_attributes=True) for s in siparisler]
    return KisiSorguOut(
        sorgu_turu=tur,
        sorgu_degeri_maske=deger,
        uretilme=datetime.now(timezone.utc),
        ozet=KisiOzet(
            cari=len(cariler_out),
            fatura=len(faturalar_out),
            irsaliye=len(irsaliyeler_out),
            pazaryeri_siparisi=len(siparisler_out),
        ),
        cariler=cariler_out,
        faturalar=faturalar_out,
        irsaliyeler=irsaliyeler_out,
        pazaryeri_siparisleri=siparisler_out,
    )


def sorgu_satirlari(sonuc: KisiSorguOut) -> list[list[object]]:
    satirlar: list[list[object]] = []
    for c in sonuc.cariler:
        ayrinti = {k: v for k, v in c.model_dump(mode="json").items() if k not in {"id", "unvan", "created_at"}}
        satirlar.append(["Cari", str(c.id), c.created_at.date().isoformat(), c.unvan, c.tip, None, _json(ayrinti)])
    for f in sonuc.faturalar:
        satirlar.append(
            ["Fatura", str(f.id), f.tarih.isoformat(), f.no or "", f"{f.tip} / {f.durum}", str(f.genel_toplam),
             _json({"para_birimi": f.para_birimi, "cari_id": str(f.cari_id)})]
        )
    for i in sonuc.irsaliyeler:
        satirlar.append(
            ["İrsaliye", str(i.id), i.tarih.isoformat(), i.no or "", f"{i.tip} / {i.durum}", None,
             _json({"teslimat_adres": i.teslimat_adres, "teslimat_il": i.teslimat_il, "teslimat_ilce": i.teslimat_ilce})]
        )
    for s in sonuc.pazaryeri_siparisleri:
        satirlar.append(
            ["Pazaryeri", str(s.id), s.siparis_tarihi.isoformat(), s.siparis_no, s.durum, str(s.toplam_kdv_dahil),
             _json({"pazaryeri": s.pazaryeri, "musteri_ad": s.musteri_ad, "musteri_tckn_vkn": s.musteri_tckn_vkn,
                    "musteri_adres": s.musteri_adres, "ham": s.ham})]
        )
    return satirlar


def _json(veri: Any) -> str:
    return json.dumps(veri, ensure_ascii=False, default=str)


async def _parola_dogrula(session: AsyncSession, kullanici_id: uuid.UUID, parola: str) -> None:
    user = await session.scalar(select(User).where(User.id == kullanici_id))
    if user is None:
        verify_dummy(parola)
        raise ParolaHatasi("Parola doğrulanamadı")
    if not verify_password(parola, user.password_hash):
        raise ParolaHatasi("Parola doğrulanamadı")


async def anonimlestir(
    session: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    kullanici_id: uuid.UUID,
    cari_id: uuid.UUID,
    parola: str,
) -> AnonimlestirOut:
    await _parola_dogrula(session, kullanici_id, parola)
    cari = await session.scalar(select(Cari).where(Cari.id == cari_id, Cari.tenant_id == tenant_id))
    if cari is None:
        raise NotFoundError("Cari bulunamadı")

    eski_vergi_no = cari.vergi_no
    etiket = etiket_uret(cari.id)
    kosullar: list[Any] = [PazaryeriSiparis.cari_id == cari.id]
    if eski_vergi_no:
        kosullar.append(PazaryeriSiparis.musteri_tckn_vkn == eski_vergi_no)
    siparisler = list(
        await session.scalars(
            select(PazaryeriSiparis).where(PazaryeriSiparis.tenant_id == tenant_id, or_(*kosullar))
        )
    )
    degisen: list[str] = ["cari.unvan"]
    for alan in ANONIM_CARI_ALANLARI:
        if getattr(cari, alan) is not None:
            degisen.append(f"cari.{alan}")

    siparis_ham_alanlari: set[str] = set()
    for siparis in siparisler:
        ham_degisen: list[str] = []
        siparis.ham = maske_ham(siparis.ham, degisen=ham_degisen)
        siparis_ham_alanlari.update(f"pazaryeri_siparisi.ham.{yol}" for yol in ham_degisen)
        siparis.musteri_ad = etiket
        siparis.musteri_tckn_vkn = None
        siparis.musteri_adres = None
    if siparisler:
        degisen.extend(
            ["pazaryeri_siparisi.musteri_ad", "pazaryeri_siparisi.musteri_tckn_vkn", "pazaryeri_siparisi.musteri_adres"]
        )
        degisen.extend(sorted(siparis_ham_alanlari))

    cari.unvan = etiket
    for alan in ANONIM_CARI_ALANLARI:
        setattr(cari, alan, None)

    korunan = [alan.model_dump() for alan in KORUNAN_ALANLAR]
    siparis_idleri = [str(s.id) for s in siparisler]
    session.add(
        KvkkIslemi(
            tenant_id=tenant_id,
            kullanici_id=kullanici_id,
            islem=ANONIMLESTIR,
            cari_id=cari.id,
            etiket=etiket,
            degisen_alanlar=degisen,
            korunan_alanlar=korunan,
            siparis_idleri=siparis_idleri,
        )
    )
    await session.flush()
    return AnonimlestirOut(
        cari_id=cari.id,
        etiket=etiket,
        degisen_alanlar=degisen,
        korunan_alanlar=list(KORUNAN_ALANLAR),
        etkilenen_siparis_sayisi=len(siparisler),
        uyari=ANONIM_UYARI,
    )


async def islemleri_listele(session: AsyncSession, tenant_id: uuid.UUID, limit: int = 100) -> list[KvkkIslemOut]:
    satirlar = await session.scalars(
        select(KvkkIslemi)
        .where(KvkkIslemi.tenant_id == tenant_id)
        .order_by(KvkkIslemi.created_at.desc(), KvkkIslemi.id.desc())
        .limit(limit)
    )
    return [
        KvkkIslemOut(
            id=k.id,
            created_at=k.created_at,
            kullanici_id=k.kullanici_id,
            islem=k.islem,
            cari_id=k.cari_id,
            etiket=k.etiket,
            degisen_alanlar=list(k.degisen_alanlar),
            korunan_alanlar=[KorunanAlan(**a) for a in k.korunan_alanlar],
            siparis_idleri=[uuid.UUID(s) for s in k.siparis_idleri],
        )
        for k in satirlar
    ]


def _aydinlatma_cevap(satir: KvkkAydinlatmaMetni | None) -> AydinlatmaOut:
    if satir is None:
        return AydinlatmaOut(metin=sabitler.VARSAYILAN_AYDINLATMA_METNI, varsayilan=True, guncelleme_zamani=None)
    return AydinlatmaOut(metin=satir.metin, varsayilan=False, guncelleme_zamani=satir.guncelleme_zamani)


async def aydinlatma_getir(session: AsyncSession, tenant_id: uuid.UUID) -> AydinlatmaOut:
    satir = await session.scalar(select(KvkkAydinlatmaMetni).where(KvkkAydinlatmaMetni.tenant_id == tenant_id))
    return _aydinlatma_cevap(satir)


async def aydinlatma_kaydet(
    session: AsyncSession, tenant_id: uuid.UUID, kullanici_id: uuid.UUID, metin: str
) -> AydinlatmaOut:
    satir = await session.scalar(select(KvkkAydinlatmaMetni).where(KvkkAydinlatmaMetni.tenant_id == tenant_id))
    simdi = datetime.now(timezone.utc)
    if satir is None:
        satir = KvkkAydinlatmaMetni(tenant_id=tenant_id, metin=metin, guncelleyen_id=kullanici_id, guncelleme_zamani=simdi)
        session.add(satir)
    else:
        satir.metin = metin
        satir.guncelleyen_id = kullanici_id
        satir.guncelleme_zamani = simdi
    await session.flush()
    return _aydinlatma_cevap(satir)
