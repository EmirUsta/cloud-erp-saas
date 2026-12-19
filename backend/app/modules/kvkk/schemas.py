from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class CariOzet(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    unvan: str
    tip: str
    vergi_no: str | None
    telefon: str | None
    email: str | None
    adres: str | None
    il: str | None
    ilce: str | None
    posta_kodu: str | None
    vergi_dairesi: str | None
    created_at: datetime


class FaturaOzet(BaseModel):
    id: uuid.UUID
    no: str | None
    tip: str
    durum: str
    tarih: date
    cari_id: uuid.UUID
    para_birimi: str
    genel_toplam: Decimal


class IrsaliyeOzet(BaseModel):
    id: uuid.UUID
    no: str | None
    tip: str
    durum: str
    tarih: date
    cari_id: uuid.UUID
    teslimat_adres: str | None
    teslimat_il: str | None
    teslimat_ilce: str | None


class PazaryeriSiparisOzet(BaseModel):
    id: uuid.UUID
    pazaryeri: str
    siparis_no: str
    siparis_tarihi: date
    durum: str
    cari_id: uuid.UUID | None
    musteri_ad: str
    musteri_tckn_vkn: str | None
    musteri_adres: str | None
    toplam_kdv_dahil: Decimal
    ham: dict[str, Any]


class KisiOzet(BaseModel):
    cari: int
    fatura: int
    irsaliye: int
    pazaryeri_siparisi: int


class KisiSorguOut(BaseModel):
    sorgu_turu: str
    sorgu_degeri_maske: str
    uretilme: datetime
    ozet: KisiOzet
    cariler: list[CariOzet]
    faturalar: list[FaturaOzet]
    irsaliyeler: list[IrsaliyeOzet]
    pazaryeri_siparisleri: list[PazaryeriSiparisOzet]


class AnonimlestirIstek(BaseModel):
    parola: str = Field(min_length=1, max_length=255)


class KorunanAlan(BaseModel):
    alan: str
    neden: str


class AnonimlestirOut(BaseModel):
    cari_id: uuid.UUID
    etiket: str
    degisen_alanlar: list[str]
    korunan_alanlar: list[KorunanAlan]
    etkilenen_siparis_sayisi: int
    uyari: str


class KvkkIslemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    kullanici_id: uuid.UUID
    islem: str
    cari_id: uuid.UUID
    etiket: str
    degisen_alanlar: list[str]
    korunan_alanlar: list[KorunanAlan]
    siparis_idleri: list[uuid.UUID]


class AydinlatmaIstek(BaseModel):
    metin: str = Field(min_length=10, max_length=20000)


class AydinlatmaOut(BaseModel):
    metin: str
    varsayilan: bool
    guncelleme_zamani: datetime | None


class EnvanterSatir(BaseModel):
    kategori: str
    veri: list[str]
    modul: str
    anonimlestirme: str
