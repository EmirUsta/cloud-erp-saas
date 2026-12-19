from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator

KONU_MIN = 3
KONU_MAX = 150
METIN_MIN = 1
METIN_MAX = 4000
SAYFA_YOLU_MAX = 512
SAYFA_YOLU_DESEN = r"^(/[^\x00]*)?$"


class TalepKategori(str, Enum):
    fatura = "fatura"
    e_belge = "e_belge"
    muhasebe = "muhasebe"
    hesap = "hesap"
    diger = "diger"


class TalepOncelik(str, Enum):
    normal = "normal"
    acil = "acil"


class TalepDurum(str, Enum):
    acik = "acik"
    yanitlandi = "yanitlandi"
    kapali = "kapali"


def _metni_temizle(value: str, minimum: int, maksimum: int, alan: str) -> str:
    temiz = value.strip()
    if "\x00" in temiz:
        raise ValueError(f"{alan} geçersiz karakter içeriyor")
    if not minimum <= len(temiz) <= maksimum:
        raise ValueError(f"{alan} {minimum}-{maksimum} karakter olmalı")
    return temiz


class TalepAc(BaseModel):
    model_config = ConfigDict(extra="forbid")

    konu: str = Field(max_length=KONU_MAX * 2)
    kategori: TalepKategori
    oncelik: TalepOncelik = TalepOncelik.normal
    metin: str = Field(max_length=METIN_MAX * 2)
    sayfa_yolu: str = Field(default="", max_length=SAYFA_YOLU_MAX, pattern=SAYFA_YOLU_DESEN)

    @field_validator("konu")
    @classmethod
    def _konu(cls, value: str) -> str:
        return _metni_temizle(value, KONU_MIN, KONU_MAX, "Konu")

    @field_validator("metin")
    @classmethod
    def _metin(cls, value: str) -> str:
        return _metni_temizle(value, METIN_MIN, METIN_MAX, "Mesaj")


class MesajAc(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metin: str = Field(max_length=METIN_MAX * 2)

    @field_validator("metin")
    @classmethod
    def _metin(cls, value: str) -> str:
        return _metni_temizle(value, METIN_MIN, METIN_MAX, "Mesaj")


class MesajOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    gonderen_tur: str
    metin: str
    zaman: datetime


class TalepOzetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    konu: str
    kategori: str
    oncelik: str
    durum: str
    sayfa_yolu: str
    created_at: datetime
    guncelleme_zamani: datetime


class TalepDetayOut(TalepOzetOut):
    tarayici: str
    mesajlar: list[MesajOut]
