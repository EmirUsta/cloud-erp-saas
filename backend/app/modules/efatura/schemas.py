from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

from app.domain.ubl_tr import tckn_gecerli_mi


class FirmaProfiliBase(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    unvan: str = Field(min_length=1, max_length=255)
    vkn: str = Field(pattern=r"^(\d{10}|\d{11})$")
    vergi_dairesi: str | None = None
    adres: str | None = None
    il: str | None = None
    ilce: str | None = None
    posta_kodu: str | None = Field(default=None, pattern=r"^\d{5}$")
    ulke: str = "Türkiye"
    email: str | None = None
    telefon: str | None = None
    ad: str | None = Field(default=None, max_length=64)
    soyad: str | None = Field(default=None, max_length=64)
    negatif_stok_izni: bool = False


class FirmaProfiliIn(FirmaProfiliBase):
    @model_validator(mode="after")
    def _tckn_kurali(self) -> FirmaProfiliIn:
        if len(self.vkn) == 11:
            if not tckn_gecerli_mi(self.vkn):
                raise ValueError("Geçersiz TCKN")
            if not (self.ad or "").strip() or not (self.soyad or "").strip():
                raise ValueError("TCKN ile kayıtlı firmada ad ve soyad zorunludur")
        return self


class FirmaProfiliOut(FirmaProfiliBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID


class GonderimOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    fatura_id: uuid.UUID
    ettn: uuid.UUID
    durum: str
    saglayici: str
    saglayici_ref: str | None
    mesaj: str | None
    saklama_bitis: date
    created_at: datetime


class EntegratorIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    saglayici: Literal["mock", "nilvera"]
    ortam: Literal["test", "canli"]
    api_anahtar: SecretStr | None = None
    etiket: str | None = Field(default=None, max_length=64)
    aktif: bool = True


class EntegratorOut(BaseModel):
    saglayici: str
    ortam: str
    etiket: str | None
    aktif: bool
    anahtar_kayitli: bool
    anahtar_maske: str | None
    guncelleme: datetime


class EntegratorTestOut(BaseModel):
    basarili: bool
    mesaj: str
