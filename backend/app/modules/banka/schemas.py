from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class IcerikOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    hesap_id: uuid.UUID
    dosya_adi: str
    dosya_hash: str
    satir_sayisi: int
    created_at: datetime


class SatirOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    icerik_id: uuid.UUID
    hesap_id: uuid.UUID
    tarih: date
    aciklama: str
    tutar: Decimal
    bakiye: Decimal | None
    referans: str | None
    durum: str
    onerilen_cari_id: uuid.UUID | None
    onerilen_fatura_id: uuid.UUID | None
    guven: Decimal
    kasa_hareket_id: uuid.UUID | None


class EkstreSonuc(BaseModel):
    icerik: IcerikOut
    toplam_satir: int
    eklenen: int
    mukerrer_atlanan: int
    onerili: int


class OnaylaIstek(BaseModel):
    cari_id: uuid.UUID
    fatura_id: uuid.UUID | None = None


class TopluOnaylaIstek(BaseModel):
    esik: Decimal = Field(default=Decimal("90"), ge=0, le=100)
    hesap_id: uuid.UUID | None = None


class TopluSonucSatir(BaseModel):
    satir_id: uuid.UUID
    basarili: bool
    hata: str | None = None
    kasa_hareket_id: uuid.UUID | None = None


class TopluSonuc(BaseModel):
    esik: Decimal
    onaylanan: int
    basarisiz: int
    sonuclar: list[TopluSonucSatir]
