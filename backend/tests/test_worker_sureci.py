from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any

from httpx import AsyncClient
from sqlalchemy import text

from app.core.db import get_sessionmaker, set_tenant
from app.core.security import decode_token
from tests.test_efatura import _setup

BACKEND_DIR = Path(__file__).resolve().parent.parent
APP_DIR = BACKEND_DIR / "app"
BEKLENEN_TABLOLAR = frozenset({"tenants", "efatura_gonderimleri", "fatura_gonderimleri"})
BEKLENEN_ISLER_TIPLERI = frozenset({"eposta_gonder", "efatura_gonder"})
ISLEYICI_DESENI = re.compile(r'@isleyici\("([^"]+)"\)')

_SUREC_KONTROL = """
import json
import app.worker
from app.core.kuyruk import ISLEYICILER
from app.core.models import Base
print(json.dumps({"tablolar": sorted(Base.metadata.tables), "isleyiciler": sorted(ISLEYICILER)}))
"""

_SUREC_TUR = """
import asyncio
import json
import app.worker
from app.core.kuyruk import bir_tur_calistir, dispose_isci_engine


async def _main() -> None:
    try:
        islenen = await bir_tur_calistir(limit=100)
    finally:
        await dispose_isci_engine()
    print(json.dumps({"islenen": islenen}))


asyncio.run(_main())
"""


def _alt_surec(kod: str) -> dict[str, Any]:
    sonuc = subprocess.run(
        [sys.executable, "-c", kod],
        cwd=BACKEND_DIR,
        env=os.environ.copy(),
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    assert sonuc.returncode == 0, sonuc.stderr
    return json.loads(sonuc.stdout.strip().splitlines()[-1])


def _kodda_kayitli_isleyici_tipleri() -> frozenset[str]:
    tipler: set[str] = set()
    for dosya in APP_DIR.rglob("*.py"):
        tipler.update(ISLEYICI_DESENI.findall(dosya.read_text(encoding="utf-8")))
    return frozenset(tipler)


async def _is_durumu(tid: uuid.UUID, gonderim_id: str) -> str:
    async with get_sessionmaker()() as session:
        async with session.begin():
            await set_tenant(session, tid)
            return str(
                (
                    await session.execute(
                        text(
                            "SELECT durum FROM isler WHERE tip = 'efatura_gonder' "
                            "AND veri->>'gonderim_id' = :g"
                        ),
                        {"g": gonderim_id},
                    )
                ).scalar_one()
            )


def test_worker_surecinde_modeller_ve_isleyiciler_yuklu() -> None:
    veri = _alt_surec(_SUREC_KONTROL)
    assert BEKLENEN_TABLOLAR <= set(veri["tablolar"])
    assert BEKLENEN_ISLER_TIPLERI <= set(veri["isleyiciler"])
    assert set(veri["isleyiciler"]) == _kodda_kayitli_isleyici_tipleri()


async def test_worker_surecinde_efatura_isi_tamam(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("wrk-efatura")
    tid = uuid.UUID(decode_token(t["tokens"]["access_token"], "access")["tenant_id"])
    h = t["headers"]
    fid = await _setup(client, t)
    r = await client.post(f"/api/efatura/fatura/{fid}/gonder", headers=h)
    assert r.status_code == 201, r.text
    gonderim_id = r.json()["id"]
    assert await _is_durumu(tid, gonderim_id) == "bekliyor"

    tur = _alt_surec(_SUREC_TUR)
    assert tur["islenen"] >= 1

    assert await _is_durumu(tid, gonderim_id) == "tamam"
    r = await client.get(f"/api/efatura/fatura/{fid}/gonderimler", headers=h)
    assert [x["durum"] for x in r.json()] == ["gonderildi"]
