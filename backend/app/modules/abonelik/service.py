from __future__ import annotations

import calendar
import math
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.abonelik import planlar
from app.modules.abonelik.models import Abonelik, AbonelikOdemesi, OdemeBildirimi
from app.modules.denetim.models import DenetimKaydi
from app.modules.abonelik.planlar import PlanTanim
from app.modules.abonelik.provider import PaymentProvider
from app.modules.abonelik.schemas import (
    AbonelikOut,
    DegistirOut,
    KullanimOut,
    KullanimOzet,
    OdemeBildirimiIstek,
    OdemeBilgisiOut,
    OdemeOut,
    PlanListesiOut,
    PlanOut,
)
from app.modules.fatura.models import Fatura
from app.core.config import get_settings
from app.modules.identity.models import Tenant, User
from app.modules.stok.models import Depo

DENEME_SURESI = timedelta(days=30)
DONEM_SURESI = timedelta(days=30)
ODEME_TOLERANSI = timedelta(days=14)
IST = timezone(timedelta(hours=3))

DURUM_DENEME = "deneme"
DURUM_AKTIF = "aktif"
DURUM_ODEME_BEKLIYOR = "odeme_bekliyor"
DURUM_IPTAL = "iptal"

BILDIRIM_BEKLIYOR = "bekliyor"
BILDIRIM_ONAYLANDI = "onaylandi"
BILDIRIM_REDDEDILDI = "reddedildi"
DONEM_AY: dict[str, int] = {"aylik": 1, "yillik": 12}

KAYNAK_ALANI: dict[str, str] = {
    "fatura_onay": "aylik_fatura",
    "kullanici_davet": "kullanici",
    "depo_olustur": "depo",
}
ALAN_AD: dict[str, str] = {
    "aylik_fatura": "Aylık onaylı fatura",
    "kullanici": "Kullanıcı",
    "depo": "Depo",
}
ALANLAR: tuple[str, ...] = ("aylik_fatura", "kullanici", "depo")
UST_PLAN: dict[str, str] = {
    planlar.UCRETSIZ: planlar.BASLANGIC,
    planlar.BASLANGIC: planlar.PROFESYONEL,
}
KILIT_MESAJI = (
    "Abonelik ödemeniz 14 gündür gecikmede. Yeni kayıt oluşturulamıyor; "
    "mevcut verilerinize erişim ve dışa aktarma açık. Ödemenizi tamamlayarak devam edebilirsiniz."
)


def _simdi() -> datetime:
    return datetime.now(timezone.utc)


async def _getir_veya_olustur(session: AsyncSession, tenant_id: uuid.UUID, simdi: datetime) -> Abonelik:
    await session.execute(
        pg_insert(Abonelik)
        .values(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            plan=planlar.DENEME_PLANI,
            durum=DURUM_DENEME,
            deneme_bitis=simdi + DENEME_SURESI,
            guncelleme_zamani=simdi,
        )
        .on_conflict_do_nothing(index_elements=["tenant_id"])
    )
    abonelik = await session.scalar(select(Abonelik).where(Abonelik.tenant_id == tenant_id))
    if abonelik is None:
        raise RuntimeError("Abonelik kaydı oluşturulamadı")
    return abonelik


def _uygula_plan(abonelik: Abonelik, yeni: str, gecikme: datetime) -> None:
    abonelik.plan = yeni
    abonelik.bekleyen_plan = None
    if planlar.plan_fiyat(yeni) == 0:
        abonelik.durum = DURUM_IPTAL
        abonelik.donem_bitis = None
        abonelik.odeme_gecikme_baslangic = None
    else:
        abonelik.durum = DURUM_ODEME_BEKLIYOR
        abonelik.odeme_gecikme_baslangic = abonelik.odeme_gecikme_baslangic or gecikme


def _bekleyen_yukseltme(abonelik: Abonelik) -> bool:
    return bool(abonelik.bekleyen_plan) and planlar.plan_fiyat(abonelik.bekleyen_plan) > planlar.plan_fiyat(
        abonelik.plan
    )


def _bekleyen_odeme_var(abonelik: Abonelik) -> bool:
    return bool(abonelik.bekleyen_plan) and (
        _bekleyen_yukseltme(abonelik) or abonelik.durum == DURUM_DENEME
    )


def _odeme_hedefi(abonelik: Abonelik) -> str:
    if _bekleyen_odeme_var(abonelik):
        return abonelik.bekleyen_plan or abonelik.plan
    return abonelik.plan


