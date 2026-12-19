from __future__ import annotations

import uuid

from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.db import get_sessionmaker, set_tenant


def _cari(unvan: str, vergi_no: str | None = None) -> dict:
    return {"unvan": unvan, "vergi_no": vergi_no, "tip": "musteri", "telefon": "555", "email": "a@b.co"}


async def test_cari_crud(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    created = await client.post("/api/cari", json=_cari("Acme AS", "1234567890"), headers=t["headers"])
    assert created.status_code == 201
    cid = created.json()["id"]
    assert (await client.get(f"/api/cari/{cid}", headers=t["headers"])).json()["unvan"] == "Acme AS"
    upd = await client.patch(f"/api/cari/{cid}", json={"tip": "tedarikci"}, headers=t["headers"])
    assert upd.json()["tip"] == "tedarikci"
    lst = await client.get("/api/cari", params={"tip": "tedarikci"}, headers=t["headers"])
    assert [c["id"] for c in lst.json()] == [cid]
    assert (await client.delete(f"/api/cari/{cid}", headers=t["headers"])).status_code == 204
    assert (await client.get(f"/api/cari/{cid}", headers=t["headers"])).status_code == 404


async def test_cari_requires_auth(client: AsyncClient) -> None:
    assert (await client.get("/api/cari")).status_code == 401


async def test_tenants_cannot_see_each_others_cari(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("a")
    b = await make_tenant("b")
    ra = await client.post("/api/cari", json=_cari("A Cari", "1111111114"), headers=a["headers"])
    rb = await client.post("/api/cari", json=_cari("B Cari", "1111111114"), headers=b["headers"])
    assert ra.status_code == 201 and rb.status_code == 201
    a_id, b_id = ra.json()["id"], rb.json()["id"]

    list_a = (await client.get("/api/cari", headers=a["headers"])).json()
    list_b = (await client.get("/api/cari", headers=b["headers"])).json()
    assert [c["id"] for c in list_a] == [a_id]
    assert [c["id"] for c in list_b] == [b_id]

    assert (await client.get(f"/api/cari/{b_id}", headers=a["headers"])).status_code == 404
    assert (
        await client.patch(f"/api/cari/{b_id}", json={"unvan": "hacked"}, headers=a["headers"])
    ).status_code == 404
    assert (await client.delete(f"/api/cari/{b_id}", headers=a["headers"])).status_code == 404
    still = await client.get(f"/api/cari/{b_id}", headers=b["headers"])
    assert still.json()["unvan"] == "B Cari"


async def test_rls_enforced_at_database_level(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("a")
    b = await make_tenant("b")
    await client.post("/api/cari", json=_cari("A Only"), headers=a["headers"])
    await client.post("/api/cari", json=_cari("B Only"), headers=b["headers"])
    tid_a = uuid.UUID(
        (await client.get("/api/auth/me", headers=a["headers"])).json()["tenant_id"]
    )
    tid_b = uuid.UUID(
        (await client.get("/api/auth/me", headers=b["headers"])).json()["tenant_id"]
    )

    async with get_sessionmaker()() as s:
        async with s.begin():
            assert (await s.execute(text("SELECT count(*) FROM cariler"))).scalar_one() == 0

    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, tid_a)
            rows = (await s.execute(text("SELECT unvan, tenant_id FROM cariler"))).all()
            assert [r.unvan for r in rows] == ["A Only"]
            assert all(r.tenant_id == tid_a for r in rows)

    try:
        async with get_sessionmaker()() as s:
            async with s.begin():
                await set_tenant(s, tid_a)
                await s.execute(
                    text("INSERT INTO cariler (id, tenant_id, unvan, tip) VALUES (:i, :t, 'x', 'musteri')"),
                    {"i": uuid.uuid4(), "t": tid_b},
                )
        raised = False
    except DBAPIError:
        raised = True
    assert raised


async def test_app_role_is_not_superuser(client: AsyncClient) -> None:
    async with get_sessionmaker()() as s:
        row = (
            await s.execute(
                text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
            )
        ).one()
    assert row.rolsuper is False
    assert row.rolbypassrls is False
