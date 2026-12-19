from __future__ import annotations

from collections.abc import Awaitable, Callable

import pytest
from httpx import AsyncClient

from tests.gercekci.surucu import Senaryo


@pytest.fixture
def yeni_senaryo(client: AsyncClient, make_tenant) -> Callable[..., Awaitable[Senaryo]]:
    async def _make(prefix: str = "gercek", tohum: int = 1, muhasebe: bool = True) -> Senaryo:
        tenant = await make_tenant(prefix)
        senaryo = Senaryo(client, tenant, tohum)
        if muhasebe:
            await senaryo.muhasebe_baslat()
        return senaryo

    return _make
