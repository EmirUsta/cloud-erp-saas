from __future__ import annotations

import asyncio
import os
import signal
import subprocess
import sys
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, insert, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.db import get_sessionmaker, set_tenant
from app.core.kuyruk import (
    ISLER,
    ISLEYICILER,
    SON_HATA_ISLEYICILERI,
    STALE_HATA,
    bir_tur_calistir,
    is_ekle,
)
from app.core.security import decode_token
from tests.test_fatura_belge import _cari, _fatura, _profil, sender

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _tenant_id(t: dict[str, Any]) -> uuid.UUID:
    return uuid.UUID(decode_token(t["tokens"]["access_token"], "access")["tenant_id"])


async def _is_kuyruga_al(tid: uuid.UUID, tip: str, veri: dict[str, Any], gecikme_sn: int = 0) -> uuid.UUID:
    async with get_sessionmaker()() as session:
        async with session.begin():
            await set_tenant(session, tid)
            return await is_ekle(session, tip, veri, tenant_id=tid, gecikme_sn=gecikme_sn)


async def _is_sayisi(tid: uuid.UUID | None, is_id: uuid.UUID) -> int:
    async with get_sessionmaker()() as session:
        async with session.begin():
            if tid is not None:
                await set_tenant(session, tid)
            return int(
                (await session.execute(text("SELECT count(*) FROM isler WHERE id = :id"), {"id": is_id})).scalar_one()
            )


async def _erp_calistir(sql: str, params: dict[str, Any]) -> None:
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(text(sql), params)
    finally:
        await engine.dispose()


async def _erp_satir(is_id: uuid.UUID) -> dict[str, Any]:
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        async with engine.connect() as conn:
            satir = (
                (
                    await conn.execute(
                        text("SELECT durum, deneme, son_hata, calisma_zamani FROM isler WHERE id = :id"),
                        {"id": is_id},
                    )
                )
                .mappings()
                .one()
            )
            return dict(satir)
    finally:
        await engine.dispose()


async def _isleri_bosalt() -> None:
    while await bir_tur_calistir(limit=100):
        pass


async def test_commit_olmayan_istekte_is_yok(make_tenant) -> None:
    t = await make_tenant("kuy-rb")
    tid = _tenant_id(t)
    is_id: uuid.UUID | None = None
    with pytest.raises(RuntimeError, match="istek başarısız"):
        async with get_sessionmaker()() as session:
            async with session.begin():
                await set_tenant(session, tid)
                is_id = await is_ekle(session, "test_rollback", {"a": 1}, tenant_id=tid)
                raise RuntimeError("istek başarısız")
    assert is_id is not None
    assert await _is_sayisi(tid, is_id) == 0


async def test_isler_kiraci_izolasyonu(make_tenant, monkeypatch) -> None:
    async def bos(veri: dict[str, Any], session: Any) -> None:
        return None

    monkeypatch.setitem(ISLEYICILER, "test_izole", bos)
    a = _tenant_id(await make_tenant("kuy-a"))
    b = _tenant_id(await make_tenant("kuy-b"))
    is_id = await _is_kuyruga_al(a, "test_izole", {"x": 1})
    assert await _is_sayisi(a, is_id) == 1
    assert await _is_sayisi(b, is_id) == 0
    await _isleri_bosalt()


async def test_app_rw_is_al_ve_is_bitir_cagiramaz() -> None:
    async with get_sessionmaker()() as session:
        async with session.begin():
            with pytest.raises(DBAPIError, match="permission denied"):
                await session.execute(text("SELECT is_al(1)"))
    async with get_sessionmaker()() as session:
        async with session.begin():
            with pytest.raises(DBAPIError, match="permission denied"):
                await session.execute(
                    text("SELECT is_bitir('00000000-0000-0000-0000-000000000000'::uuid, 'tamam', NULL)")
                )


async def test_app_rw_kiracisiz_is_ekleyemez() -> None:
    async with get_sessionmaker()() as session:
        async with session.begin():
            await session.execute(text("SELECT set_config('app.sistem_is', 'evet', true)"))
            with pytest.raises(DBAPIError, match="row-level security"):
                await session.execute(
                    insert(ISLER).values(
                        id=uuid.uuid4(),
                        tenant_id=None,
                        tip="test_sistem",
                        veri={},
                        durum="bekliyor",
                        deneme=0,
                        en_cok_deneme=5,
                        calisma_zamani=func.now(),
                        son_hata=None,
                        olusturma=func.now(),
                        guncelleme=func.now(),
                    )
                )


async def test_isleyici_isci_rw_olarak_calisir(make_tenant, monkeypatch) -> None:
    await _isleri_bosalt()
    tid = _tenant_id(await make_tenant("kuy-rol"))
    roller: list[str] = []

    async def rol(veri: dict[str, Any], session: Any) -> None:
        roller.append(str((await session.execute(text("SELECT current_user"))).scalar_one()))

    monkeypatch.setitem(ISLEYICILER, "test_rol", rol)
    is_id = await _is_kuyruga_al(tid, "test_rol", {})
    assert await bir_tur_calistir(limit=100) >= 1
    assert roller == ["isci_rw"]
    assert (await _erp_satir(is_id))["durum"] == "tamam"


