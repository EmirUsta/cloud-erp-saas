from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

RolAdi = Literal["yonetici", "muhasebe", "satis", "salt_okunur"]


class KullaniciOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str | None
    rol: str | None
    is_active: bool
    email_verified: bool
    iki_asamali_aktif: bool = False
    created_at: datetime


class DavetCreate(BaseModel):
    email: EmailStr
    rol: RolAdi


class DavetOlusturOut(BaseModel):
    email: str
    rol: RolAdi
    kod: str
    kod_son_kullanma: datetime


class KullaniciGuncelle(BaseModel):
    rol: RolAdi | None = None
    is_active: bool | None = None


class DavetKabul(BaseModel):
    kod: str = Field(min_length=1, max_length=256)
    ad: str = Field(min_length=1, max_length=255)
    parola: str = Field(min_length=8, max_length=72)


class DavetKabulOut(BaseModel):
    tenant_slug: str
    email: str
