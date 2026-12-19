from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict


class DenetimSatir(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    zaman: datetime
    kullanici_id: uuid.UUID | None
    musavir_id: uuid.UUID | None
    kimlik_turu: str
    olay: str
    ip: str
    user_agent: str
    yontem: str
    yol: str
    durum_kodu: int
    sure_ms: int
    istek_id: uuid.UUID
    zaman_metin: str = ""


class DenetimListe(BaseModel):
    items: list[DenetimSatir]
    toplam: int
    sayfa: int
    boyut: int


class DenetimFiltre(BaseModel):
    baslangic: date | None = None
    bitis: date | None = None
    kullanici_id: uuid.UUID | None = None
    yol: str | None = None
    olay: str | None = None
    yalnizca_hatalar: bool = False


class MusavirDenetimSatir(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    zaman: datetime
    olay: str
    ip: str
    user_agent: str
    yontem: str
    yol: str
    durum_kodu: int
    istek_id: uuid.UUID
    zaman_metin: str = ""


class MusavirDenetimListe(BaseModel):
    items: list[MusavirDenetimSatir]
    toplam: int
    sayfa: int
    boyut: int
