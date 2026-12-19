from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse

FIRMA_PROFILI_EKSIK_MESAJI = (
    "Firma bilgileriniz eksik. Belge oluşturmak için Ayarlar > Firma Bilgileri sayfasını doldurun."
)
HATA_KODU_BASLIGI = "X-Hata-Kodu"
FIRMA_PROFILI_EKSIK_KODU = "firma_profili_eksik"


class FirmaProfiliEksik(Exception):
    def __init__(self) -> None:
        super().__init__(FIRMA_PROFILI_EKSIK_MESAJI)


async def firma_profili_eksik_hatasi(_: Request, __: FirmaProfiliEksik) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={"detail": FIRMA_PROFILI_EKSIK_MESAJI},
        headers={HATA_KODU_BASLIGI: FIRMA_PROFILI_EKSIK_KODU},
    )
