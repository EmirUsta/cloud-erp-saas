from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

Onem = Literal["yuksek", "orta", "bilgi"]


class HatirlatmaOge(BaseModel):
    anahtar: str
    tur: str
    onem: Onem
    baslik: str
    aciklama: str
    tutar: Decimal | None
    tarih: date
    baglanti: str


class HatirlatmaListe(BaseModel):
    bugun: date
    gun: int
    toplam: int
    ogeler: list[HatirlatmaOge]


class ErteleIstek(BaseModel):
    anahtar: str = Field(min_length=1, max_length=160)
    gun: int = Field(ge=1, le=90)


class AnahtarIstek(BaseModel):
    anahtar: str = Field(min_length=1, max_length=160)


class TercihSonuc(BaseModel):
    anahtar: str
    gizle: bool
    ertele_bitis: date | None
