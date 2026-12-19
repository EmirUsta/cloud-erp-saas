from __future__ import annotations

import ipaddress
from functools import lru_cache
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

MIN_SECRET_LENGTH = 32
PLACEHOLDER_PREFIXES = ("change-me", "changeme", "your-secret-key-here", "your_secret", "secret-key")
PLACEHOLDER_VALUES = frozenset({"", "secret", "password", "jwt_secret", "jwtsecret"})
ALLOWED_ALGORITHMS = frozenset({"HS256", "HS384", "HS512"})
EMAIL_BACKENDS = frozenset({"disabled", "console", "smtp"})
URETIM_ORTAMI = "production"
YER_TUTUCU_IZI = "replace"
BILINEN_ORNEK_DEGERLER = frozenset({"test-only-secret-0123456789-abcdefghijklmnopqrstuvwxyz"})
VARSAYILAN_DB_KIMLIKLERI = frozenset({("erp", "erp"), ("app_rw", "app_rw"), ("isci_rw", "isci_rw")})
VARSAYILAN_SERVIS_PAROLALARI = frozenset({"app_rw", "isci_rw"})


def _yer_tutucu_mu(deger: str) -> bool:
    temiz = deger.strip().lower()
    return YER_TUTUCU_IZI in temiz or temiz in BILINEN_ORNEK_DEGERLER


