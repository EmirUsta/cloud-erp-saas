from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from enum import Enum

import re
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator, model_validator

BARKOD_UZUNLUKLARI = frozenset({8, 12, 13, 14})
BARKOD_GECERSIZ = "Barkod geçersiz"


def _ean13_kontrol_hanesi_ok(kod: str) -> bool:
    toplam = sum(int(rakam) * (1 if indeks % 2 == 0 else 3) for indeks, rakam in enumerate(kod[:12]))
    return (10 - toplam % 10) % 10 == int(kod[12])


def barkod_normalize(ham: str | None) -> str | None:
    if ham is None:
        return None
    temiz = ham.strip()
    if not temiz:
        return None
    if re.fullmatch(r"[0-9]+", temiz) is None or len(temiz) not in BARKOD_UZUNLUKLARI:
        raise ValueError(BARKOD_GECERSIZ)
    if len(temiz) == 13 and not _ean13_kontrol_hanesi_ok(temiz):
        raise ValueError(BARKOD_GECERSIZ)
    return temiz


Barkod = Annotated[str | None, AfterValidator(barkod_normalize)]


class KdvOrani(int, Enum):
    sifir = 0
    bir = 1
    on = 10
    yirmi = 20


class UrunTip(str, Enum):
    stoklu = "stoklu"
    hizmet = "hizmet"


class HareketTip(str, Enum):
    giris = "giris"
    cikis = "cikis"
    duzeltme = "duzeltme"


class UrunCreate(BaseModel):
    kod: str = Field(min_length=1, max_length=64)
    ad: str = Field(min_length=1, max_length=255)
    birim: str = Field(min_length=1, max_length=16)
    kdv_orani: KdvOrani
    alis_fiyati: Decimal = Field(ge=0, max_digits=19, decimal_places=4)
    satis_fiyati: Decimal = Field(ge=0, max_digits=19, decimal_places=4)
    aktif: bool = True
    tip: UrunTip = UrunTip.stoklu
    barkod: Barkod = None


class UrunUpdate(BaseModel):
    kod: str | None = Field(default=None, min_length=1, max_length=64)
    ad: str | None = Field(default=None, min_length=1, max_length=255)
    birim: str | None = Field(default=None, min_length=1, max_length=16)
    kdv_orani: KdvOrani | None = None
    alis_fiyati: Decimal | None = Field(default=None, ge=0, max_digits=19, decimal_places=4)
    satis_fiyati: Decimal | None = Field(default=None, ge=0, max_digits=19, decimal_places=4)
    aktif: bool | None = None
    tip: UrunTip | None = None
    barkod: Barkod = None

    @field_validator("tip")
    @classmethod
    def _tip_bos_olamaz(cls, value: UrunTip | None) -> UrunTip | None:
        if value is None:
            raise ValueError("tip boş olamaz")
        return value


class UrunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    kod: str
    ad: str
    birim: str
    kdv_orani: int
    alis_fiyati: Decimal
    satis_fiyati: Decimal
    aktif: bool
    tip: UrunTip
    barkod: str | None
    created_at: datetime


class DuzeltmeCreate(BaseModel):
    urun_id: uuid.UUID
    miktar: Decimal = Field(max_digits=19, decimal_places=4)
    aciklama: str | None = None
    depo_id: uuid.UUID | None = None


class HareketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    urun_id: uuid.UUID
    depo_id: uuid.UUID
    miktar: Decimal
    tip: str
    kaynak_tip: str | None
    kaynak_id: uuid.UUID | None
    aciklama: str | None
    created_at: datetime


class DepoCreate(BaseModel):
    kod: str = Field(min_length=1, max_length=32)
    ad: str = Field(min_length=1, max_length=255)
    adres: str | None = Field(default=None, max_length=1000)
    varsayilan: bool = False
    aktif: bool = True


class DepoUpdate(BaseModel):
    ad: str | None = Field(default=None, min_length=1, max_length=255)
    adres: str | None = Field(default=None, max_length=1000)
    aktif: bool | None = None
    varsayilan: bool | None = None


class DepoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    kod: str
    ad: str
    adres: str | None
    varsayilan: bool
    aktif: bool
    created_at: datetime


class DepoSilSonuc(BaseModel):
    depo_id: uuid.UUID
    islem: Literal["silindi", "pasiflestirildi"]


class TransferCreate(BaseModel):
    urun_id: uuid.UUID
    kaynak_depo_id: uuid.UUID
    hedef_depo_id: uuid.UUID
    miktar: Decimal = Field(gt=0, max_digits=19, decimal_places=4)
    aciklama: str | None = None

    @model_validator(mode="after")
    def _depolar_farkli(self) -> TransferCreate:
        if self.kaynak_depo_id == self.hedef_depo_id:
            raise ValueError("kaynak_depo_id and hedef_depo_id must differ")
        return self


class TransferOut(BaseModel):
    transfer_id: uuid.UUID
    urun_id: uuid.UUID
    kaynak_depo_id: uuid.UUID
    hedef_depo_id: uuid.UUID
    miktar: Decimal
    kaynak_bakiye: Decimal
    hedef_bakiye: Decimal


class DepoBakiyeOut(BaseModel):
    depo_id: uuid.UUID
    kod: str
    ad: str
    aktif: bool
    bakiye: Decimal


class BakiyeOut(BaseModel):
    urun_id: uuid.UUID
    bakiye: Decimal
    depo_id: uuid.UUID | None = None
    depolar: list[DepoBakiyeOut] | None = None


class UrunBakiyeOut(BaseModel):
    urun_id: uuid.UUID
    bakiye: Decimal
