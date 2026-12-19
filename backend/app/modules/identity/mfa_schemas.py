from __future__ import annotations

from pydantic import BaseModel, Field


class MfaParola(BaseModel):
    parola: str = Field(min_length=1, max_length=256)


class MfaKod(BaseModel):
    kod: str = Field(min_length=6, max_length=32)


class MfaKapat(BaseModel):
    parola: str = Field(min_length=1, max_length=256)
    kod: str = Field(min_length=6, max_length=32)


class MfaKurulumOut(BaseModel):
    secret: str
    otpauth_uri: str


class MfaEtkinlestirOut(BaseModel):
    kurtarma_kodlari: list[str]


class MfaGirisDogrula(BaseModel):
    mfa_token: str = Field(min_length=1, max_length=4096)
    kod: str = Field(min_length=6, max_length=32)


class GirisYaniti(BaseModel):
    access_token: str | None = None
    refresh_token: str | None = None
    token_type: str = "bearer"
    mfa_required: bool = False
    mfa_token: str | None = None
