from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Protocol

from app.core.config import get_settings

MOCK_ORTAMLAR = frozenset({"development", "test"})


class ProviderError(Exception):
    def __init__(self, mesaj: str, *, yeniden_denenebilir: bool = False) -> None:
        super().__init__(mesaj)
        self.yeniden_denenebilir = yeniden_denenebilir


@dataclass(frozen=True)
class GonderimSonuc:
    durum: str
    saglayici_ref: str | None
    mesaj: str | None = None


class EfaturaProvider(Protocol):
    name: str

    async def gonder(self, xml_bytes: bytes, fatura_no: str, ettn: str) -> GonderimSonuc: ...

    async def durum_sorgula(self, saglayici_ref: str) -> GonderimSonuc: ...


class MockProvider:
    name = "mock"

    async def gonder(self, xml_bytes: bytes, fatura_no: str, ettn: str) -> GonderimSonuc:
        digest = hashlib.sha256(xml_bytes + ettn.encode()).hexdigest()[:16]
        return GonderimSonuc("gonderildi", f"MOCK-{digest}", f"{fatura_no} kuyruğa alındı")

    async def durum_sorgula(self, saglayici_ref: str) -> GonderimSonuc:
        if saglayici_ref.startswith("MOCK-"):
            return GonderimSonuc("kabul", saglayici_ref, "Mock sağlayıcı kabul etti")
        return GonderimSonuc("bulunamadi", None, "Mock sağlayıcıda gönderim bulunamadı")


def _kayit() -> dict[str, type]:
    from app.modules.efatura.nilvera import NilveraProvider

    return {"mock": MockProvider, "nilvera": NilveraProvider}


def get_provider(name: str | None = None, api_anahtar: str | None = None) -> EfaturaProvider:
    key = (name or get_settings().efatura_provider).strip().lower()
    cls = _kayit().get(key)
    if cls is None:
        raise ProviderError(f"Bilinmeyen e-Fatura sağlayıcısı: {key!r}")
    if cls is MockProvider:
        if get_settings().app_env not in MOCK_ORTAMLAR:
            raise ProviderError("Mock e-Fatura sağlayıcısı yalnızca development/test ortamında kullanılabilir")
        return MockProvider()
    if not api_anahtar:
        raise ProviderError(f"{key} e-Fatura sağlayıcısı için API anahtarı tanımlı değil")
    return cls(api_anahtar)
