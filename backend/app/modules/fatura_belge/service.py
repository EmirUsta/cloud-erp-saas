from __future__ import annotations

import asyncio
import base64
import re
import uuid
from collections.abc import Mapping, Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.email import DisabledEmailSender, EmailSender
from app.core.hatalar import FirmaProfiliEksik
from app.core.kuyruk import ISLER, is_ekle
from app.modules.beyan.stopaj import stopaj_turu_bilgi
from app.modules.efatura.models import EfaturaGonderim
from app.modules.fatura import service as fatura_service
from app.modules.fatura.models import Fatura, FaturaSatir
from app.modules.fatura.schemas import TarafBilgi
from app.modules.fatura_belge.models import FaturaGonderim
from app.modules.fatura_belge.pdf import PDF_MIME, BelgeVeri, SatirBelge, Taraf, build_fatura_pdf
from app.core.roller import YONETICI
from app.modules.fatura_belge.schemas import GonderIn, GonderimOut, get_ayar
from app.modules.identity.models import Role, User, user_roles
from app.modules.stok.models import Urun


GUN_SANIYE = 86400
TIP_BASLIK = {"satis": "Satış Faturası", "alis": "Alış Faturası"}
KUR_KAYNAK_ETIKET = {"firma": "Firma kuru", "tcmb": "TCMB", "elle": "Elle", "sabit": "Sabit"}
TURKIYE = "Türkiye"
DOSYA_ADI_TEMIZ = re.compile(r"[^A-Za-z0-9_-]+")
VARSAYILAN_MESAJ = "Fatura belgesi ekte yer almaktadır."

NotFoundError = fatura_service.NotFoundError
StateError = fatura_service.StateError
ValidationFailure = fatura_service.ValidationFailure


def _adres(*parcalar: str | None, ulke: str | None = None) -> str | None:
    metin = ", ".join(p for p in parcalar if p)
    if ulke and ulke != TURKIYE:
        metin = f"{metin}, {ulke}" if metin else ulke
    return metin or None


def _iletisim(email: str | None, telefon: str | None) -> str | None:
    parca = [p for p in (f"Tel: {telefon}" if telefon else None, f"E-posta: {email}" if email else None) if p]
    return " | ".join(parca) or None


def _satir_notlari(satir: FaturaSatir) -> tuple[str, ...]:
    notlar: list[str] = []
    if satir.tevkifat_kodu and satir.tevkifat_pay is not None and satir.tevkifat_payda is not None:
        notlar.append(f"KDV tevkifatı: {satir.tevkifat_pay}/{satir.tevkifat_payda} ({satir.tevkifat_kodu})")
    if satir.istisna_kodu:
        istisna = f"KDV istisnası: {satir.istisna_kodu}"
        if satir.istisna_sebebi:
            istisna = f"{istisna} - {satir.istisna_sebebi}"
        notlar.append(istisna)
    if satir.stopaj_turu is not None:
        tur = stopaj_turu_bilgi(satir.stopaj_turu)
        notlar.append(f"Stopaj: {tur.etiket} %{satir.stopaj_orani if satir.stopaj_orani is not None else tur.oran}")
    return tuple(notlar)


def _satir_belge(satir: FaturaSatir, urun_adlari: Mapping[uuid.UUID, str]) -> SatirBelge:
    return SatirBelge(
        sira=satir.sira,
        aciklama=satir.aciklama or "",
        urun_ad=urun_adlari.get(satir.urun_id) if satir.urun_id is not None else None,
        notlar=_satir_notlari(satir),
        miktar=satir.miktar,
        birim=satir.birim,
        birim_fiyat=satir.birim_fiyat,
        iskonto=satir.iskonto_hesap,
        kdv_orani=satir.kdv_orani,
        matrah=satir.matrah,
        kdv=satir.kdv_tutar,
        tevkifat=satir.tevkifat_tutar,
        stopaj=satir.stopaj_tutar,
        toplam=satir.toplam,
        matrah_tl=satir.matrah_tl,
        kdv_tl=satir.kdv_tl,
    )


