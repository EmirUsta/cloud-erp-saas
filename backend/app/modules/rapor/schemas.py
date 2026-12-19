from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class EkstreSatir(BaseModel):
    tarih: datetime
    tip: str
    aciklama: str | None
    borc: Decimal
    alacak: Decimal
    bakiye: Decimal
    para_birimi: str = "TRY"
    doviz_borc: Decimal | None = None
    doviz_alacak: Decimal | None = None
    kur: Decimal | None = None


class Ekstre(BaseModel):
    cari_id: uuid.UUID
    unvan: str
    baslangic: date | None
    bitis: date | None
    acilis_bakiyesi: Decimal
    toplam_borc: Decimal
    toplam_alacak: Decimal
    kapanis_bakiyesi: Decimal
    doviz_kolonlari: bool = False
    satirlar: list[EkstreSatir]


class CariBakiye(BaseModel):
    cari_id: uuid.UUID
    unvan: str
    borc: Decimal
    alacak: Decimal
    bakiye: Decimal


class StokDepoBakiye(BaseModel):
    depo_id: uuid.UUID
    kod: str
    ad: str
    bakiye: Decimal


class StokDurum(BaseModel):
    urun_id: uuid.UUID
    kod: str
    ad: str
    birim: str
    bakiye: Decimal
    satis_fiyati: Decimal
    deger: Decimal
    depolar: list[StokDepoBakiye] = Field(default_factory=list)


class StokDurumu(BaseModel):
    satirlar: list[StokDurum]
    toplam_deger: Decimal
    depo_id: uuid.UUID | None = None


class OzetSatir(BaseModel):
    donem: str
    matrah: Decimal
    kdv: Decimal
    toplam: Decimal


class TipOzet(BaseModel):
    matrah: Decimal
    kdv: Decimal
    toplam: Decimal
    aylik: list[OzetSatir]


class SatisOzeti(BaseModel):
    baslangic: date | None
    bitis: date | None
    satis: TipOzet
    alis: TipOzet


class KasaHesapBakiye(BaseModel):
    hesap_id: uuid.UUID
    ad: str
    tip: str
    para_birimi: str
    bakiye: Decimal


class ParaBirimiToplam(BaseModel):
    para_birimi: str
    toplam: Decimal


class KasaOzeti(BaseModel):
    hesaplar: list[KasaHesapBakiye]
    toplamlar: list[ParaBirimiToplam]