def _bekleyen_iptal(abonelik: Abonelik, simdi: datetime) -> None:
    abonelik.bekleyen_plan = None
    if abonelik.durum == DURUM_DENEME:
        return
    if planlar.plan_fiyat(abonelik.plan) == 0:
        abonelik.durum = DURUM_IPTAL
        abonelik.donem_bitis = None
    elif abonelik.odeme_gecikme_baslangic is None and (
        abonelik.donem_bitis is not None and abonelik.donem_bitis > simdi
    ):
        abonelik.durum = DURUM_AKTIF
    else:
        abonelik.durum = DURUM_ODEME_BEKLIYOR


def _guncelle(abonelik: Abonelik, simdi: datetime) -> None:
    if abonelik.durum == DURUM_DENEME and abonelik.deneme_bitis is not None and abonelik.deneme_bitis <= simdi:
        if abonelik.bekleyen_plan and planlar.plan_fiyat(abonelik.bekleyen_plan) > 0:
            abonelik.plan = abonelik.bekleyen_plan
            abonelik.bekleyen_plan = None
        if planlar.plan_fiyat(abonelik.plan) > 0:
            abonelik.durum = DURUM_ODEME_BEKLIYOR
            abonelik.odeme_gecikme_baslangic = abonelik.odeme_gecikme_baslangic or abonelik.deneme_bitis
        else:
            abonelik.durum = DURUM_IPTAL
    if (
        abonelik.donem_bitis is not None
        and abonelik.donem_bitis <= simdi
        and abonelik.durum in (DURUM_AKTIF, DURUM_ODEME_BEKLIYOR)
    ):
        if abonelik.bekleyen_plan and not _bekleyen_yukseltme(abonelik):
            _uygula_plan(abonelik, abonelik.bekleyen_plan, abonelik.donem_bitis)
        elif planlar.plan_fiyat(abonelik.plan) > 0:
            abonelik.durum = DURUM_ODEME_BEKLIYOR
            abonelik.odeme_gecikme_baslangic = abonelik.odeme_gecikme_baslangic or abonelik.donem_bitis
        else:
            abonelik.durum = DURUM_IPTAL
            abonelik.donem_bitis = None


def _kilitli(abonelik: Abonelik, simdi: datetime) -> bool:
    return (
        abonelik.durum == DURUM_ODEME_BEKLIYOR
        and abonelik.odeme_gecikme_baslangic is not None
        and simdi - abonelik.odeme_gecikme_baslangic > ODEME_TOLERANSI
    )


async def _kullanim_ham(session: AsyncSession, tenant_id: uuid.UUID, simdi: datetime) -> dict[str, int]:
    bugun = simdi.astimezone(IST).date()
    ay_basi = bugun.replace(day=1)
    sonraki_ay = date(bugun.year + (bugun.month == 12), bugun.month % 12 + 1, 1)
    ay_basi_zaman = datetime(ay_basi.year, ay_basi.month, 1, tzinfo=IST)
    sonraki_zaman = datetime(sonraki_ay.year, sonraki_ay.month, 1, tzinfo=IST)
    fatura = await session.scalar(
        select(func.count(Fatura.id)).where(
            Fatura.tenant_id == tenant_id,
            Fatura.durum == "onayli",
            Fatura.onay_zamani >= ay_basi_zaman,
            Fatura.onay_zamani < sonraki_zaman,
        )
    )
    kullanici = await session.scalar(
        select(func.count(User.id)).where(User.tenant_id == tenant_id, User.is_active.is_(True))
    )
    depo = await session.scalar(
        select(func.count(Depo.id)).where(Depo.tenant_id == tenant_id, Depo.aktif.is_(True))
    )
    return {"aylik_fatura": fatura or 0, "kullanici": kullanici or 0, "depo": depo or 0}


def _plan_out(tanim: PlanTanim) -> PlanOut:
    return PlanOut(
        kod=tanim.kod,
        ad=tanim.ad,
        aciklama=tanim.aciklama,
        fiyat_aylik=planlar.plan_fiyat(tanim.kod),
        para_birimi=planlar.get_ayar().para_birimi,
        aylik_fatura=tanim.aylik_fatura,
        kullanici=tanim.kullanici,
        depo=tanim.depo,
        doviz=tanim.doviz,
        secilebilir=tanim.secilebilir,
    )