def _taraf(bilgi: TarafBilgi) -> Taraf:
    return Taraf(
        unvan=bilgi.unvan,
        vergi_no=bilgi.vergi_no,
        vergi_dairesi=bilgi.vergi_dairesi,
        adres=_adres(bilgi.adres, bilgi.ilce, bilgi.il, bilgi.posta_kodu, ulke=bilgi.ulke),
        iletisim=_iletisim(bilgi.email, bilgi.telefon),
    )


async def _taraflar(session: AsyncSession, fatura: Fatura) -> tuple[TarafBilgi, TarafBilgi]:
    satici, alici = await fatura_service.belge_taraflari(session, fatura)
    if satici is None or alici is None:
        raise FirmaProfiliEksik()
    return satici, alici


async def _urun_adlari(session: AsyncSession, satirlar: list[FaturaSatir]) -> dict[uuid.UUID, str]:
    urun_ids = {s.urun_id for s in satirlar if s.urun_id is not None}
    if not urun_ids:
        return {}
    sonuc = await session.execute(select(Urun.id, Urun.ad).where(Urun.id.in_(urun_ids)))
    return {urun_id: ad for urun_id, ad in sonuc.all()}


async def _belge(session: AsyncSession, fatura: Fatura) -> BelgeVeri:
    satici_bilgi, alici_bilgi = await _taraflar(session, fatura)
    urun_adlari = await _urun_adlari(session, list(fatura.satirlar))
    ettn = (
        await session.scalars(
            select(EfaturaGonderim.ettn)
            .where(EfaturaGonderim.fatura_id == fatura.id)
            .order_by(EfaturaGonderim.created_at.desc())
        )
    ).first()
    dovizli = fatura.para_birimi != "TRY"
    return BelgeVeri(
        baslik=TIP_BASLIK[fatura.tip],
        no=fatura.no,
        durum=fatura.durum,
        tarih=fatura.tarih,
        vade_tarihi=fatura.vade_tarihi,
        para_birimi=fatura.para_birimi,
        satici=_taraf(satici_bilgi),
        alici=_taraf(alici_bilgi),
        satirlar=[_satir_belge(s, urun_adlari) for s in fatura.satirlar],
        matrah=fatura.matrah,
        kdv=fatura.kdv_toplam,
        tevkifat=fatura.tevkifat_toplam,
        stopaj=fatura.stopaj_toplam,
        genel_toplam=fatura.genel_toplam,
        kur=fatura.kur if dovizli else None,
        kur_kaynagi=KUR_KAYNAK_ETIKET.get(fatura.kur_kaynak or "") if dovizli else None,
        kur_tarihi=fatura.kur_tarihi if dovizli else None,
        matrah_tl=fatura.matrah_tl,
        kdv_tl=fatura.kdv_toplam_tl,
        tevkifat_tl=fatura.tevkifat_toplam_tl,
        stopaj_tl=fatura.stopaj_toplam_tl,
        genel_toplam_tl=fatura.genel_toplam_tl,
        ettn=str(ettn) if ettn is not None else None,
        aciklama=fatura.aciklama,
    )


async def pdf_olustur(session: AsyncSession, fatura_id: uuid.UUID) -> tuple[Fatura, bytes]:
    fatura = await fatura_service.load(session, fatura_id)
    belge = await _belge(session, fatura)
    return fatura, await asyncio.to_thread(build_fatura_pdf, belge)


def ek_dosya_adi(fatura: Fatura) -> str:
    temiz = DOSYA_ADI_TEMIZ.sub("-", fatura.no or "taslak").strip("-") or "fatura"
    return f"fatura-{temiz}.pdf"


