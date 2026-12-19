from __future__ import annotations

import uuid

from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field

from app.core.security import parola_bayt_kontrol

ParolaYeni = Annotated[str, Field(min_length=8, max_length=256), AfterValidator(parola_bayt_kontrol)]
ParolaMevcut = Annotated[str, Field(max_length=256), AfterValidator(parola_bayt_kontrol)]


class RegisterRequest(BaseModel):
    tenant_name: str = Field(min_length=1, max_length=255)
    tenant_slug: str = Field(min_length=2, max_length=63, pattern=r"^[a-z0-9][a-z0-9-]*$")
    email: EmailStr
    password: ParolaYeni
    full_name: str | None = None


class LoginRequest(BaseModel):
    tenant_slug: str
    email: EmailStr
    password: ParolaMevcut


class AccessTokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class MfaGerekliYanit(BaseModel):
    mfa_required: bool = True
    mfa_token: str


class KayitCevabi(BaseModel):
    mesaj: str


class DevEpostaDogrula(BaseModel):
    email: str = Field(min_length=3, max_length=255)


class PasswordResetRequest(BaseModel):
    tenant_slug: str
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    token: str = Field(min_length=1, max_length=256)
    new_password: ParolaYeni


class VerifyEmailConfirm(BaseModel):
    token: str = Field(min_length=1, max_length=256)


class ChangePassword(BaseModel):
    old_password: ParolaMevcut
    new_password: ParolaYeni


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    email: str
    full_name: str | None
    roles: list[str]
    email_verified: bool = False
    iki_asamali_aktif: bool = False