def _kullanim_ozet(ham: dict[str, int], tanim: PlanTanim) -> KullanimOzet:
    return KullanimOzet(
        **{alan: KullanimOut(kullanilan=ham[alan], limit=getattr(tanim, alan)) for alan in ALANLAR}
    )


def _deneme_kalan_gun(abonelik: Abonelik, simdi: datetime) -> int | None:
    if abonelik.durum != DURUM_DENEME or abonelik.deneme_bitis is None:
        return None
    kalan = (abonelik.deneme_bitis - simdi).total_seconds() / 86400
    return max(0, math.ceil(kalan))


def _abonelik_out(abonelik: Abonelik, simdi: datetime, ham: dict[str, int]) -> AbonelikOut:
    tanim = planlar.plan_getir(abonelik.plan)
    kilitli = _kilitli(abonelik, simdi)
    uyarilar: list[str] = []
    if kilitli:
        uyarilar.append(KILIT_MESAJI)
    for alan in ALANLAR:
        limit = getattr(tanim, alan)
        if limit is not None and ham[alan] >= limit:
            uyarilar.append(f"{ALAN_AD[alan]} limitinize ulaştınız ({ham[alan]}/{limit}).")
    if _bekleyen_odeme_var(abonelik):
        bekleyen = planlar.plan_getir(abonelik.bekleyen_plan or abonelik.plan)
        uyarilar.append(
            f"{bekleyen.ad} paketine geçiş için ödeme bekleniyor. Ödeme alındığında paketiniz güncellenecek."
        )
    elif abonelik.bekleyen_plan and abonelik.donem_bitis:
        bekleyen = planlar.plan_getir(abonelik.bekleyen_plan)
        uyarilar.append(
            f"{bekleyen.ad} paketine geçiş {abonelik.donem_bitis:%d.%m.%Y} tarihinde uygulanacak."
        )
    tolerans_bitis = None
    if abonelik.durum == DURUM_ODEME_BEKLIYOR and abonelik.odeme_gecikme_baslangic is not None:
        tolerans_bitis = abonelik.odeme_gecikme_baslangic + ODEME_TOLERANSI
    return AbonelikOut(
        plan=_plan_out(tanim),
        durum=abonelik.durum,
        deneme_bitis=abonelik.deneme_bitis,
        deneme_kalan_gun=_deneme_kalan_gun(abonelik, simdi),
        donem_bitis=abonelik.donem_bitis,
        bekleyen_plan=abonelik.bekleyen_plan,
        odeme_gecikme_baslangic=abonelik.odeme_gecikme_baslangic,
        odeme_tolerans_bitis=tolerans_bitis,
        kayit_kilitli=kilitli,
        kullanim=_kullanim_ozet(ham, tanim),
        uyarilar=uyarilar,
    )


async def abonelik_getir(session: AsyncSession, tenant_id: uuid.UUID) -> AbonelikOut:
    simdi = _simdi()
    abonelik = await _getir_veya_olustur(session, tenant_id, simdi)
    _guncelle(abonelik, simdi)
    ham = await _kullanim_ham(session, tenant_id, simdi)
    return _abonelik_out(abonelik, simdi, ham)


def plan_listesi() -> PlanListesiOut:
    return PlanListesiOut(
        planlar=[_plan_out(tanim) for tanim in planlar.PLANLAR.values()],
        deneme_plani=planlar.DENEME_PLANI,
    )


def _limit_mesaji(alan: str, kullanilan: int, limit: int, tanim: PlanTanim) -> str:
    ust = UST_PLAN.get(tanim.kod)
    oneri = (
        f"Planınızı {planlar.plan_getir(ust).ad} paketine yükseltin."
        if ust
        else "Limit artışı için destek ekibiyle iletişime geçin."
    )
    return f"{ALAN_AD[alan]} limitinize ulaştınız ({kullanilan}/{limit}). Yeni kayıt oluşturulamıyor. {oneri}"


async def yazma_kilitli_mi(session: AsyncSession, tenant_id: uuid.UUID) -> bool:
    abonelik = await session.scalar(select(Abonelik).where(Abonelik.tenant_id == tenant_id))
    if abonelik is None:
        return False
    simdi = _simdi()
    _guncelle(abonelik, simdi)
    return _kilitli(abonelik, simdi)


