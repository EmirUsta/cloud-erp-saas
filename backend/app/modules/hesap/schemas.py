from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class IptalIstek(BaseModel):
    parola: str = Field(min_length=1, max_length=256)
    gerekce: str | None = Field(default=None, max_length=500)


class HesapDurumOut(BaseModel):
    iptal: bool
    iptal_tarihi: datetime | None
    silinme_planlanan: datetime | None
