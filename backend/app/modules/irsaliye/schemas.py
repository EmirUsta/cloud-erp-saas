from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.fatura.schemas import TarafBilgi


SATIR_MAKS = 500


class IrsaliyeTip(str, Enum):
    satis = "satis"
    alis = "alis"


class IrsaliyeSatirIn(BaseModel):
    urun_id: uuid.UUID
    miktar: Decimal = Field(gt=0, max_digits=19, decimal_places=4)
    birim: str = Field(default="adet", min_length=1, max_length=16)
    birim_fiyat: Decimal | None = Field(default=None, ge=0, max_digits=19, decimal_places=4)
    aciklama: str | None = None


class IrsaliyeCreate(BaseModel):
    tip: IrsaliyeTip
    cari_id: uuid.UUID
    no: str | None = Field(default=None, min_length=1, max_length=32)
    tarih: date | None = None
    sevk_tarihi: date | None = None
    depo_id: uuid.UUID | None = None
    teslim_alan: str | None = Field(default=None, max_length=255)
    arac_plaka: str | None = Field(default=None, max_length=16)
    sofor_adi: str | None = Field(default=None, max_length=255)
    sofor_tckn: str | None = Field(default=None, pattern=r"^\d{11}$")
    teslimat_adres: str | None = None
    teslimat_il: str | None = Field(default=None, max_length=64)
    teslimat_ilce: str | None = Field(default=None, max_length=64)
    teslimat_posta_kodu: str | None = Field(default=None, pattern=r"^\d{5}$")
    aciklama: str | None = None
    satirlar: list[IrsaliyeSatirIn] = Field(min_length=1, max_length=SATIR_MAKS)

    @model_validator(mode="after")
    def _no_kurali(self) -> IrsaliyeCreate:
        if self.tip is IrsaliyeTip.alis and not self.no:
            raise ValueError("Alış irsaliyesinde belge no zorunludur")
        if self.tip is IrsaliyeTip.satis and self.no is not None:
            raise ValueError("Satış irsaliyesinin numarası onayda otomatik atanır")
        return self


class IrsaliyeUpdate(BaseModel):
    cari_id: uuid.UUID | None = None
    no: str | None = Field(default=None, min_length=1, max_length=32)
    tarih: date | None = None
    sevk_tarihi: date | None = None
    depo_id: uuid.UUID | None = None
    teslim_alan: str | None = Field(default=None, max_length=255)
    arac_plaka: str | None = Field(default=None, max_length=16)
    sofor_adi: str | None = Field(default=None, max_length=255)
    sofor_tckn: str | None = Field(default=None, pattern=r"^\d{11}$")
    teslimat_adres: str | None = None
    teslimat_il: str | None = Field(default=None, max_length=64)
    teslimat_ilce: str | None = Field(default=None, max_length=64)
    teslimat_posta_kodu: str | None = Field(default=None, pattern=r"^\d{5}$")
    aciklama: str | None = None
    satirlar: list[IrsaliyeSatirIn] | None = Field(default=None, min_length=1, max_length=SATIR_MAKS)


class IrsaliyeFaturaBirlestir(BaseModel):
    irsaliye_ids: list[uuid.UUID] = Field(min_length=1)


class IrsaliyeSatirOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sira: int
    urun_id: uuid.UUID
    miktar: Decimal
    birim: str
    birim_fiyat: Decimal | None
    aciklama: str | None


class IrsaliyeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    tip: str
    durum: str
    no: str | None
    cari_id: uuid.UUID
    depo_id: uuid.UUID
    tarih: date
    sevk_tarihi: date | None
    teslim_alan: str | None
    arac_plaka: str | None
    sofor_adi: str | None
    sofor_tckn: str | None
    teslimat_adres: str | None
    teslimat_il: str | None
    teslimat_ilce: str | None
    teslimat_posta_kodu: str | None
    aciklama: str | None
    fatura_id: uuid.UUID | None
    created_at: datetime
    alici_bilgi: TarafBilgi | None = None
    satici_bilgi: TarafBilgi | None = None
    satirlar: list[IrsaliyeSatirOut]
