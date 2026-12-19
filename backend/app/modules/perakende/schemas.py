from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

ZERO = Decimal("0")


class OdemeIstek(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nakit: Decimal = Field(default=ZERO, ge=0, max_digits=19, decimal_places=4)
    kart: Decimal = Field(default=ZERO, ge=0, max_digits=19, decimal_places=4)


class SatirIstek(BaseModel):
    model_config = ConfigDict(extra="forbid")

    urun_id: uuid.UUID
    miktar: Decimal = Field(gt=0, max_digits=19, decimal_places=4)
    birim_fiyat_kdv_dahil: Decimal | None = Field(default=None, ge=0, max_digits=19, decimal_places=4)


class FisIstek(BaseModel):
    model_config = ConfigDict(extra="forbid")

    istemci_id: uuid.UUID
    depo_id: uuid.UUID
    satirlar: list[SatirIstek] = Field(min_length=1, max_length=500)
    odeme: OdemeIstek = Field(default_factory=OdemeIstek)
    kart_hesap_id: uuid.UUID | None = None


class SatirOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sira: int
    urun_id: uuid.UUID
    ad: str
    barkod: str | None
    miktar: Decimal
    birim_fiyat_kdv_dahil: Decimal
    kdv_orani: int
    matrah: Decimal
    kdv: Decimal
    tutar_kdv_dahil: Decimal


class FisOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    istemci_id: uuid.UUID
    no: str
    depo_id: uuid.UUID
    tarih: datetime
    durum: str
    toplam_kdv_dahil: Decimal
    kdv_toplam: Decimal
    matrah_toplam: Decimal
    nakit: Decimal
    kart: Decimal
    para_ustu: Decimal
    nakit_hesap_id: uuid.UUID | None
    kart_hesap_id: uuid.UUID | None
    iade_edilen_fis_id: uuid.UUID | None
    olusturan_user_id: uuid.UUID | None
    satirlar: list[SatirOut]


class FisDetayOut(FisOut):
    iade_fis_id: uuid.UUID | None = None


class KdvKirilimOut(BaseModel):
    kdv_orani: int
    matrah: Decimal
    kdv: Decimal
    tutar_kdv_dahil: Decimal


class GunOzetiOut(BaseModel):
    tarih: date
    fis_sayisi: int
    iade_sayisi: int
    satis_toplam: Decimal
    iade_toplam: Decimal
    net_toplam: Decimal
    nakit: Decimal
    kart: Decimal
    para_ustu: Decimal
    kdv_kirilim: list[KdvKirilimOut]


class GunSonuIstek(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tarih: date
    z_no: str = Field(min_length=1, max_length=64)
    z_toplam: Decimal = Field(ge=0, max_digits=19, decimal_places=4)
    z_kdv: Decimal | None = Field(default=None, ge=0, max_digits=19, decimal_places=4)
    nakit_sayim: Decimal | None = Field(default=None, ge=0, max_digits=19, decimal_places=4)
    aciklama: str | None = Field(default=None, max_length=500)


class GunSonuOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tarih: date
    z_no: str
    z_toplam: Decimal
    z_kdv: Decimal | None
    sistem_toplam: Decimal
    fark: Decimal
    nakit_sayim: Decimal | None
    aciklama: str | None
    olusturan_user_id: uuid.UUID | None
    created_at: datetime
