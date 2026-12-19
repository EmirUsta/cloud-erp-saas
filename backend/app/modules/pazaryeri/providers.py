from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field

from app.core.config import get_settings

MOCK_ORTAMLAR = frozenset({"development", "test"})
PAZARYERLERI: tuple[str, ...] = ("trendyol", "hepsiburada", "n11", "amazon_tr", "mock")
MOCK_FIXTURE = Path(__file__).resolve().parent / "mock_siparisler.json"

DURUM_YENI = "yeni"
DURUM_IPTAL = "iptal"
DURUM_IADE = "iade"
DURUMLAR: frozenset[str] = frozenset({DURUM_YENI, DURUM_IPTAL, DURUM_IADE})


class ProviderError(Exception):
    pass


@dataclass(frozen=True)
class SiparisSatiri:
    barkod: str | None
    stok_kodu: str | None
    ad: str
    miktar: Decimal
    birim_fiyat: Decimal
    kdv_orani: int
    komisyon: Decimal = Decimal("0")
    kargo: Decimal = Decimal("0")


@dataclass(frozen=True)
class SiparisMusteri:
    ad: str
    tckn_vkn: str | None = None
    adres: str | None = None


@dataclass(frozen=True)
class NormalSiparis:
    siparis_no: str
    tarih: date
    durum: str
    pazaryeri_durumu: str | None
    musteri: SiparisMusteri
    satirlar: tuple[SiparisSatiri, ...]
    komisyon: Decimal = Decimal("0")
    kargo: Decimal = Decimal("0")
    ham: dict[str, Any] = field(default_factory=dict)


class MarketplaceProvider(Protocol):
    name: str

    async def siparisleri_getir(self, baslangic: date, bitis: date) -> list[NormalSiparis]: ...


class _MockSatir(BaseModel):
    model_config = ConfigDict(extra="forbid")

    barkod: str | None = None
    stok_kodu: str | None = None
    ad: str
    miktar: Decimal = Field(gt=0)
    birim_fiyat: Decimal = Field(ge=0)
    kdv_orani: int
    komisyon: Decimal = Decimal("0")
    kargo: Decimal = Decimal("0")


class _MockMusteri(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ad: str
    tckn_vkn: str | None = None
    adres: str | None = None


class _MockSiparis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    siparis_no: str
    tarih: date
    durum: str
    pazaryeri_durumu: str | None = None
    musteri: _MockMusteri
    satirlar: list[_MockSatir]
    komisyon: Decimal = Decimal("0")
    kargo: Decimal = Decimal("0")


class _MockListe(BaseModel):
    model_config = ConfigDict(extra="forbid")

    siparisler: list[_MockSiparis]


class MockProvider:
    name = "mock"

    def __init__(self, kaynak: Path | None = None) -> None:
        self._kaynak = kaynak or MOCK_FIXTURE

    async def siparisleri_getir(self, baslangic: date, bitis: date) -> list[NormalSiparis]:
        try:
            raw = json.loads(self._kaynak.read_text(encoding="utf-8"))
            liste = _MockListe.model_validate(raw)
        except (OSError, ValueError) as exc:
            raise ProviderError(f"Mock sipariş kaynağı okunamadı: {exc}") from exc
        sonuc: list[NormalSiparis] = []
        for raw_kayit, siparis in zip(raw["siparisler"], liste.siparisler):
            if not baslangic <= siparis.tarih <= bitis:
                continue
            if siparis.durum not in DURUMLAR:
                raise ProviderError(f"Bilinmeyen sipariş durumu: {siparis.durum!r}")
            sonuc.append(
                NormalSiparis(
                    siparis_no=siparis.siparis_no,
                    tarih=siparis.tarih,
                    durum=siparis.durum,
                    pazaryeri_durumu=siparis.pazaryeri_durumu,
                    musteri=SiparisMusteri(
                        ad=siparis.musteri.ad,
                        tckn_vkn=siparis.musteri.tckn_vkn,
                        adres=siparis.musteri.adres,
                    ),
                    satirlar=tuple(
                        SiparisSatiri(
                            barkod=s.barkod,
                            stok_kodu=s.stok_kodu,
                            ad=s.ad,
                            miktar=s.miktar,
                            birim_fiyat=s.birim_fiyat,
                            kdv_orani=s.kdv_orani,
                            komisyon=s.komisyon,
                            kargo=s.kargo,
                        )
                        for s in siparis.satirlar
                    ),
                    komisyon=siparis.komisyon,
                    kargo=siparis.kargo,
                    ham=raw_kayit,
                )
            )
        return sonuc


def get_provider(pazaryeri: str, api_bilgileri: dict[str, str | None]) -> MarketplaceProvider:
    if pazaryeri == "mock":
        if get_settings().app_env not in MOCK_ORTAMLAR:
            raise ProviderError("Mock pazaryeri sağlayıcısı yalnızca development/test ortamında kullanılabilir")
        return MockProvider()
    if pazaryeri in PAZARYERLERI:
        raise ProviderError(f"{pazaryeri} için adapter henüz tanımlı değil")
    raise ProviderError(f"Bilinmeyen pazaryeri: {pazaryeri!r}")
