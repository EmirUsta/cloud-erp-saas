from __future__ import annotations

import tempfile
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from typing import IO

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import yalniz_roller
from app.core.deps import Principal, get_principal, get_tenant_session
from app.core.roller import YONETICI
from app.core.ratelimit import enforce
from app.modules.disa_aktar import service
from app.modules.disa_aktar.service import OKUMA_PARCASI, SPOOL_ESIGI

router = APIRouter(prefix="/api/disa-aktar", tags=["disa-aktar"])

DAKIKA_BASINA_LIMIT = 2
TR_SAATI = timezone(timedelta(hours=3), "TRT")


def _parcalar(dosya: IO[bytes]) -> Iterator[bytes]:
    try:
        while parca := dosya.read(OKUMA_PARCASI):
            yield parca
    finally:
        dosya.close()


@router.get("/tam", dependencies=[yalniz_roller(YONETICI)])
async def tam_disa_aktar(
    request: Request,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> StreamingResponse:
    await enforce(request, "disa_aktar", DAKIKA_BASINA_LIMIT, str(principal.tenant_id))
    tampon: IO[bytes] = tempfile.SpooledTemporaryFile(max_size=SPOOL_ESIGI)
    try:
        await service.zip_olustur(session, principal.tenant_id, tampon)
    except BaseException:
        tampon.close()
        raise
    dosya_adi = f"turkiye-erp-veri-{datetime.now(TR_SAATI).strftime('%Y%m%d-%H%M%S')}.zip"
    return StreamingResponse(
        _parcalar(tampon),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{dosya_adi}"'},
    )
