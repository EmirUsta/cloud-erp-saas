from __future__ import annotations

import jwt
from httpx import AsyncClient

from app.core.config import get_settings
from tests.conftest import yenileme_basliklari


async def test_health(client: AsyncClient) -> None:
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


async def test_register_login_me(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    claims = jwt.decode(
        t["tokens"]["access_token"], get_settings().jwt_secret, algorithms=["HS256"]
    )
    assert claims["roles"] == ["yonetici"]
    assert claims["tenant_id"]

    resp = await client.post(
        "/api/auth/login",
        json={"tenant_slug": t["slug"], "email": t["email"], "password": t["password"]},
    )
    assert resp.status_code == 200
    headers = {"Authorization": f"Bearer {resp.json()['access_token']}"}

    me = await client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    body = me.json()
    assert body["email"] == t["email"]
    assert body["roles"] == ["yonetici"]
    assert body["tenant_id"] == claims["tenant_id"]


async def test_duplicate_slug_rejected(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    resp = await client.post(
        "/api/auth/register",
        json={
            "tenant_name": "x",
            "tenant_slug": t["slug"],
            "email": "other@x.example.com",
            "password": "supersecret1",
        },
    )
    assert resp.status_code == 409


async def test_login_wrong_password_and_wrong_tenant(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant()
    b = await make_tenant()
    bad = await client.post(
        "/api/auth/login",
        json={"tenant_slug": a["slug"], "email": a["email"], "password": "wrongpassword"},
    )
    assert bad.status_code == 401
    cross = await client.post(
        "/api/auth/login",
        json={"tenant_slug": b["slug"], "email": a["email"], "password": a["password"]},
    )
    assert cross.status_code == 401


async def test_refresh(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    resp = await client.post("/api/auth/refresh", headers=yenileme_basliklari(t))
    assert resp.status_code == 200
    assert set(resp.json()) == {"access_token", "token_type"}
    me = await client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {resp.json()['access_token']}"}
    )
    assert me.status_code == 200
    as_refresh = await client.post(
        "/api/auth/refresh", headers=yenileme_basliklari(t, refresh=t["tokens"]["access_token"])
    )
    assert as_refresh.status_code == 401


async def test_me_requires_valid_token(client: AsyncClient, make_tenant) -> None:
    assert (await client.get("/api/auth/me")).status_code == 401
    t = await make_tenant()
    refresh_as_access = await client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {t['refresh']}"}
    )
    assert refresh_as_access.status_code == 401
