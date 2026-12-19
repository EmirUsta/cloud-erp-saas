from __future__ import annotations

import uuid


class GelenFaturaHata(Exception):
    def __init__(self, status: int, mesaj: str, gelen_fatura_id: uuid.UUID | None = None) -> None:
        super().__init__(mesaj)
        self.status = status
        self.mesaj = mesaj
        self.gelen_fatura_id = gelen_fatura_id
