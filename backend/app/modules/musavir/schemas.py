from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from typing import Annotated

from pydantic import AfterValidator, BaseModel, EmailStr, Field

from app.core.security import parola_bayt_kontrol

ParolaYeni = Annotated[str, Field(min_length=8, max_length=256), AfterValidator(parola_bayt_kontrol)]
ParolaMevcut = Annotated[str, Field(max_length=256), AfterValidator(parola_bayt_kontrol)]


class MusavirRegister(BaseModel):
    email: EmailStr
    password: ParolaYeni
    ad: str = Field(min_length=1, max_length=255)


class MusavirLogin(BaseModel):
    email: EmailStr
    password: ParolaMevcut


class MusavirRefresh(BaseModel):
    refresh_token: str


class MusavirTokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class MusavirPasswordResetRequest(BaseModel):
    email: EmailStr


class MusavirPasswordResetConfirm(BaseModel):
    token: str = Field(min_length=1, max_length=256)
    new_password: ParolaYeni


class MusavirVerifyEmailConfirm(BaseModel):
    token: str = Field(min_length=1, max_length=256)


class MusavirChangePassword(BaseModel):
    old_password: ParolaMevcut
    new_password: ParolaYeni


class MusavirOut(BaseModel):
    id: uuid.UUID
    email: str
    ad: str
    email_verified: bool = False
    iki_asamali_aktif: bool = False


class DavetCreate(BaseModel):
    email: EmailStr


class FirmaMusavirOut(BaseModel):
    id: uuid.UUID
    email: str
    durum: str
    created_at: datetime
    kabul_tarihi: datetime | None
    musavir_ad: str | None = None


class DavetOlusturOut(FirmaMusavirOut):
    kod: str
    kod_son_kullanma: datetime


class DavetKabul(BaseModel):
    kod: str = Field(min_length=1, max_length=256)


class FirmaOut(BaseModel):
    tenant_id: uuid.UUID
    ad: str
    slug: str


class TenantToken(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    tenant_id: uuid.UUID


class OzetFirma(BaseModel):
    tenant_id: uuid.UUID
    ad: str
    slug: str
    cari_bakiye: Decimal | None = None
    taslak_fatura_sayisi: int | None = None
    ay_onayli_satis_matrah: Decimal | None = None
    hata: str | None = None
