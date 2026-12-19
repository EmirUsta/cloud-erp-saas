from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class CekTur(str, Enum):
    alinan_cek = "alinan_cek"
    verilen_cek = "verilen_cek"
    alacak_senedi = "alacak_senedi"
    borc_senedi = "borc_senedi"


class CekDurum(str, Enum):
    portfoy = "portfoy"
    tahsilde = "tahsilde"
    tahsil_edildi = "tahsil_edildi"
    ciro_edildi = "ciro_edildi"
    karsiliksiz = "karsiliksiz"
    odendi = "odendi"
    iptal = "iptal"


class CekCreate(BaseModel):
    tur: CekTur
    no: str = Field(min_length=1, max_length=64)
    banka_adi: str | None = Field(default=None, max_length=255)
    sube: str | None = Field(default=None, max_length=255)
    hesap_no: str | None = Field(default=None, max_length=64)
    kesideci: str | None = Field(default=None, max_length=255)
    duzenleyen: str | None = Field(default=None, max_length=255)
    vade: date
    tutar: Decimal = Field(gt=0, max_digits=19, decimal_places=4)
    para_birimi: Literal["TRY"] = "TRY"
    cari_id: uuid.UUID
    tarih: date | None = None


class IslemIstek(BaseModel):
    tarih: date | None = None


class TahsilIstek(IslemIstek):
    hesap_id: uuid.UUID


class OdeIstek(IslemIstek):
    hesap_id: uuid.UUID


class CiroIstek(IslemIstek):
    cari_id: uuid.UUID


class CekOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    tur: CekTur
    no: str
    banka_adi: str | None
    sube: str | None
    hesap_no: str | None
    kesideci: str | None
    duzenleyen: str | None
    vade: date
    tutar: Decimal
    para_birimi: str
    cari_id: uuid.UUID
    durum: CekDurum
    created_at: datetime


class CekHareketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    cek_id: uuid.UUID
    eski_durum: CekDurum | None
    yeni_durum: CekDurum
    tarih: datetime
    aciklama: str
    ilgili_cari_id: uuid.UUID | None
    kasa_hareket_id: uuid.UUID | None


class CekDetayOut(CekOut):
    hareketler: list[CekHareketOut]


class VadeKalemOut(BaseModel):
    id: uuid.UUID
    tur: CekTur
    no: str
    vade: date
    tutar: Decimal
    durum: CekDurum
    cari_id: uuid.UUID
    gecikmis: bool


class VadeToplamOut(BaseModel):
    tur: CekTur
    adet: int
    toplam: Decimal


class VadeRaporuOut(BaseModel):
    gun: int
    bas: date
    bit: date
    kalemler: list[VadeKalemOut]
    toplamlar: list[VadeToplamOut]