def _uretim_veritabani_kontrol(url: str, ad: str) -> None:
    if YER_TUTUCU_IZI in url.lower():
        raise ValueError(f"{ad} yer tutucu içeriyor; üretimde gerçek bağlantı bilgisi verin")
    kimlik = make_url(url)
    if (kimlik.username, kimlik.password) in VARSAYILAN_DB_KIMLIKLERI:
        raise ValueError(f"{ad} varsayılan veritabanı kullanıcı/parolasını içeriyor")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://erp:erp@localhost:5435/erp"
    database_url_app: str = "postgresql+asyncpg://app_rw:app_rw@localhost:5435/erp"
    app_db_password: str = "app_rw"
    database_url_worker: str = "postgresql+asyncpg://isci_rw:isci_rw@localhost:5435/erp"
    isci_db_password: str = "isci_rw"
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 30
    refresh_token_days: int = 7
    access_token_dakika: int = 15
    refresh_gun: int = 7
    cerez_secure: bool = True
    db_null_pool: bool = False
    efatura_provider: str = "mock"
    redis_url: str | None = None
    rate_limit_enabled: bool = True
    rate_limit_login_per_min: int = 10
    rate_limit_register_per_min: int = 5
    rate_limit_davet_per_min: int = 20
    trusted_proxy_count: int = 0
    trusted_proxies: list[str] = []
    davet_kod_gun: int = 7
    app_env: Literal["production", "development", "test"] = "production"
    allow_dev_routes: bool = False
    email_backend: str = "disabled"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    frontend_base_url: str = "http://localhost:3100"
    rate_limit_email_per_min: int = 5
    email_token_minutes: int = 60
    cors_origins: list[str] = ["http://localhost:3100", "http://127.0.0.1:3100"]
    tcmb_base_url: str = "https://www.tcmb.gov.tr/kurlar"
    tcmb_timeout: float = 10.0
    totp_enc_key: str | None = None
    nilvera_api_url_test: str = "https://apitest.nilvera.com"
    nilvera_api_url_canli: str = "https://api.nilvera.com"
    nilvera_ortam: str = "test"
    urun_adi: str = "Esnaf Defteri"
    destek_eposta: str = "destek@ornek.com.tr"
    alan_adi: str = "ornek.com.tr"
    sirket_unvan: str = "[ŞİRKET UNVANI]"
    odeme_iban: str = ""
    odeme_alici_unvan: str = ""
    odeme_banka: str = ""

    @field_validator("jwt_secret")
    @classmethod
    def _check_secret(cls, value: str) -> str:
        stripped = value.strip()
        lowered = stripped.lower()
        if len(stripped) < MIN_SECRET_LENGTH:
            raise ValueError(
                f"JWT_SECRET must be at least {MIN_SECRET_LENGTH} characters. Generate one with: "
                'python -c "import secrets;print(secrets.token_urlsafe(48))"'
            )
        if lowered.startswith(PLACEHOLDER_PREFIXES) or lowered in PLACEHOLDER_VALUES:
            raise ValueError("JWT_SECRET is a known placeholder value; set a random secret")
        return value

    @field_validator("jwt_algorithm")
    @classmethod
    def _check_algorithm(cls, value: str) -> str:
        if value not in ALLOWED_ALGORITHMS:
            raise ValueError(f"JWT_ALGORITHM must be one of {sorted(ALLOWED_ALGORITHMS)}")
        return value

    @field_validator("email_backend")
    @classmethod
    def _check_backend(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in EMAIL_BACKENDS:
            raise ValueError(f"EMAIL_BACKEND must be one of {sorted(EMAIL_BACKENDS)}")
        return value

    @model_validator(mode="after")
    def _check_cerez(self) -> "Settings":
        if self.app_env == "production" and not self.cerez_secure:
            raise ValueError("CEREZ_SECURE=false is not allowed when APP_ENV=production")
        return self

    @model_validator(mode="after")
    def _check_uretim(self) -> "Settings":
        if self.app_env != URETIM_ORTAMI:
            return self
        if _yer_tutucu_mu(self.jwt_secret):
            raise ValueError("JWT_SECRET örnek veya yer tutucu değer; rastgele bir değer üretin")
        if self.totp_enc_key and _yer_tutucu_mu(self.totp_enc_key):
            raise ValueError("TOTP_ENC_KEY örnek veya yer tutucu değer; rastgele bir değer üretin")
        for ad, url in (
            ("DATABASE_URL", self.database_url),
            ("DATABASE_URL_APP", self.database_url_app),
            ("DATABASE_URL_WORKER", self.database_url_worker),
        ):
            _uretim_veritabani_kontrol(url, ad)
        for ad, parola in (("APP_DB_PASSWORD", self.app_db_password), ("ISCI_DB_PASSWORD", self.isci_db_password)):
            if parola.strip().lower() in VARSAYILAN_SERVIS_PAROLALARI or YER_TUTUCU_IZI in parola.lower():
                raise ValueError(f"{ad} varsayılan veya yer tutucu değer; gerçek parola verin")
        if not self.redis_url:
            raise ValueError("REDIS_URL üretimde zorunludur (hız sınırı tüm işçiler için ortak olmalı)")
        if self.email_backend != "smtp":
            raise ValueError("EMAIL_BACKEND üretimde smtp olmalıdır")
        for ad, deger in (
            ("SMTP_HOST", self.smtp_host),
            ("SMTP_USER", self.smtp_user),
            ("SMTP_PASSWORD", self.smtp_password),
            ("SMTP_FROM", self.smtp_from),
        ):
            if YER_TUTUCU_IZI in deger.lower():
                raise ValueError(f"{ad} yer tutucu içeriyor; üretimde gerçek değer verin")
        return self

    @model_validator(mode="after")
    def _check_email(self) -> "Settings":
        if self.email_backend == "console" and self.app_env != "development":
            raise ValueError("EMAIL_BACKEND=console is only allowed when APP_ENV=development")
        if self.email_backend == "smtp" and not (self.smtp_host and self.smtp_from):
            raise ValueError("EMAIL_BACKEND=smtp requires SMTP_HOST and SMTP_FROM")
        return self

    @field_validator("totp_enc_key")
    @classmethod
    def _check_totp_key(cls, value: str | None) -> str | None:
        if not value:
            return None
        if len(value.strip()) < MIN_SECRET_LENGTH:
            raise ValueError(f"TOTP_ENC_KEY must be at least {MIN_SECRET_LENGTH} characters")
        return value.strip()

    @field_validator("trusted_proxies")
    @classmethod
    def _check_trusted_proxies(cls, value: list[str]) -> list[str]:
        temiz = [ag.strip() for ag in value if ag.strip()]
        for ag in temiz:
            try:
                ipaddress.ip_network(ag, strict=False)
            except ValueError as hata:
                raise ValueError(f"TRUSTED_PROXIES geçersiz CIDR içeriyor: {ag}") from hata
        return temiz

    @field_validator("redis_url")
    @classmethod
    def _empty_redis(cls, value: str | None) -> str | None:
        return value or None


@lru_cache
def get_settings() -> Settings:
    return Settings()
