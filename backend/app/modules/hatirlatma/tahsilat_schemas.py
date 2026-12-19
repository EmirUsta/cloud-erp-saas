from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

Kanal = Literal["eposta", "whatsapp"]


class VadeliFatura(BaseModel):
    fatura_id: uuid.UUID
    no: str | None
    vade: date
    gecikme_gun: int
    kalan: Decimal


class VadesiGecenCari(BaseModel):
    cari_id: uuid.UUID
    unvan: str
    telefon: str | None
    email: str | None
    toplam_gecikmis: Decimal
    en_uzun_gecikme_gun: int
    fatura_sayisi: int
    faturalar: list[VadeliFatura]


class VadesiGecenListe(BaseModel):
    bugun: date
    toplam: int
    limit: int
    offset: int
    ogeler: list[VadesiGecenCari]


class HatirlatmaOnizleme(BaseModel):
    konu: str
    metin: str
    whatsapp_url: str | None


class GonderIstek(BaseModel):
    kanal: Kanal


class HatirlatmaKaydi(BaseModel):
    id: uuid.UUID
    cari_id: uuid.UUID
    kanal: Kanal
    tutar: Decimal
    gonderim_zamani: datetime
