from __future__ import annotations

import pytest
from httpx import AsyncClient

from app.core.config import get_settings

BASE = "/api/pazaryeri"


async def test_mock_baglanti_uretimde_400(client: AsyncClient, make_tenant, monkeypatch: pytest.MonkeyPatch) -> None:
    t = await make_tenant()
    monkeypatch.setattr(get_settings(), "app_env", "production")
    r = await client.post(f"{BASE}/baglantilar", json={"pazaryeri": "mock", "ad": "Mock"}, headers=t["headers"])
    assert r.status_code == 400, r.text
    assert r.json()["detail"] == "mock pazaryeri yalnızca geliştirme ve test ortamında kullanılabilir"


async def test_mock_baglanti_test_ortaminda_201(client: AsyncClient, make_tenant, monkeypatch: pytest.MonkeyPatch) -> None:
    t = await make_tenant()
    monkeypatch.setattr(get_settings(), "app_env", "test")
    r = await client.post(f"{BASE}/baglantilar", json={"pazaryeri": "mock", "ad": "Mock"}, headers=t["headers"])
    assert r.status_code == 201, r.text
