from __future__ import annotations

from collections.abc import Iterator
from types import SimpleNamespace

import pytest
from httpx import AsyncClient
from sqlalchemy.exc import OperationalError

import app.main as main


@pytest.fixture(autouse=True)
def _onbellek_temiz() -> Iterator[None]:
    main._saglik_onbellek = None
    yield
    main._saglik_onbellek = None


async def test_health_ok(client: AsyncClient) -> None:
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


async def test_health_detay_ok(client: AsyncClient) -> None:
    resp = await client.get("/health/detay")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "db": "ok", "redis": "yok"}


async def test_health_db_hatasi_503(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    class _KirikEngine:
        def connect(self):
            raise OperationalError("SELECT 1", {}, Exception("gizli ayrinti"))

    monkeypatch.setattr("app.main.get_engine", lambda: _KirikEngine())
    resp = await client.get("/health")
    assert resp.status_code == 503
    assert resp.json() == {"status": "hata"}
    assert "gizli" not in resp.text

    detay = await client.get("/health/detay")
    assert detay.status_code == 503
    assert detay.json() == {"status": "hata", "db": "hata", "redis": "yok"}
    assert "gizli" not in detay.text


async def test_health_redis_hatasi_503(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    class _KirikRedis:
        async def ping(self) -> None:
            raise ConnectionError("redis kapali")

    monkeypatch.setattr("app.main.get_settings", lambda: SimpleNamespace(redis_url="redis://127.0.0.1:1"))
    monkeypatch.setattr("app.main._get_redis", lambda: _KirikRedis())
    resp = await client.get("/health")
    assert resp.status_code == 503
    assert resp.json() == {"status": "hata"}

    detay = await client.get("/health/detay")
    assert detay.status_code == 503
    assert detay.json() == {"status": "hata", "db": "ok", "redis": "hata"}


async def test_health_sonuc_5_sn_onbellekte(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sayac = {"n": 0}

    async def _db_sayar() -> bool:
        sayac["n"] += 1
        return True

    monkeypatch.setattr("app.main._db_saglikli", _db_sayar)
    assert (await client.get("/health")).status_code == 200
    assert (await client.get("/health/detay")).status_code == 200
    assert sayac["n"] == 1

    main._saglik_onbellek = (main.time.monotonic() - 10, {"db": "ok", "redis": "yok"})
    assert (await client.get("/health")).status_code == 200
    assert sayac["n"] == 2
