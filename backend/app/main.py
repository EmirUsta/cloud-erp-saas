from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import dispose_engine, get_engine
from app.core.hatalar import HATA_KODU_BASLIGI, FirmaProfiliEksik, firma_profili_eksik_hatasi
from app.core.ratelimit import _get_redis
from app.modules.abonelik.router import router as abonelik_router
from app.modules.banka.router import router as banka_router
from app.modules.beyan.router import router as beyan_router
from app.modules.cari.router import router as cari_router
from app.modules.cari_hareket.router import router as cari_hareket_router
from app.modules.cek.router import router as cek_router
from app.modules.denetim.middleware import DenetimMiddleware
from app.modules.denetim.router import router as denetim_router
from app.modules.destek.router import router as destek_router
from app.modules.disa_aktar.router import router as disa_aktar_router
from app.modules.doviz.router import router as doviz_router
from app.modules.efatura.router import router as efatura_router
from app.modules.fatura.router import router as fatura_router
from app.modules.fatura_belge.router import router as fatura_belge_router
from app.modules.gelen_fatura.router import router as gelen_fatura_router
from app.modules.goc.router import router as goc_router
from app.modules.hatirlatma.router import router as hatirlatma_router
from app.modules.hesap.router import router as hesap_router
from app.modules.identity.kullanici_router import router as kullanici_router
from app.modules.identity.router import dev_router as identity_dev_router
from app.modules.identity.router import router as identity_router
from app.modules.irsaliye.router import router as irsaliye_router
from app.modules.kasa.router import router as kasa_router
from app.modules.kvkk.router import router as kvkk_router
from app.modules.muhasebe.oto_router import router as muhasebe_oto_router
from app.modules.muhasebe.rapor_router import router as muhasebe_rapor_router
from app.modules.muhasebe.router import router as muhasebe_router
from app.modules.musavir.router import firma_router as musavir_davet_router
from app.modules.musavir.router import router as musavir_router
from app.modules.panel.router import router as panel_router
from app.modules.pazaryeri.router import router as pazaryeri_router
from app.modules.perakende.router import router as perakende_router
from app.modules.rapor.router import router as rapor_router
from app.modules.stok.router import router as stok_router
from app.modules.teklif.router import router as teklif_router


HEALTH_ZAMAN_ASIMI = 2.0
HEALTH_ONBELLEK_SURESI = 5.0

_saglik_onbellek: tuple[float, dict[str, str]] | None = None
_saglik_kilidi = asyncio.Lock()


async def _db_saglikli() -> bool:
    try:
        async with asyncio.timeout(HEALTH_ZAMAN_ASIMI):
            async with get_engine().connect() as baglanti:
                await baglanti.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


async def _saglik_durumu() -> dict[str, str]:
    global _saglik_onbellek
    async with _saglik_kilidi:
        simdi = time.monotonic()
        if _saglik_onbellek is not None and simdi - _saglik_onbellek[0] < HEALTH_ONBELLEK_SURESI:
            return _saglik_onbellek[1]
        sonuc = {
            "db": "ok" if await _db_saglikli() else "hata",
            "redis": await _redis_durumu(),
        }
        _saglik_onbellek = (time.monotonic(), sonuc)
        return sonuc


def _tum_saglikli(sonuc: dict[str, str]) -> bool:
    return sonuc["db"] == "ok" and sonuc["redis"] in ("ok", "yok")


async def _redis_durumu() -> str:
    if not get_settings().redis_url:
        return "yok"
    try:
        async with asyncio.timeout(HEALTH_ZAMAN_ASIMI):
            istemci = _get_redis()
            if istemci is None:
                return "yok"
            await istemci.ping()
        return "ok"
    except Exception:
        return "hata"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await dispose_engine()


async def _dogrulama_hatasi(_: Request, exc: RequestValidationError) -> JSONResponse:
    hatalar = [
        {k: v for k, v in hata.items() if k not in ("input", "ctx", "url")} for hata in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(hatalar)})


def _dev_rotalari_acik() -> bool:
    ayar = get_settings()
    return ayar.app_env == "development" or (ayar.app_env == "test" and ayar.allow_dev_routes)


def create_app() -> FastAPI:
    ayar = get_settings()
    uretim = ayar.app_env == "production"
    app = FastAPI(
        title=ayar.urun_adi,
        lifespan=lifespan,
        docs_url=None if uretim else "/docs",
        redoc_url=None if uretim else "/redoc",
        openapi_url=None if uretim else "/openapi.json",
    )
    app.add_exception_handler(RequestValidationError, _dogrulama_hatasi)
    app.add_exception_handler(FirmaProfiliEksik, firma_profili_eksik_hatasi)
    app.add_middleware(DenetimMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[HATA_KODU_BASLIGI],
        allow_credentials=True,
    )
    app.include_router(identity_router)
    if _dev_rotalari_acik():
        app.include_router(identity_dev_router)
    app.include_router(kullanici_router)
    app.include_router(musavir_davet_router)
    app.include_router(musavir_router)
    app.include_router(cari_router)
    app.include_router(cari_hareket_router)
    app.include_router(stok_router)
    app.include_router(kasa_router)
    app.include_router(fatura_router)
    app.include_router(fatura_belge_router)
    app.include_router(gelen_fatura_router)
    app.include_router(irsaliye_router)
    app.include_router(rapor_router)
    app.include_router(beyan_router)
    app.include_router(banka_router)
    app.include_router(efatura_router)
    app.include_router(goc_router)
    app.include_router(muhasebe_router)
    app.include_router(muhasebe_oto_router)
    app.include_router(muhasebe_rapor_router)
    app.include_router(cek_router)
    app.include_router(doviz_router)
    app.include_router(panel_router)
    app.include_router(hatirlatma_router)
    app.include_router(disa_aktar_router)
    app.include_router(hesap_router)
    app.include_router(denetim_router)
    app.include_router(abonelik_router)
    app.include_router(destek_router)
    app.include_router(pazaryeri_router)
    app.include_router(kvkk_router)
    app.include_router(perakende_router)
    app.include_router(teklif_router)

    @app.get("/health")
    async def health() -> JSONResponse:
        tum_saglikli = _tum_saglikli(await _saglik_durumu())
        return JSONResponse(
            status_code=200 if tum_saglikli else 503,
            content={"status": "ok" if tum_saglikli else "hata"},
        )

    @app.get("/health/detay")
    async def health_detay() -> JSONResponse:
        sonuc = await _saglik_durumu()
        tum_saglikli = _tum_saglikli(sonuc)
        return JSONResponse(
            status_code=200 if tum_saglikli else 503,
            content={"status": "ok" if tum_saglikli else "hata", **sonuc},
        )

    return app


app = create_app()
