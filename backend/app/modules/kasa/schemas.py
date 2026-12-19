from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.doviz.service import normalize_para_birimi


class HesapTip(str, Enum):
    kasa = "kasa"
    banka = "banka"


class HesapCreate(BaseModel):
    ad: str = Field(min_length=1, max_length=255)
    tip: HesapTip
    para_birimi: str = Field(default="TRY", min_length=3, max_length=3)
    iban: str | None = Field(default=None, max_length=34)

    @field_validator("para_birimi")
    @classmethod
    def _para_birimi(cls, value: str) -> str:
        return normalize_para_birimi(value)


class HesapUpdate(BaseModel):
    ad: str | None = Field(default=None, min_length=1, max_length=255)
    tip: HesapTip | None = None
    para_birimi: str | None = Field(default=None, min_length=3, max_length=3)
    iban: str | None = Field(default=None, max_length=34)

    @field_validator("para_birimi")
    @classmethod
    def _para_birimi(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return normalize_para_birimi(value)


class HesapOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    ad: str
    tip: HesapTip
    para_birimi: str
    iban: str | None
    created_at: datetime


class HesapListOut(HesapOut):
    bakiye: str


class OdemeIstek(BaseModel):
    hesap_id: uuid.UUID
    cari_id: uuid.UUID
    tutar: Decimal = Field(gt=0, max_digits=19, decimal_places=4)
    kur: Decimal | None = Field(default=None, gt=0, max_digits=19, decimal_places=6)
    tarih: datetime | None = None
    aciklama: str | None = None
    istemci_id: uuid.UUID | None = None


class HesapHareketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    hesap_id: uuid.UUID
    tip: str
    tutar: Decimal
    tarih: datetime
    cari_id: uuid.UUID | None
    aciklama: str | None
    kur: Decimal | None
    tutar_tl: Decimal | None
    created_at: datetime


class HesapBakiyeOut(BaseModel):
    hesap_id: uuid.UUID
    bakiye: Decimal