async def limit_kontrol(session: AsyncSession, tenant_id: uuid.UUID, kaynak: str) -> None:
    if kaynak not in KAYNAK_ALANI:
        raise ValueError(f"Bilinmeyen limit kaynağı: {kaynak}")
    simdi = _simdi()
    abonelik = await _getir_veya_olustur(session, tenant_id, simdi)
    _guncelle(abonelik, simdi)
    if _kilitli(abonelik, simdi):
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, KILIT_MESAJI)
    alan = KAYNAK_ALANI[kaynak]
    tanim = planlar.plan_getir(abonelik.plan)
    limit = getattr(tanim, alan)
    if limit is None:
        return
    ham = await _kullanim_ham(session, tenant_id, simdi)
    if ham[alan] >= limit:
        raise HTTPException(
            status.HTTP_402_PAYMENT_REQUIRED, _limit_mesaji(alan, ham[alan], limit, tanim)
        )


def _dusurme_uyarilari(yeni: PlanTanim, ham: dict[str, int]) -> list[str]:
    uyarilar: list[str] = []
    for alan in ALANLAR:
        limit = getattr(yeni, alan)
        if limit is not None and ham[alan] > limit:
            uyarilar.append(
                f"{ALAN_AD[alan]} için {yeni.ad} paketinin limiti {limit}; şu an {ham[alan]} kullanımınız var. "
                "Mevcut kayıtlarınız silinmez ve etkilenmez, ancak limit altına inene kadar yeni kayıt oluşturulamaz."
            )
    return uyarilar


async def degistir(session: AsyncSession, tenant_id: uuid.UUID, yeni_kod: str) -> DegistirOut:
    simdi = _simdi()
    abonelik = await _getir_veya_olustur(session, tenant_id, simdi)
    _guncelle(abonelik, simdi)
    yeni = planlar.plan_getir(yeni_kod)
    if not yeni.secilebilir:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"{yeni.ad} paketi şu an seçilemez")
    if yeni_kod == abonelik.plan:
        if abonelik.bekleyen_plan is None:
            raise HTTPException(status.HTTP_409_CONFLICT, "Zaten bu plandasınız")
        _bekleyen_iptal(abonelik, simdi)
        return await _degistir_sonuc(session, abonelik, simdi, [], False, None)

    eski_fiyat = planlar.plan_fiyat(abonelik.plan)
    yeni_fiyat = planlar.plan_fiyat(yeni_kod)
    odeme_gerekli = False
    tutar: Decimal | None = None
    if abonelik.durum == DURUM_DENEME:
        if yeni_fiyat == 0:
            abonelik.plan = yeni_kod
            abonelik.bekleyen_plan = None
            abonelik.durum = DURUM_IPTAL
        else:
            abonelik.bekleyen_plan = yeni_kod
            odeme_gerekli = True
            tutar = yeni_fiyat
    elif yeni_fiyat > eski_fiyat:
        abonelik.bekleyen_plan = yeni_kod
        abonelik.durum = DURUM_ODEME_BEKLIYOR
        odeme_gerekli = True
        tutar = yeni_fiyat
    elif abonelik.donem_bitis is None or abonelik.donem_bitis <= simdi:
        _uygula_plan(abonelik, yeni_kod, simdi)
    else:
        abonelik.bekleyen_plan = yeni_kod

    uyarilar: list[str] = []
    if yeni_fiyat < eski_fiyat:
        ham = await _kullanim_ham(session, tenant_id, simdi)
        uyarilar = _dusurme_uyarilari(yeni, ham)
    return await _degistir_sonuc(session, abonelik, simdi, uyarilar, odeme_gerekli, tutar)


async def _degistir_sonuc(
    session: AsyncSession,
    abonelik: Abonelik,
    simdi: datetime,
    uyarilar: list[str],
    odeme_gerekli: bool,
    tutar: Decimal | None,
) -> DegistirOut:
    ham = await _kullanim_ham(session, abonelik.tenant_id, simdi)
    return DegistirOut(
        abonelik=_abonelik_out(abonelik, simdi, ham),
        uyarilar=uyarilar,
        odeme_gerekli=odeme_gerekli,
        tutar=tutar,
    )


