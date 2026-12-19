from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

PazaryeriAdi = Literal["trendyol", "hepsiburada", "n11", "amazon_tr", "mock"]
SENKRON_MAKS_GUN = 90


class BaglantiCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    pazaryeri: PazaryeriAdi
    ad: str = Field(min_length=1, max_length=120)
    api_anahtar: str | None = Field(default=None, min_length=4, max_length=512)
    api_gizli: SecretStr | None = Field(default=None, min_length=1, max_length=512)


class BaglantiOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    pazaryeri: str
    ad: str
    aktif: bool
    son_senkron: datetime | None
    api_anahtar_maske: str | None
    created_at: datetime


class SenkronIstek(BaseModel):
    baslangic: date | None = None
    bitis: date | None = None

    @model_validator(mode="after")
    def _aralik(self) -> SenkronIstek:
        if self.baslangic and self.bitis:
            if self.bitis < self.baslangic:
                raise ValueError("bitis baslangictan once olamaz")
            if (self.bitis - self.baslangic).days > SENKRON_MAKS_GUN:
                raise ValueError(f"senkron araligi en fazla {SENKRON_MAKS_GUN} gun olabilir")
        return self


class SenkronOut(BaseModel):
    toplam: int
    yeni: int
    guncellenen: int
    iptal_uyari: int


class SiparisSatirOut(BaseModel):
    sira: int
    barkod: str | None
    stok_kodu: str | None
    ad: str
    miktar: Decimal
    birim_fiyat: Decimal
    kdv_orani: int
    komisyon: Decimal
    kargo: Decimal


class SiparisOut(BaseModel):
    id: uuid.UUID
    baglanti_id: uuid.UUID | None
    pazaryeri: str
    siparis_no: str
    siparis_tarihi: date
    pazaryeri_durumu: str | None
    durum: str
    hata_mesaji: str | None
    musteri_ad: str
    musteri_tckn_vkn: str | None
    musteri_adres: str | None
    toplam_kdv_dahil: Decimal
    komisyon_tutari: Decimal
    kargo_tutari: Decimal
    satirlar: list[SiparisSatirOut]
    cari_id: uuid.UUID | None
    fatura_id: uuid.UUID | None
    iptal_uyari: bool


class SiparisDetayOut(SiparisOut):
    ham: dict


class EslemeCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    pazaryeri: PazaryeriAdi
    barkod: str | None = Field(default=None, min_length=1, max_length=64)
    stok_kodu: str | None = Field(default=None, min_length=1, max_length=64)
    urun_id: uuid.UUID

    @model_validator(mode="after")
    def _anahtar(self) -> EslemeCreate:
        if self.barkod is None and self.stok_kodu is None:
            raise ValueError("barkod veya stok_kodu gerekli")
        return self


class EslemeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    pazaryeri: str
    barkod: str | None
    stok_kodu: str | None
    urun_id: uuid.UUID


class FaturalaOut(BaseModel):
    siparis_id: uuid.UUID
    fatura_id: uuid.UUID
    cari_id: uuid.UUID
    matrah: Decimal
    kdv: Decimal
    genel_toplam: Decimal
    komisyon_tutari: Decimal
    kargo_tutari: Decimal
    gider_bilgisi: str
    yuvarlama_farki: Decimal


class TopluFaturalaIstek(BaseModel):
    siparis_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def _essiz(self) -> TopluFaturalaIstek:
        if len(set(self.siparis_ids)) != len(self.siparis_ids):
            raise ValueError("siparis_ids tekrar içeremez")
        return self


class TopluFaturalaSonuc(BaseModel):
    siparis_id: uuid.UUID
    basarili: bool
    fatura_id: uuid.UUID | None = None
    hata: str | None = None


class SaglayiciOut(BaseModel):
    ad: str
    adapter_hazir: bool

