from __future__ import annotations

import asyncio
import contextlib
import logging
import signal

from app.core.kuyruk import bir_tur_calistir, dispose_isci_engine
from app.core.modeller import tum_isleyicileri_yukle, tum_modelleri_yukle

logger = logging.getLogger("app.worker")

BEKLEME_SN = 2

tum_modelleri_yukle()
tum_isleyicileri_yukle()


async def dongu(stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            islenen = await bir_tur_calistir()
        except Exception:
            logger.exception("iş turu başarısız")
            islenen = 0
        if islenen == 0:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=BEKLEME_SN)


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sinyal in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sinyal, stop.set)
    logger.info("iş işçisi başladı")
    try:
        await dongu(stop)
    finally:
        await dispose_isci_engine()
    logger.info("iş işçisi durdu")


if __name__ == "__main__":
    asyncio.run(main())
