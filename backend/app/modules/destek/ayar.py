from __future__ import annotations

from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class DestekAyar(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    support_email: str = ""

    @field_validator("support_email")
    @classmethod
    def _check_email(cls, value: str) -> str:
        temiz = value.strip()
        if not temiz:
            return ""
        if "@" not in temiz or any(c in temiz for c in "\r\n\x00 "):
            raise ValueError("SUPPORT_EMAIL geçerli bir e-posta adresi olmalı")
        return temiz


@lru_cache
def get_destek_ayar() -> DestekAyar:
    return DestekAyar()
