from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, ConfigDict


class HareketTip(str, Enum):
    borc = "borc"
    alacak = "alacak"


class CariHareketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    cari_id: uuid.UUID
    tip: HareketTip
    tutar: Decimal
    tarih: datetime
    kaynak_tip: str | None
    kaynak_id: uuid.UUID | None
    aciklama: str | None
    para_birimi: str
    doviz_tutar: Decimal | None
    kur: Decimal | None
    created_at: datetime


class BakiyeOut(BaseModel):
    cari_id: uuid.UUID
    bakiye: Decimal


class DovizSatirOut(BaseModel):
    para_birimi: str
    doviz_bakiye: Decimal
    kayitli_tl: Decimal
    kur: Decimal | None
    kur_kaynak: str | None
    kur_tarihi: date | None
    guncel_tl: Decimal | None
    kur_farki: Decimal | None


class DovizBakiyeOut(BaseModel):
    cari_id: uuid.UUID
    tarih: date
    tl_bakiye: Decimal
    toplam_kur_farki: Decimal
    eksik_kurlar: list[str]
    bakiyeler: list[DovizSatirOut]
