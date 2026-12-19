from __future__ import annotations

import os
import subprocess
import sys
import uuid
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

os.environ.setdefault("DB_NULL_POOL", "true")
os.environ["JWT_SECRET"] = "test-only-secret-0123456789-abcdefghijklmnopqrstuvwxyz"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["REDIS_URL"] = ""
os.environ["CEREZ_SECURE"] = "false"
os.environ["ALLOW_DEV_ROUTES"] = "1"
if "DATABASE_URL_WORKER" not in os.environ and "DATABASE_URL_APP" in os.environ:
    from sqlalchemy.engine import make_url

    os.environ["DATABASE_URL_WORKER"] = make_url(os.environ["DATABASE_URL_APP"]).set(
        username="isci_rw", password=os.environ.get("ISCI_DB_PASSWORD", "isci_rw")
    ).render_as_string(hide_password=False)

BACKEND_DIR = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session", autouse=True)
def migrated_db() -> None:
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "heads"], cwd=BACKEND_DIR, check=True
    )


@pytest_asyncio.fixture(scope="session")
async def client(migrated_db: None) -> AsyncIterator[AsyncClient]:
    from app.core.db import dispose_engine
    from app.main import create_app

    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    await dispose_engine()


def cerez_degeri(resp, ad: str) -> str | None:
    for baslik in resp.headers.get_list("set-cookie"):
        parca = baslik.split(";")[0]
        if parca.startswith(f"{ad}="):
            return parca[len(ad) + 1 :]
    return None


def yenileme_basliklari(t: dict, refresh: str | None = None, csrf: str | None = None) -> dict:
    refresh = t["refresh"] if refresh is None else refresh
    csrf = t["csrf"] if csrf is None else csrf
    return {"Cookie": f"erp_refresh={refresh}; erp_csrf={csrf}", "X-CSRF-Token": csrf}


@pytest.fixture
def make_tenant(client: AsyncClient):
    async def _make(prefix: str = "t") -> dict:
        slug = f"{prefix}-{uuid.uuid4().hex[:10]}"
        email = f"admin@{slug}.example.com"
        password = "supersecret1"
        resp = await client.post(
            "/api/auth/register",
            json={
                "tenant_name": slug.upper(),
                "tenant_slug": slug,
                "email": email,
                "password": password,
            },
        )
        assert resp.status_code == 201, resp.text
        dogrula = await client.post("/api/dev/eposta-dogrula", json={"email": email})
        assert dogrula.status_code == 204, dogrula.text
        giris = await client.post(
            "/api/auth/login",
            json={"tenant_slug": slug, "email": email, "password": password},
        )
        assert giris.status_code == 200, giris.text
        access = giris.json()["access_token"]
        return {
            "slug": slug,
            "email": email,
            "password": password,
            "headers": {"Authorization": f"Bearer {access}"},
            "tokens": {"access_token": access},
            "refresh": cerez_degeri(giris, "erp_refresh"),
            "csrf": cerez_degeri(giris, "erp_csrf"),
        }

    return _make


async def musavir_eposta_dogrula(email: str) -> None:
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.config import get_settings

    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text("UPDATE musavirler SET email_verified_at = now() WHERE email = :e"),
                {"e": email.lower()},
            )
    finally:
        await engine.dispose()
