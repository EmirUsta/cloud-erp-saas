from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.modules.doviz.service import normalize_para_birimi
from app.modules.fatura.schemas import SATIR_MAKS, TarafBilgi


class TeklifDurum(str, Enum):
    taslak = "taslak"
    gonderildi = "gonderildi"
    kabul = "kabul"
    ret = "ret"
    faturalandi = "faturalandi"
    iptal = "iptal"


class TeklifSatirIn(BaseModel):
    urun_id: uuid.UUID | None = None
    aciklama: str | None = None
    miktar: Decimal = Field(gt=0, max_digits=19, decimal_places=4)
    birim: str = Field(default="adet", min_length=1, max_length=16)
    birim_fiyat: Decimal = Field(ge=0, max_digits=19, decimal_places=4)
    iskonto_orani: Decimal | None = Field(default=None, ge=0, le=100, max_digits=19, decimal_places=4)
    kdv_orani: Literal[0, 1, 10, 20] | None = None

    @model_validator(mode="after")
    def _kdv_kontrol(self) -> TeklifSatirIn:
        if self.kdv_orani is None and self.urun_id is None:
            raise ValueError("kdv_orani zorunlu (urun_id verilmediğinde)")
        return self


class TeklifCreate(BaseModel):
    cari_id: uuid.UUID
    tarih: date | None = None
    gecerlilik_tarihi: date | None = None
    para_birimi: str = Field(default="TRY", min_length=3, max_length=3)
    notlar: str | None = None
    satirlar: list[TeklifSatirIn] = Field(min_length=1, max_length=SATIR_MAKS)

    @field_validator("para_birimi")
    @classmethod
    def _para_birimi(cls, value: str) -> str:
        return _yalniz_try(normalize_para_birimi(value))


class TeklifGonderIn(BaseModel):
    eposta: bool = False
    alici: EmailStr | None = None
    mesaj: str | None = Field(default=None, max_length=2000)


class TeklifUpdate(BaseModel):
    cari_id: uuid.UUID | None = None
    tarih: date | None = None
    gecerlilik_tarihi: date | None = None
    notlar: str | None = None
    satirlar: list[TeklifSatirIn] | None = Field(default=None, min_length=1, max_length=SATIR_MAKS)


def _yalniz_try(para_birimi: str) -> str:
    if para_birimi != "TRY":
        raise ValueError("Teklif yalnızca TRY para biriminde düzenlenebilir")
    return para_birimi


class TeklifSatirOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sira: int
    urun_id: uuid.UUID | None
    aciklama: str | None
    miktar: Decimal
    birim: str
    birim_fiyat: Decimal
    iskonto_orani: Decimal | None
    kdv_orani: int
    brut_tutar: Decimal
    iskonto_tutar: Decimal
    matrah: Decimal
    kdv_tutar: Decimal
    toplam: Decimal


class TeklifOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    no: str
    cari_id: uuid.UUID
    tarih: date
    gecerlilik_tarihi: date | None
    durum: str
    para_birimi: str
    notlar: str | None
    ara_toplam: Decimal
    iskonto_toplam: Decimal
    kdv_toplam: Decimal
    genel_toplam: Decimal
    fatura_id: uuid.UUID | None
    olusturan_user_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
    alici_bilgi: TarafBilgi | None = None
    satici_bilgi: TarafBilgi | None = None
    satirlar: list[TeklifSatirOut]
