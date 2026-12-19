from __future__ import annotations

from collections.abc import AsyncIterator
from decimal import Decimal

import pytest_asyncio
from httpx import ASGITransport, AsyncClient


@pytest_asyncio.fixture(scope="session")
async def client(migrated_db: None) -> AsyncIterator[AsyncClient]:
    from app.core.db import dispose_engine
    from app.main import create_app
    from app.modules.cari_hareket.router import router as hareket_router
    from app.modules.kasa.router import router as kasa_router

    app = create_app()
    paths = {getattr(r, "path", "") for r in app.routes}
    if "/api/kasa/tahsilat" not in paths:
        app.include_router(kasa_router)
    if "/api/cari-hareket" not in paths:
        app.include_router(hareket_router)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    await dispose_engine()


async def _setup(client: AsyncClient, t: dict) -> tuple[str, str]:
    cari = await client.post(
        "/api/cari",
        json={"unvan": "Acme", "vergi_no": None, "tip": "musteri"},
        headers=t["headers"],
    )
    hesap = await client.post(
        "/api/kasa/hesaplar", json={"ad": "Ana Kasa", "tip": "kasa"}, headers=t["headers"]
    )
    assert cari.status_code == 201 and hesap.status_code == 201
    assert hesap.json()["para_birimi"] == "TRY"
    return cari.json()["id"], hesap.json()["id"]


async def _bakiyeler(client: AsyncClient, t: dict, cari_id: str, hesap_id: str) -> tuple[Decimal, Decimal]:
    h = await client.get(f"/api/kasa/hesaplar/{hesap_id}/bakiye", headers=t["headers"])
    c = await client.get(f"/api/cari-hareket/bakiye/{cari_id}", headers=t["headers"])
    return Decimal(h.json()["bakiye"]), Decimal(c.json()["bakiye"])


async def test_tahsilat(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari_id, hesap_id = await _setup(client, t)
    r = await client.post(
        "/api/kasa/tahsilat",
        json={"hesap_id": hesap_id, "cari_id": cari_id, "tutar": "150.2500"},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    assert await _bakiyeler(client, t, cari_id, hesap_id) == (Decimal("150.25"), Decimal("-150.25"))
    lst = await client.get("/api/cari-hareket", params={"cari_id": cari_id}, headers=t["headers"])
    assert [(x["tip"], x["kaynak_tip"], x["kaynak_id"]) for x in lst.json()] == [
        ("alacak", "tahsilat", r.json()["id"])
    ]
    hl = await client.get("/api/kasa/hareketler", params={"hesap_id": hesap_id}, headers=t["headers"])
    assert len(hl.json()) == 1


async def test_odeme(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari_id, hesap_id = await _setup(client, t)
    body = {"hesap_id": hesap_id, "cari_id": cari_id}
    await client.post("/api/kasa/tahsilat", json={**body, "tutar": "500"}, headers=t["headers"])
    r = await client.post("/api/kasa/odeme", json={**body, "tutar": "120.10"}, headers=t["headers"])
    assert r.status_code == 201
    assert await _bakiyeler(client, t, cari_id, hesap_id) == (Decimal("379.90"), Decimal("-379.90"))
    lst = await client.get("/api/cari-hareket", params={"cari_id": cari_id}, headers=t["headers"])
    assert sorted(x["tip"] for x in lst.json()) == ["alacak", "borc"]


async def test_odeme_only_increases_cari_bakiye(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari_id, hesap_id = await _setup(client, t)
    await client.post(
        "/api/kasa/odeme", json={"hesap_id": hesap_id, "cari_id": cari_id, "tutar": "40"}, headers=t["headers"]
    )
    assert await _bakiyeler(client, t, cari_id, hesap_id) == (Decimal("-40"), Decimal("40"))


async def test_invalid_tutar_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari_id, hesap_id = await _setup(client, t)
    for path in ("tahsilat", "odeme"):
        for tutar in ("0", "-5"):
            r = await client.post(
                f"/api/kasa/{path}",
                json={"hesap_id": hesap_id, "cari_id": cari_id, "tutar": tutar},
                headers=t["headers"],
            )
            assert r.status_code == 422
    assert await _bakiyeler(client, t, cari_id, hesap_id) == (Decimal("0"), Decimal("0"))


async def test_cross_tenant_cari_404(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("a")
    b = await make_tenant("b")
    a_cari, _ = await _setup(client, a)
    _, b_hesap = await _setup(client, b)
    r = await client.post(
        "/api/kasa/tahsilat",
        json={"hesap_id": b_hesap, "cari_id": a_cari, "tutar": "10"},
        headers=b["headers"],
    )
    assert r.status_code == 404
    bal = await client.get(f"/api/kasa/hesaplar/{b_hesap}/bakiye", headers=b["headers"])
    assert Decimal(bal.json()["bakiye"]) == 0


async def test_cross_tenant_hesap_404(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("a")
    b = await make_tenant("b")
    _, a_hesap = await _setup(client, a)
    b_cari, _ = await _setup(client, b)
    r = await client.post(
        "/api/kasa/odeme",
        json={"hesap_id": a_hesap, "cari_id": b_cari, "tutar": "10"},
        headers=b["headers"],
    )
    assert r.status_code == 404


async def test_tenant_isolation(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("a")
    b = await make_tenant("b")
    a_cari, a_hesap = await _setup(client, a)
    await client.post(
        "/api/kasa/tahsilat",
        json={"hesap_id": a_hesap, "cari_id": a_cari, "tutar": "10"},
        headers=a["headers"],
    )
    assert (await client.get("/api/kasa/hesaplar", headers=b["headers"])).json() == []
    assert (await client.get("/api/kasa/hareketler", headers=b["headers"])).json() == []
    assert (await client.get("/api/cari-hareket", headers=b["headers"])).json() == []
    assert (await client.get(f"/api/kasa/hesaplar/{a_hesap}/bakiye", headers=b["headers"])).status_code == 404
    assert (await client.get(f"/api/cari-hareket/bakiye/{a_cari}", headers=b["headers"])).status_code == 404
