from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.doviz.service import normalize_para_birimi

TurTipi = Literal["doviz_alis", "doviz_satis", "efektif_alis", "efektif_satis"]
KurDeger = Decimal | None


class DovizKuruOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tarih: date
    para_birimi: str
    birim: int
    doviz_alis: KurDeger
    doviz_satis: KurDeger
    efektif_alis: KurDeger
    efektif_satis: KurDeger
    kaynak: str


class KurListesiOut(BaseModel):
    istenen_tarih: date
    gercek_tarih: date
    kurlar: list[DovizKuruOut]


class KurOut(BaseModel):
    para_birimi: str
    tur: TurTipi
    kur: Decimal
    kaynak: Literal["firma", "tcmb", "sabit"]
    istenen_tarih: date
    gercek_tarih: date


class TcmbGuncellemeOut(BaseModel):
    istenen_tarih: date
    bulten_tarihi: date
    kur_sayisi: int


class FirmaKuruCreate(BaseModel):
    tarih: date
    para_birimi: str = Field(min_length=3, max_length=3)
    kur: Decimal = Field(gt=0, max_digits=19, decimal_places=6)
    aciklama: str | None = Field(default=None, max_length=255)

    @field_validator("para_birimi")
    @classmethod
    def _pb(cls, value: str) -> str:
        return normalize_para_birimi(value)


class FirmaKuruUpdate(BaseModel):
    kur: Decimal | None = Field(default=None, gt=0, max_digits=19, decimal_places=6)
    aciklama: str | None = Field(default=None, max_length=255)


class FirmaKuruOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tarih: date
    para_birimi: str
    kur: Decimal
    aciklama: str | None
