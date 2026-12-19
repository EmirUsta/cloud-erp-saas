from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, EmailStr, Field, TypeAdapter, field_validator, model_validator

from app.modules.cari.kimlik import kimlik_hatasi


_EPOSTA = TypeAdapter(EmailStr)


def _tek_eposta(deger: str | None) -> str | None:
    if deger is None or not deger.strip():
        return None
    return _EPOSTA.validate_python(deger.strip())


class CariTip(str, Enum):
    musteri = "musteri"
    tedarikci = "tedarikci"


class CariBase(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    unvan: str = Field(min_length=1, max_length=255)
    vergi_no: str | None = Field(default=None, min_length=10, max_length=11, pattern=r"^\d+$")
    ad: str | None = Field(default=None, max_length=64)
    soyad: str | None = Field(default=None, max_length=64)
    tip: CariTip
    telefon: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=255)
    adres: str | None = None
    il: str | None = Field(default=None, max_length=64)
    ilce: str | None = Field(default=None, max_length=64)
    posta_kodu: str | None = Field(default=None, pattern=r"^\d{5}$")
    vergi_dairesi: str | None = Field(default=None, max_length=128)
    ulke: str = Field(default="Türkiye", min_length=1, max_length=64)


class CariCreate(CariBase):
    @field_validator("email")
    @classmethod
    def _eposta(cls, value: str | None) -> str | None:
        return _tek_eposta(value)

    @model_validator(mode="after")
    def _kimlik_kurali(self) -> CariCreate:
        hata = kimlik_hatasi(self.vergi_no, self.ad, self.soyad)
        if hata is not None:
            raise ValueError(hata)
        return self


class CariUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    @field_validator("email")
    @classmethod
    def _eposta(cls, value: str | None) -> str | None:
        return _tek_eposta(value)

    unvan: str | None = Field(default=None, min_length=1, max_length=255)
    vergi_no: str | None = Field(default=None, min_length=10, max_length=11, pattern=r"^\d+$")
    ad: str | None = Field(default=None, max_length=64)
    soyad: str | None = Field(default=None, max_length=64)
    tip: CariTip | None = None
    telefon: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=255)
    adres: str | None = None
    il: str | None = Field(default=None, max_length=64)
    ilce: str | None = Field(default=None, max_length=64)
    posta_kodu: str | None = Field(default=None, pattern=r"^\d{5}$")
    vergi_dairesi: str | None = Field(default=None, max_length=128)
    ulke: str | None = Field(default=None, min_length=1, max_length=64)


class CariOut(CariBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    created_at: datetime


class CariListOut(CariOut):
    bakiye: str
