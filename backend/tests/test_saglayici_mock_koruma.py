from __future__ import annotations

import pytest

from app.core.config import get_settings
from app.modules.efatura import providers as efatura
from app.modules.pazaryeri import providers as pazaryeri


@pytest.mark.parametrize("ortam", ["production", "staging"])
def test_efatura_mock_uretimde_reddedilir(monkeypatch, ortam: str) -> None:
    monkeypatch.setattr(get_settings(), "app_env", ortam)
    with pytest.raises(efatura.ProviderError):
        efatura.get_provider("mock")


@pytest.mark.parametrize("ortam", ["development", "test"])
def test_efatura_mock_gelistirmede_calisir(monkeypatch, ortam: str) -> None:
    monkeypatch.setattr(get_settings(), "app_env", ortam)
    assert isinstance(efatura.get_provider("mock"), efatura.MockProvider)


def test_efatura_mock_varsayilan_saglayici_uretimde_reddedilir(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "app_env", "production")
    monkeypatch.setattr(get_settings(), "efatura_provider", "mock")
    with pytest.raises(efatura.ProviderError):
        efatura.get_provider()


@pytest.mark.parametrize("ortam", ["production", "staging"])
def test_pazaryeri_mock_uretimde_reddedilir(monkeypatch, ortam: str) -> None:
    monkeypatch.setattr(get_settings(), "app_env", ortam)
    with pytest.raises(pazaryeri.ProviderError):
        pazaryeri.get_provider("mock", {})


@pytest.mark.parametrize("ortam", ["development", "test"])
def test_pazaryeri_mock_gelistirmede_calisir(monkeypatch, ortam: str) -> None:
    monkeypatch.setattr(get_settings(), "app_env", ortam)
    assert isinstance(pazaryeri.get_provider("mock", {}), pazaryeri.MockProvider)