async def odeme(
    session: AsyncSession, tenant_id: uuid.UUID, basarili: bool, provider: PaymentProvider
) -> OdemeOut:
    simdi = _simdi()
    abonelik = await _getir_veya_olustur(session, tenant_id, simdi)
    _guncelle(abonelik, simdi)
    if planlar.plan_fiyat(_odeme_hedefi(abonelik)) == 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ücretsiz pakette ödeme gerekmiyor")
    if abonelik.durum not in (DURUM_DENEME, DURUM_ODEME_BEKLIYOR):
        raise HTTPException(status.HTTP_409_CONFLICT, "Ödenecek bir tutar yok")

    hedef = _odeme_hedefi(abonelik)
    tanim = planlar.plan_getir(hedef)
    ayar = planlar.get_ayar()
    tutar = planlar.plan_fiyat(hedef)
    sonuc = await provider.tahsil_et(
        tenant_id=tenant_id,
        tutar=tutar,
        para_birimi=ayar.para_birimi,
        aciklama=f"{tanim.ad} paketi aylık abonelik",
    )
    session.add(
        AbonelikOdemesi(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            plan=hedef,
            tutar=tutar,
            para_birimi=ayar.para_birimi,
            durum="basarili" if sonuc.basarili else "basarisiz",
            saglayici_ref=sonuc.saglayici_ref,
            aciklama=f"{tanim.ad} paketi aylık abonelik",
        )
    )
    if sonuc.basarili:
        if hedef != abonelik.plan:
            abonelik.plan = hedef
            abonelik.bekleyen_plan = None
        abonelik.durum = DURUM_AKTIF
        abonelik.donem_bitis = simdi + DONEM_SURESI
        abonelik.odeme_gecikme_baslangic = None
        abonelik.saglayici_ref = sonuc.saglayici_ref
    elif abonelik.durum == DURUM_ODEME_BEKLIYOR and planlar.plan_fiyat(abonelik.plan) > 0:
        abonelik.odeme_gecikme_baslangic = abonelik.odeme_gecikme_baslangic or simdi
    ham = await _kullanim_ham(session, tenant_id, simdi)
    return OdemeOut(
        basarili=sonuc.basarili,
        saglayici_ref=sonuc.saglayici_ref,
        hata=sonuc.hata,
        abonelik=_abonelik_out(abonelik, simdi, ham),
    )


class OdemeBildirimHatasi(Exception):
    pass


def _ay_ekle(zaman: datetime, ay: int) -> datetime:
    toplam = zaman.month - 1 + ay
    yil = zaman.year + toplam // 12
    ay_no = toplam % 12 + 1
    son_gun = calendar.monthrange(yil, ay_no)[1]
    return zaman.replace(year=yil, month=ay_no, day=min(zaman.day, son_gun))


async def odeme_bilgisi(
    session: AsyncSession, tenant_id: uuid.UUID, plan: str | None
) -> OdemeBilgisiOut:
    ayar = get_settings()
    if not ayar.odeme_iban:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Havale bilgileri henüz yapılandırılmadı")
    slug = await session.scalar(select(Tenant.slug).where(Tenant.id == tenant_id))
    kisa = (slug or "FIRMA")[:12].upper()
    return OdemeBilgisiOut(
        iban=ayar.odeme_iban,
        alici_unvan=ayar.odeme_alici_unvan,
        banka=ayar.odeme_banka,
        aciklama_kodu=f"{kisa}-{plan.upper()}" if plan else kisa,
    )


async def odeme_bildirimi_olustur(
    session: AsyncSession, tenant_id: uuid.UUID, istek: OdemeBildirimiIstek
) -> OdemeBildirimi:
    simdi = _simdi()
    if istek.odeme_tarihi > simdi.astimezone(IST).date():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Ödeme tarihi bugünden ileri olamaz")
    bekleyen = await session.scalar(
        select(OdemeBildirimi.id).where(
            OdemeBildirimi.tenant_id == tenant_id,
            OdemeBildirimi.plan_kodu == istek.plan_kodu,
            OdemeBildirimi.durum == BILDIRIM_BEKLIYOR,
        )
    )
    if bekleyen is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"{planlar.plan_getir(istek.plan_kodu).ad} paketi için bekleyen bir ödeme bildiriminiz var",
        )
    kayit = OdemeBildirimi(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        plan_kodu=istek.plan_kodu,
        donem=istek.donem,
        tutar=istek.tutar,
        odeme_tarihi=istek.odeme_tarihi,
        gonderen_ad=istek.gonderen_ad,
        dekont_no=istek.dekont_no,
        aciklama=istek.aciklama,
        durum=BILDIRIM_BEKLIYOR,
        olusturma=simdi,
    )
    session.add(kayit)
    try:
        await session.flush()
    except IntegrityError as hata:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Bu paket için bekleyen bir ödeme bildiriminiz var"
        ) from hata
    return kayit


