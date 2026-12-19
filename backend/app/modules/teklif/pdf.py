from __future__ import annotations

import asyncio
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.money import ZERO
from app.modules.fatura.schemas import TarafBilgi
from app.modules.fatura_belge.pdf import BelgeVeri, SatirBelge, Taraf, build_fatura_pdf
from app.modules.teklif import service
from app.modules.teklif.models import Teklif

BASLIK = "TEKLİF"


def _taraf(bilgi: TarafBilgi) -> Taraf:
    adres = ", ".join(p for p in (bilgi.adres, bilgi.ilce, bilgi.il) if p) or None
    iletisim = " / ".join(p for p in (bilgi.email, bilgi.telefon) if p) or None
    return Taraf(
        unvan=bilgi.unvan,
        vergi_no=bilgi.vergi_no,
        vergi_dairesi=bilgi.vergi_dairesi,
        adres=adres,
        iletisim=iletisim,
    )


def _satir(teklif: Teklif) -> list[SatirBelge]:
    return [
        SatirBelge(
            sira=satir.sira,
            aciklama=satir.aciklama or "",
            notlar=(),
            miktar=satir.miktar,
            birim=satir.birim,
            birim_fiyat=satir.birim_fiyat,
            iskonto=satir.iskonto_tutar,
            kdv_orani=satir.kdv_orani,
            matrah=satir.matrah,
            kdv=satir.kdv_tutar,
            tevkifat=ZERO,
            stopaj=ZERO,
            toplam=satir.toplam,
        )
        for satir in teklif.satirlar
    ]


def _belge(teklif: Teklif, satici: TarafBilgi, alici: TarafBilgi) -> BelgeVeri:
    notlar = []
    if teklif.gecerlilik_tarihi is not None:
        notlar.append(f"Geçerlilik tarihi: {teklif.gecerlilik_tarihi.strftime('%d.%m.%Y')}")
    return BelgeVeri(
        baslik=BASLIK,
        no=teklif.no,
        durum=teklif.durum,
        tarih=teklif.tarih,
        vade_tarihi=None,
        para_birimi=teklif.para_birimi,
        satici=_taraf(satici),
        alici=_taraf(alici),
        satirlar=_satir(teklif),
        matrah=sum((s.matrah for s in teklif.satirlar), ZERO),
        kdv=teklif.kdv_toplam,
        tevkifat=ZERO,
        stopaj=ZERO,
        genel_toplam=teklif.genel_toplam,
        aciklama=teklif.notlar,
        notlar=notlar,
    )


async def pdf_olustur(session: AsyncSession, teklif_id: uuid.UUID) -> tuple[Teklif, bytes]:
    teklif = await service.load(session, teklif_id)
    satici, alici = await service.taraflar(session, teklif)
    belge = _belge(teklif, satici, alici)
    return teklif, await asyncio.to_thread(build_fatura_pdf, belge)


def ek_dosya_adi(teklif: Teklif) -> str:
    return f"teklif-{teklif.no}.pdf"

