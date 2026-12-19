from __future__ import annotations

import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.asyncio


async def test_bosluk_unvan_reddedilir_ve_unvan_kirpilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await client.post("/api/cari", json={"unvan": "   ", "tip": "musteri"}, headers=t["headers"])
    assert r.status_code == 422

    r = await client.post("/api/cari", json={"unvan": "  Öz Ticaret  ", "tip": "musteri"}, headers=t["headers"])
    assert r.status_code == 201, r.text
    cari_id = r.json()["id"]
    assert r.json()["unvan"] == "Öz Ticaret"

    r = await client.patch(f"/api/cari/{cari_id}", json={"unvan": "  "}, headers=t["headers"])
    assert r.status_code == 422
