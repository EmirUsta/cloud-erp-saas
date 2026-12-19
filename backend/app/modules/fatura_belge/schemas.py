from __future__ import annotations

import uuid
import re
from datetime import datetime
from functools import lru_cache

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

KONU_MAKS = 200
MESAJ_MAKS = 5000
SATIR_SONU_KARAKTERLERI = ("\r", "\n")
URL_DESENI = re.compile(r"https?://|www\.", re.IGNORECASE)


class FaturaBelgeAyar(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FATURA_BELGE_", extra="ignore")

    gonder_dakika_limiti: int = Field(default=10, ge=1)
    gonder_gunluk_limiti: int = Field(default=200, ge=1)
    dogrulanmamis_gunluk_limiti: int = Field(default=20, ge=1)
    mesajda_url_maks: int = Field(default=2, ge=0)


@lru_cache
def get_ayar() -> FaturaBelgeAyar:
    return FaturaBelgeAyar()


class GonderIn(BaseModel):
    alici_email: EmailStr | None = None
    konu: str | None = Field(default=None, max_length=KONU_MAKS)
    mesaj: str | None = Field(default=None, max_length=MESAJ_MAKS)

    @model_validator(mode="after")
    def _url_siniri(self) -> "GonderIn":
        metin = f"{self.konu or ''}\n{self.mesaj or ''}"
        if len(URL_DESENI.findall(metin)) > get_ayar().mesajda_url_maks:
            raise ValueError("Konu ve mesaj en fazla izin verilen sayıda bağlantı içerebilir")
        return self

    @field_validator("konu")
    @classmethod
    def _konu_satir_sonu_yok(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if any(c in value for c in SATIR_SONU_KARAKTERLERI):
            raise ValueError("konu satır sonu karakteri içeremez")
        value = value.strip()
        return value or None

    @field_validator("mesaj")
    @classmethod
    def _mesaj_normalize(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.replace("\r\n", "\n").replace("\r", "\n").strip()
        return value or None


class GonderimOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    fatura_id: uuid.UUID
    alici: str
    konu: str
    durum: str
    hata: str | None
    ek_adi: str
    ek_boyutu: int
    zaman: datetime
