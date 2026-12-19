from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True)
class OdemeSonucu:
    basarili: bool
    saglayici_ref: str
    hata: str | None = None


class PaymentProvider(Protocol):
    async def tahsil_et(
        self, *, tenant_id: uuid.UUID, tutar: Decimal, para_birimi: str, aciklama: str
    ) -> OdemeSonucu: ...


class MockProvider:
    def __init__(self, basarili: bool = True) -> None:
        self._basarili = basarili

    async def tahsil_et(
        self, *, tenant_id: uuid.UUID, tutar: Decimal, para_birimi: str, aciklama: str
    ) -> OdemeSonucu:
        ref = f"mock_{uuid.uuid4().hex}"
        if self._basarili:
            return OdemeSonucu(basarili=True, saglayici_ref=ref)
        return OdemeSonucu(basarili=False, saglayici_ref=ref, hata="Mock ödeme reddedildi")