async def test_eszamanli_turlar_her_isi_tam_bir_kez_isler(make_tenant, monkeypatch) -> None:
    await _isleri_bosalt()
    tid = _tenant_id(await make_tenant("kuy-esz"))
    islenenler: list[int] = []

    async def sayac(veri: dict[str, Any], session: Any) -> None:
        await asyncio.sleep(0.05)
        islenenler.append(veri["n"])

    monkeypatch.setitem(ISLEYICILER, "test_esz", sayac)
    ids = [await _is_kuyruga_al(tid, "test_esz", {"n": n}) for n in range(5)]

    toplamlar = await asyncio.gather(bir_tur_calistir(limit=10), bir_tur_calistir(limit=10))

    assert sum(toplamlar) == 5
    assert sorted(islenenler) == [0, 1, 2, 3, 4]
    for is_id in ids:
        assert (await _erp_satir(is_id))["durum"] == "tamam"


async def test_hata_veren_is_bes_denemeden_sonra_hata(make_tenant, monkeypatch) -> None:
    await _isleri_bosalt()
    tid = _tenant_id(await make_tenant("kuy-hata"))
    cagrilar: list[int] = []
    son_hatalar: list[str] = []

    async def patlayan(veri: dict[str, Any], session: Any) -> None:
        cagrilar.append(1)
        raise ValueError("boom")

    async def son(veri: dict[str, Any], session: Any, hata: str) -> None:
        son_hatalar.append(hata)

    monkeypatch.setitem(ISLEYICILER, "test_patlayan", patlayan)
    monkeypatch.setitem(SON_HATA_ISLEYICILERI, "test_patlayan", son)
    is_id = await _is_kuyruga_al(tid, "test_patlayan", {})

    for deneme in range(1, 6):
        await _erp_calistir(
            "UPDATE isler SET calisma_zamani = now() WHERE id = :id AND durum = 'bekliyor'", {"id": is_id}
        )
        assert await bir_tur_calistir(limit=100) >= 1
        satir = await _erp_satir(is_id)
        assert satir["deneme"] == deneme
        if deneme < 5:
            assert satir["durum"] == "bekliyor"
            assert satir["son_hata"] == "boom"
            assert satir["calisma_zamani"] > datetime.now(UTC) + timedelta(seconds=20)
            assert son_hatalar == []
        else:
            assert satir["durum"] == "hata"
            assert satir["son_hata"] == "boom"

    assert len(cagrilar) == 5
    assert son_hatalar == ["boom"]


async def test_takilan_is_son_denemede_hata_olur(make_tenant, monkeypatch) -> None:
    await _isleri_bosalt()
    tid = _tenant_id(await make_tenant("kuy-takili"))
    cagrilar: list[int] = []
    son_hatalar: list[str] = []

    async def bos(veri: dict[str, Any], session: Any) -> None:
        cagrilar.append(1)

    async def son(veri: dict[str, Any], session: Any, hata: str) -> None:
        son_hatalar.append(hata)

    monkeypatch.setitem(ISLEYICILER, "test_takili", bos)
    monkeypatch.setitem(SON_HATA_ISLEYICILERI, "test_takili", son)
    is_id = await _is_kuyruga_al(tid, "test_takili", {})
    await _erp_calistir(
        "UPDATE isler SET durum = 'calisiyor', deneme = 4, guncelleme = now() - interval '1 hour' WHERE id = :id",
        {"id": is_id},
    )

    await bir_tur_calistir(limit=100)

    satir = await _erp_satir(is_id)
    assert satir["durum"] == "hata"
    assert satir["deneme"] == 5
    assert satir["son_hata"] == STALE_HATA
    assert cagrilar == []
    assert son_hatalar == [STALE_HATA]


async def test_gecersiz_alici_ilk_denemede_kalici_hata(make_tenant) -> None:
    await _isleri_bosalt()
    tid = _tenant_id(await make_tenant("kuy-gecersiz-alici"))
    is_id = await _is_kuyruga_al(
        tid, "eposta_gonder", {"alici": "a@example.com, b@example.com", "konu": "k", "metin": "m", "ekler": []}
    )

    await bir_tur_calistir(limit=100)

    satir = await _erp_satir(is_id)
    assert satir["durum"] == "hata"
    assert satir["deneme"] == 1
    assert satir["son_hata"] == "Geçersiz alıcı adresi"


async def test_gonder_istekte_smtp_cagrilmaz_tur_ile_cagrilir(
    client: AsyncClient, make_tenant, sender
) -> None:
    await _isleri_bosalt()
    t = await make_tenant("kuy-smtp")
    await _profil(client, t)
    fid = await _fatura(client, t, await _cari(client, t))

    r = await client.post(f"/api/fatura/{fid}/gonder", json={}, headers=t["headers"])
    assert r.status_code == 201, r.text
    assert r.json()["durum"] == "kuyrukta"
    assert sender.calls == []

    await _isleri_bosalt()
    assert len(sender.calls) == 1
    liste = await client.get(f"/api/fatura/{fid}/gonderimler", headers=t["headers"])
    assert liste.json()[0]["durum"] == "gonderildi"


def test_worker_sigterm_ile_temiz_cikar() -> None:
    proc = subprocess.Popen(
        [sys.executable, "-m", "app.worker"],
        cwd=BACKEND_DIR,
        env=dict(os.environ),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        time.sleep(3)
        proc.send_signal(signal.SIGTERM)
        _, err = proc.communicate(timeout=30)
    finally:
        if proc.poll() is None:
            proc.kill()
    assert proc.returncode == 0, err
    assert "iş işçisi durdu" in err
