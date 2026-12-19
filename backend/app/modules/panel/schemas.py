from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel

from app.modules.rapor.schemas import KasaOzeti


class CariOzetSatir(BaseModel):
    cari_id: uuid.UUID
    unvan: str
    bakiye: Decimal


class CariOzetGrup(BaseModel):
    toplam: Decimal
    adet: int
    en_buyuk: list[CariOzetSatir]


class CariOzet(BaseModel):
    alacaklar: CariOzetGrup
    borclar: CariOzetGrup


class DonemFatura(BaseModel):
    baslangic: date
    bitis: date
    satis_adet: int
    satis_toplam_tl: Decimal
    alis_adet: int
    alis_toplam_tl: Decimal


class FaturaOzet(BaseModel):
    bu_ay: DonemFatura
    gecen_ay: DonemFatura


class CekTurOzet(BaseModel):
    tur: str
    adet: int
    toplam: Decimal


class CekOzet(BaseModel):
    bitis: date
    adet: int
    toplam: Decimal
    turler: list[CekTurOzet]


class NegatifStokSatir(BaseModel):
    urun_id: uuid.UUID
    kod: str
    ad: str
    bakiye: Decimal


class StokOzet(BaseModel):
    negatif_adet: int
    negatifler: list[NegatifStokSatir]


class MuhasebeOzet(BaseModel):
    aktif: bool
    bekleyen_fatura_adet: int


class HareketSatir(BaseModel):
    tarih: datetime
    tur: str
    cari_unvan: str
    aciklama: str | None
    tutar: Decimal
    para_birimi: str


class PanelOzet(BaseModel):
    cari: CariOzet
    kasa: KasaOzeti
    faturalar: FaturaOzet
    taslak_fatura_adet: int
    cekler: CekOzet
    stok: StokOzet
    muhasebe: MuhasebeOzet
    son_hareketler: list[HareketSatir]


class KurulumAdim(BaseModel):
    kod: str
    tamam: bool


class KurulumDurumu(BaseModel):
    adimlar: list[KurulumAdim]
    tamamlanan: int
    toplam: int
