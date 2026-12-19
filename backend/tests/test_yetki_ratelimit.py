from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient

from app.core import ratelimit
from app.core.config import get_settings
from app.modules.efatura import router as efatura_router
from app.modules.pazaryeri import router as pazaryeri_router
from tests.conftest import yenileme_basliklari
from tests.test_musavir import musavir_yenile
from tests.test_kullanici_yetki import _kullanici_olustur

PZ = "/api/pazaryeri"


@pytest.fixture
def limit_acik(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(get_settings(), "rate_limit_enabled", True)
    ratelimit.reset_memory()
    yield
    monkeypatch.setattr(get_settings(), "rate_limit_enabled", False)
    ratelimit.reset_memory()


async def test_salt_okunur_pazaryeri_eslemeye_yazamaz(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("yr")
    salt, _, _ = await _kullanici_olustur(client, t, "salt_okunur")
    yeni = await client.post(
        f"{PZ}/eslemeler", json={}, headers=salt
    )
    assert yeni.status_code == 403
    sil = await client.delete(f"{PZ}/eslemeler/{uuid.uuid4()}", headers=salt)
    assert sil.status_code == 403
    assert (await client.get(f"{PZ}/eslemeler", headers=salt)).status_code == 200


async def test_salt_okunur_pazaryeri_faturala_ve_senkron_403(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("yr")
    salt, _, _ = await _kullanici_olustur(client, t, "salt_okunur")
    siparis = uuid.uuid4()
    assert (await client.post(f"{PZ}/siparis/{siparis}/faturala", headers=salt)).status_code == 403
    assert (await client.post(f"{PZ}/siparis/toplu-faturala", json={"siparis_ids": [str(siparis)]}, headers=salt)).status_code == 403
    assert (await client.post(f"{PZ}/{uuid.uuid4()}/senkron", headers=salt)).status_code == 403


async def test_pazaryeri_senkron_rate_limit(
    client: AsyncClient, make_tenant, limit_acik, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pazaryeri_router, "SENKRON_DAKIKA_LIMITI", 1)
    t = await make_tenant("yr")
    bid = str(uuid.uuid4())
    ilk = await client.post(f"{PZ}/{bid}/senkron", headers=t["headers"])
    ikinci = await client.post(f"{PZ}/{bid}/senkron", headers=t["headers"])
    assert ilk.status_code != 429
    assert ikinci.status_code == 429
    assert "Retry-After" in ikinci.headers


async def test_efatura_gonder_rate_limit(
    client: AsyncClient, make_tenant, limit_acik, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(efatura_router, "GONDER_DAKIKA_LIMITI", 1)
    t = await make_tenant("ef")
    fid = str(uuid.uuid4())
    ilk = await client.post(f"/api/efatura/fatura/{fid}/gonder", headers=t["headers"])
    ikinci = await client.post(f"/api/efatura/fatura/{fid}/gonder", headers=t["headers"])
    assert ilk.status_code != 429
    assert ikinci.status_code == 429


async def test_identity_refresh_rate_limit(client: AsyncClient, limit_acik) -> None:
    limit = get_settings().rate_limit_login_per_min
    kodlar = [
        (
            await client.post(
                "/api/auth/refresh", headers=yenileme_basliklari({"refresh": "gecersiz", "csrf": "x"})
            )
        ).status_code
        for _ in range(limit + 1)
    ]
    assert kodlar[:limit] == [401] * limit
    assert kodlar[-1] == 429


async def test_musavir_refresh_rate_limit(client: AsyncClient, limit_acik) -> None:
    limit = get_settings().rate_limit_login_per_min
    kodlar = [(await musavir_yenile(client, "gecersiz", "x")).status_code for _ in range(limit + 1)]
    assert kodlar[:limit] == [401] * limit
    assert kodlar[-1] == 429


async def test_destek_kapat_yalniz_sahip_ve_yonetici(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dk")
    talep = await client.post(
        "/api/destek/talepler",
        json={"konu": "Kapatma", "kategori": "fatura", "oncelik": "normal", "metin": "Yardım"},
        headers=t["headers"],
    )
    assert talep.status_code == 201, talep.text
    tid = talep.json()["id"]

    satis, _, _ = await _kullanici_olustur(client, t, "satis")
    salt, _, _ = await _kullanici_olustur(client, t, "salt_okunur")
    assert (await client.post(f"/api/destek/talepler/{tid}/kapat", headers=satis)).status_code == 404
    assert (await client.post(f"/api/destek/talepler/{tid}/kapat", headers=salt)).status_code == 404

    kapali = await client.post(f"/api/destek/talepler/{tid}/kapat", headers=t["headers"])
    assert kapali.status_code == 200, kapali.text
    assert kapali.json()["durum"] == "kapali"


async def test_destek_kapat_sahip_kapatabilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dk")
    salt, _, _ = await _kullanici_olustur(client, t, "salt_okunur")
    talep = await client.post(
        "/api/destek/talepler",
        json={"konu": "Kendi talebim", "kategori": "diger", "oncelik": "normal", "metin": "Yardım"},
        headers=salt,
    )
    assert talep.status_code == 201, talep.text
    kapat = await client.post(f"/api/destek/talepler/{talep.json()['id']}/kapat", headers=salt)
    assert kapat.status_code == 200, kapat.text
    assert kapat.json()["durum"] == "kapali"


async def test_destek_kapat_bilinmeyen_talep_404(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dk")
    r = await client.post(f"/api/destek/talepler/{uuid.uuid4()}/kapat", headers=t["headers"])
    assert r.status_code == 404