async def gonder(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    kullanici_id: uuid.UUID | None,
    fatura_id: uuid.UUID,
    data: GonderIn,
    sender: EmailSender,
) -> FaturaGonderim:
    fatura = await fatura_service.load(session, fatura_id)
    if fatura.durum != "onayli":
        raise StateError("Yalnızca onaylı fatura e-posta ile gönderilebilir")
    satici_bilgi, alici_bilgi = await _taraflar(session, fatura)
    karsi_bilgi = satici_bilgi if fatura.tip == "alis" else alici_bilgi
    alici = str(data.alici_email) if data.alici_email is not None else karsi_bilgi.email
    if not alici:
        raise ValidationFailure("Alıcı e-posta adresi belirtilmelidir")
    belge = await _belge(session, fatura)
    pdf = await asyncio.to_thread(build_fatura_pdf, belge)
    konu = data.konu or f"{TIP_BASLIK[fatura.tip]} {fatura.no}"
    mesaj = data.mesaj or VARSAYILAN_MESAJ
    ad = ek_dosya_adi(fatura)

    durum, hata, is_id = "kuyrukta", None, None
    if isinstance(sender, DisabledEmailSender):
        durum, hata = "hata", "E-posta servisi yapılandırılmamış"
    else:
        is_id = await is_ekle(
            session,
            "eposta_gonder",
            {
                "alici": alici,
                "konu": konu,
                "metin": mesaj,
                "ekler": [{"ad": ad, "mime": PDF_MIME, "icerik_b64": base64.b64encode(pdf).decode("ascii")}],
            },
            tenant_id=tenant_id,
        )

    kayit = FaturaGonderim(
        tenant_id=tenant_id,
        fatura_id=fatura.id,
        kullanici_id=kullanici_id,
        alici=alici,
        konu=konu,
        durum=durum,
        hata=hata,
        ek_adi=ad,
        ek_boyutu=len(pdf),
        is_id=is_id,
    )
    session.add(kayit)
    await session.flush()
    return kayit


async def gunluk_gonder_limiti(session: AsyncSession, tenant_id: uuid.UUID) -> int:
    ayar = get_ayar()
    dogrulanmamis = await session.scalar(
        select(func.count(func.distinct(User.id)))
        .select_from(User)
        .join(user_roles, user_roles.c.user_id == User.id)
        .join(Role, Role.id == user_roles.c.role_id)
        .where(
            User.tenant_id == tenant_id,
            User.is_active.is_(True),
            User.email_verified_at.is_(None),
            Role.name == YONETICI,
        )
    )
    if dogrulanmamis:
        return ayar.dogrulanmamis_gunluk_limiti
    return ayar.gonder_gunluk_limiti


async def gonderimler(session: AsyncSession, fatura_id: uuid.UUID) -> list[FaturaGonderim]:
    await fatura_service.load(session, fatura_id)
    stmt = (
        select(FaturaGonderim)
        .where(FaturaGonderim.fatura_id == fatura_id)
        .order_by(FaturaGonderim.created_at.desc(), FaturaGonderim.id)
    )
    return list((await session.scalars(stmt)).all())


def _cikti_durumu(kayit: FaturaGonderim, is_bilgi: tuple[str, str | None] | None) -> tuple[str, str | None]:
    if is_bilgi is None:
        return kayit.durum, kayit.hata
    is_durum, son_hata = is_bilgi
    if is_durum in ("bekliyor", "calisiyor"):
        return "kuyrukta", son_hata
    if is_durum == "tamam":
        return "gonderildi", None
    return "hata", son_hata or "E-posta gönderilemedi"


async def gonderim_ciktilari(session: AsyncSession, kayitlar: Sequence[FaturaGonderim]) -> list[GonderimOut]:
    is_ids = {k.is_id for k in kayitlar if k.is_id is not None}
    is_durumlari: dict[uuid.UUID, tuple[str, str | None]] = {}
    if is_ids:
        sonuc = await session.execute(select(ISLER.c.id, ISLER.c.durum, ISLER.c.son_hata).where(ISLER.c.id.in_(is_ids)))
        is_durumlari = {satir.id: (satir.durum, satir.son_hata) for satir in sonuc}
    ciktilar: list[GonderimOut] = []
    for kayit in kayitlar:
        durum, hata = _cikti_durumu(kayit, is_durumlari.get(kayit.is_id) if kayit.is_id is not None else None)
        ciktilar.append(
            GonderimOut(
                id=kayit.id,
                fatura_id=kayit.fatura_id,
                alici=kayit.alici,
                konu=kayit.konu,
                durum=durum,
                hata=hata,
                ek_adi=kayit.ek_adi,
                ek_boyutu=kayit.ek_boyutu,
                zaman=kayit.created_at,
            )
        )
    return ciktilar

