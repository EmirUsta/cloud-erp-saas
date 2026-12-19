from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from decimal import Decimal

import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.core.db import get_sessionmaker, set_tenant
from app.modules.stok import service


@pytest_asyncio.fixture(scope="session")
async def client(migrated_db: None) -> AsyncIterator[AsyncClient]:
    from app.core.db import dispose_engine
    from app.main import create_app
    from app.modules.stok.router import router

    app = create_app()
    if not any(getattr(r, "path", "").startswith("/api/stok") for r in app.routes):
        app.include_router(router)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    await dispose_engine()


def _urun(kod: str = "P-001", **over) -> dict:
    body = {
        "kod": kod,
        "ad": "Urun",
        "birim": "adet",
        "kdv_orani": 20,
        "alis_fiyati": "10.5000",
        "satis_fiyati": "15.2500",
    }
    body.update(over)
    return body


async def test_urun_crud(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await client.post("/api/stok", json=_urun(), headers=t["headers"])
    assert r.status_code == 201, r.text
    body = r.json()
    uid = body["id"]
    assert Decimal(body["satis_fiyati"]) == Decimal("15.25")
    assert body["aktif"] is True
    got = await client.get(f"/api/stok/{uid}", headers=t["headers"])
    assert got.json()["kod"] == "P-001"
    upd = await client.patch(
        f"/api/stok/{uid}", json={"kdv_orani": 10, "aktif": False}, headers=t["headers"]
    )
    assert upd.json()["kdv_orani"] == 10 and upd.json()["aktif"] is False
    lst = await client.get("/api/stok", params={"aktif": False}, headers=t["headers"])
    assert [u["id"] for u in lst.json()] == [uid]
    assert (await client.get(f"/api/stok/{uuid.uuid4()}", headers=t["headers"])).status_code == 404


async def test_invalid_kdv_rejected(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await client.post("/api/stok", json=_urun(kdv_orani=18), headers=t["headers"])
    assert r.status_code == 422


async def test_duplicate_kod_409(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    assert (await client.post("/api/stok", json=_urun("X"), headers=t["headers"])).status_code == 201
    assert (await client.post("/api/stok", json=_urun("X"), headers=t["headers"])).status_code == 409
    other = await client.post("/api/stok", json=_urun("Y"), headers=t["headers"])
    dup = await client.patch(f"/api/stok/{other.json()['id']}", json={"kod": "X"}, headers=t["headers"])
    assert dup.status_code == 409


async def test_bakiye_from_movements(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    created = (await client.post("/api/stok", json=_urun(), headers=t["headers"])).json()
    uid, tid = created["id"], uuid.UUID(created["tenant_id"])
    bakiye = await client.get(f"/api/stok/{uid}/bakiye", headers=t["headers"])
    assert Decimal(bakiye.json()["bakiye"]) == 0

    maker = get_sessionmaker()
    async with maker() as session:
        async with session.begin():
            await set_tenant(session, tid)
            await service.add_hareket(session, tid, uuid.UUID(uid), Decimal("10.5"), "giris")
            await service.add_hareket(
                session, tid, uuid.UUID(uid), Decimal("3.25"), "cikis", "fatura", uuid.uuid4()
            )
            assert await service.get_stok(session, uuid.UUID(uid)) == Decimal("7.25")

    r = await client.post(
        "/api/stok/duzeltme", json={"urun_id": uid, "miktar": "-1.25", "aciklama": "sayim"}, headers=t["headers"]
    )
    assert r.status_code == 201 and r.json()["tip"] == "duzeltme"
    bakiye = await client.get(f"/api/stok/{uid}/bakiye", headers=t["headers"])
    assert Decimal(bakiye.json()["bakiye"]) == Decimal("6.0")


async def test_duzeltme_unknown_urun_404(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await client.post(
        "/api/stok/duzeltme", json={"urun_id": str(uuid.uuid4()), "miktar": "1"}, headers=t["headers"]
    )
    assert r.status_code == 404


async def test_tenant_isolation(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("a")
    b = await make_tenant("b")
    ra = await client.post("/api/stok", json=_urun("SAME"), headers=a["headers"])
    rb = await client.post("/api/stok", json=_urun("SAME"), headers=b["headers"])
    assert ra.status_code == 201 and rb.status_code == 201
    a_id, b_id = ra.json()["id"], rb.json()["id"]
    assert [u["id"] for u in (await client.get("/api/stok", headers=a["headers"])).json()] == [a_id]
    assert (await client.get(f"/api/stok/{b_id}", headers=a["headers"])).status_code == 404
    assert (await client.get(f"/api/stok/{b_id}/bakiye", headers=a["headers"])).status_code == 404
    assert (await client.patch(f"/api/stok/{b_id}", json={"ad": "x"}, headers=a["headers"])).status_code == 404
    cross = await client.post(
        "/api/stok/duzeltme", json={"urun_id": b_id, "miktar": "5"}, headers=a["headers"]
    )
    assert cross.status_code == 404
