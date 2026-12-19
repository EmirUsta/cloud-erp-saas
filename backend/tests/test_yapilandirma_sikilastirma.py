from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.main import create_app
from app.modules.cari.schemas import CariCreate, CariOut, CariUpdate

GUVENLI: dict[str, object] = {
    "_env_file": None,
    "app_env": "production",
    "jwt_secret": "Gercek-Rastgele-Anahtar-0123456789-abcdefXYZ",
    "totp_enc_key": "Gercek-Totp-Anahtari-0123456789-QWERTYuiop",
    "database_url": "postgresql+asyncpg://erp_sahip:Xq9vL2mR7tN4kP8w@db:5432/erp",
    "database_url_app": "postgresql+asyncpg://app_rw:Hk3pZ8sQ2wE6rT1y@db:5432/erp",
    "app_db_password": "Hk3pZ8sQ2wE6rT1y",
    "database_url_worker": "postgresql+asyncpg://isci_rw:Mz7bN4cV9xL2qW5e@db:5432/erp",
    "isci_db_password": "Mz7bN4cV9xL2qW5e",
    "redis_url": "redis://:parola@redis:6379/0",
    "cerez_secure": True,
    "email_backend": "smtp",
    "smtp_host": "smtp.ornek.com.tr",
    "smtp_user": "postacı",
    "smtp_password": "smtp-parola",
    "smtp_from": "no-reply@ornek.com.tr",
}


def _ayar(**ek: object) -> Settings:
    return Settings(**{**GUVENLI, **ek})


def test_guvenli_uretim_yapilandirmasi_kabul_edilir() -> None:
    assert _ayar().app_env == "production"


@pytest.mark.parametrize(
    "ek",
    [
        {"jwt_secret": "REPLACE_WITH_JWT_SECRET_MIN_32_CHARS"},
        {"jwt_secret": "test-only-secret-0123456789-abcdefghijklmnopqrstuvwxyz"},
        {"totp_enc_key": "REPLACE_WITH_TOTP_ENC_KEY_MIN_32_CHARS"},
        {"database_url": "postgresql+asyncpg://erp:erp@db:5432/erp"},
        {"database_url_app": "postgresql+asyncpg://app_rw:app_rw@db:5432/erp"},
        {"database_url_worker": "postgresql+asyncpg://isci_rw:isci_rw@db:5432/erp"},
        {"app_db_password": "app_rw"},
        {"isci_db_password": "isci_rw"},
        {"redis_url": None},
        {"email_backend": "disabled"},
        {"smtp_host": "REPLACE_WITH_SMTP_HOST"},
        {"cerez_secure": False},
    ],
)
def test_uretimde_yer_tutucu_veya_varsayilan_deger_reddedilir(ek: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        _ayar(**ek)


def test_gelistirmede_yer_tutucu_ve_gevsek_ayarlar_kabul_edilir() -> None:
    ayar = _ayar(
        app_env="development",
        jwt_secret="REPLACE_WITH_JWT_SECRET_MIN_32_CHARS",
        redis_url=None,
        cerez_secure=False,
        email_backend="disabled",
    )
    assert ayar.app_env == "development"


def test_bilinmeyen_app_env_reddedilir() -> None:
    with pytest.raises(ValidationError):
        _ayar(app_env="staging")


def test_gelistirme_rotalari_yalniz_izinli_ortamda_baglanir(monkeypatch: pytest.MonkeyPatch) -> None:
    ayar = get_settings()
    yol = "/api/dev/eposta-dogrula"

    monkeypatch.setattr(ayar, "app_env", "production")
    monkeypatch.setattr(ayar, "allow_dev_routes", True)
    assert yol not in set(create_app().openapi()["paths"])

    monkeypatch.setattr(ayar, "app_env", "test")
    monkeypatch.setattr(ayar, "allow_dev_routes", False)
    assert yol not in set(create_app().openapi()["paths"])

    monkeypatch.setattr(ayar, "allow_dev_routes", True)
    assert yol in set(create_app().openapi()["paths"])


def test_uretimde_api_dokumani_kapali(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "app_env", "production")
    uygulama = create_app()
    assert uygulama.docs_url is None
    assert uygulama.redoc_url is None
    assert uygulama.openapi_url is None


def test_cari_eposta_yazmada_tek_adres_okumada_gevsek() -> None:
    with pytest.raises(ValidationError):
        CariUpdate(email="a@ornek.com.tr,b@ornek.com.tr")
    with pytest.raises(ValidationError):
        CariCreate(unvan="Test", tip="musteri", email="a@ornek.com.tr b@ornek.com.tr")
    assert CariUpdate(email="  ").email is None
    assert CariCreate(unvan="Test", tip="musteri", email="").email is None
    assert CariCreate(unvan="Test", tip="musteri", email="Satis@Ornek.com.tr").email == "Satis@ornek.com.tr"
    eski = CariOut(
        id=uuid.uuid4(),
        tenant_id=uuid.uuid4(),
        created_at=datetime.now(timezone.utc),
        unvan="Eski Kayıt",
        tip="musteri",
        email="a@ornek.com.tr,b@ornek.com.tr",
    )
    assert eski.email == "a@ornek.com.tr,b@ornek.com.tr"