async def odeme_bildirimleri_listele(session: AsyncSession, tenant_id: uuid.UUID, limit: int = 50) -> list[OdemeBildirimi]:
    sonuc = await session.scalars(
        select(OdemeBildirimi)
        .where(OdemeBildirimi.tenant_id == tenant_id)
        .order_by(OdemeBildirimi.olusturma.desc(), OdemeBildirimi.id)
        .limit(limit)
    )
    return list(sonuc)


async def odeme_bildirimi_getir(session: AsyncSession, bildirim_id: uuid.UUID) -> OdemeBildirimi | None:
    return await session.scalar(select(OdemeBildirimi).where(OdemeBildirimi.id == bildirim_id))


async def bekleyen_odeme_bildirimleri(session: AsyncSession) -> list[OdemeBildirimi]:
    sonuc = await session.scalars(
        select(OdemeBildirimi)
        .where(OdemeBildirimi.durum == BILDIRIM_BEKLIYOR)
        .order_by(OdemeBildirimi.olusturma)
    )
    return list(sonuc)


def _bekleyen_kontrol(kayit: OdemeBildirimi) -> None:
    if kayit.durum != BILDIRIM_BEKLIYOR:
        raise OdemeBildirimHatasi(f"Bildirim zaten sonuçlandı ({kayit.durum})")


def _beklenen_tutar(plan_kodu: str, donem: str) -> Decimal:
    return planlar.plan_fiyat(plan_kodu) * DONEM_AY[donem]


async def odeme_bildirimi_onayla(
    session: AsyncSession,
    kayit: OdemeBildirimi,
    karar_notu: str | None,
    zorla: bool = False,
) -> OdemeBildirimi:
    _bekleyen_kontrol(kayit)
    beklenen = _beklenen_tutar(kayit.plan_kodu, kayit.donem)
    tutar_uyumlu = kayit.tutar >= beklenen
    if not tutar_uyumlu and not zorla:
        raise OdemeBildirimHatasi(
            f"Bildirilen tutar ({kayit.tutar}) paket fiyatından ({beklenen}) düşük; "
            "tutarı doğrulayıp yalnızca bilinçli onayda --zorla ile devam edin"
        )
    simdi = _simdi()
    session.add(
        DenetimKaydi(
            tenant_id=kayit.tenant_id,
            kimlik_turu="anonim",
            olay="abonelik_havale_onay" if tutar_uyumlu else "abonelik_havale_zorla",
            ip="cli",
            user_agent="destek-yonetim",
            yontem="CLI",
            yol=f"odeme-onayla:{kayit.id}:tutar={kayit.tutar}:beklenen={beklenen}"[:512],
            durum_kodu=200,
            sure_ms=0,
            istek_id=uuid.uuid4(),
        )
    )
    abonelik = await _getir_veya_olustur(session, kayit.tenant_id, simdi)
    _guncelle(abonelik, simdi)
    referans = f"havale:{kayit.id}"
    tanim = planlar.plan_getir(kayit.plan_kodu)
    ayar = planlar.get_ayar()
    abonelik.plan = kayit.plan_kodu
    abonelik.bekleyen_plan = None
    abonelik.durum = DURUM_AKTIF
    abonelik.donem_bitis = _ay_ekle(simdi, DONEM_AY[kayit.donem])
    abonelik.odeme_gecikme_baslangic = None
    abonelik.saglayici_ref = referans
    session.add(
        AbonelikOdemesi(
            id=uuid.uuid4(),
            tenant_id=kayit.tenant_id,
            plan=kayit.plan_kodu,
            tutar=kayit.tutar,
            para_birimi=ayar.para_birimi,
            durum="basarili",
            saglayici_ref=referans,
            aciklama=f"{tanim.ad} paketi {kayit.donem} havale/EFT ödemesi",
        )
    )
    kayit.durum = BILDIRIM_ONAYLANDI
    kayit.karar_notu = karar_notu
    kayit.karar_zamani = simdi
    await session.flush()
    return kayit


async def odeme_bildirimi_reddet(
    session: AsyncSession, kayit: OdemeBildirimi, karar_notu: str
) -> OdemeBildirimi:
    _bekleyen_kontrol(kayit)
    kayit.durum = BILDIRIM_REDDEDILDI
    kayit.karar_notu = karar_notu
    kayit.karar_zamani = _simdi()
    await session.flush()
    return kayit
