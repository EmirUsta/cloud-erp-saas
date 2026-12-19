from __future__ import annotations

import uuid

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core import secretbox
from app.core.config import get_settings
from app.core.kuyruk import bir_tur_calistir
from app.modules.efatura import service
from app.modules.efatura.nilvera import NilveraProvider
from app.modules.efatura.providers import GonderimSonuc

PROFIL = {
    "unvan": "Test AS",
    "vkn": "1234567890",
    "vergi_dairesi": "Kadikoy",
    "adres": "Cadde 1",
    "il": "Istanbul",
    "ilce": "Kadikoy",
}
MAL = {"miktar": "2", "birim_fiyat": "100", "kdv_orani": 20, "birim": "adet", "aciklama": "Mal"}
ANAHTAR = "gizli-nilvera-anahtari-ZX9876"
ENTEGRATOR_URL = "/api/efatura/entegrator"


async def _eposta_dogrula(email: str) -> None:
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text("UPDATE users SET email_verified_at = now() WHERE email = :e"), {"e": email.lower()}
            )
    finally:
        await engine.dispose()


async def _kullanici(client: AsyncClient, tenant: dict, rol: str) -> dict:
    email = f"{rol.replace('_', '-')}-{uuid.uuid4().hex[:10]}@example.com"
    r = await client.post("/api/kullanicilar/davet", json={"email": email, "rol": rol}, headers=tenant["headers"])
    assert r.status_code == 201, r.text
    parola = "supersecret1"
    kabul = await client.post(
        "/api/auth/davet-kabul", json={"kod": r.json()["kod"], "ad": "Davetli", "parola": parola}
    )
    assert kabul.status_code == 201, kabul.text
    await _eposta_dogrula(email)
    login = await client.post(
        "/api/auth/login", json={"tenant_slug": tenant["slug"], "email": email, "password": parola}
    )
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


async def _fatura(client: AsyncClient, t: dict) -> str:
    h = t["headers"]
    r = await client.put("/api/efatura/firma-profili", json=PROFIL, headers=h)
    assert r.status_code == 200, r.text
    r = await client.post(
        "/api/cari", json={"unvan": "Acme", "vergi_no": "9876543217", "tip": "musteri"}, headers=h
    )
    assert r.status_code == 201, r.text
    r = await client.post(
        "/api/fatura", json={"tip": "satis", "cari_id": r.json()["id"], "satirlar": [MAL]}, headers=h
    )
    assert r.status_code == 201, r.text
    fid = r.json()["id"]
    r = await client.post(f"/api/fatura/{fid}/onayla", headers=h)
    assert r.status_code == 200, r.text
    return fid


async def _ham_anahtar_sutunu(tenant_slug: str) -> str | None:
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            tenant_id = (await conn.execute(text("SELECT id FROM tenants WHERE slug = :s"), {"s": tenant_slug})).scalar_one()
            return (
                await conn.execute(
                    text("SELECT api_anahtar_sifreli FROM efatura_entegrator_ayarlari WHERE tenant_id = :t"),
                    {"t": tenant_id},
                )
            ).scalar_one()
    finally:
        await engine.dispose()


async def _isleri_bosalt() -> None:
    while await bir_tur_calistir(limit=100):
        pass


async def test_anahtar_sifreli_saklanir_ve_get_sizdirmaz(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    h = t["headers"]
    r = await client.get(ENTEGRATOR_URL, headers=h)
    assert r.status_code == 404
    r = await client.put(
        ENTEGRATOR_URL,
        json={"saglayici": "nilvera", "ortam": "test", "api_anahtar": ANAHTAR, "etiket": "ACME-GON"},
        headers=h,
    )
    assert r.status_code == 200, r.text
    assert ANAHTAR not in r.text
    assert r.json()["anahtar_kayitli"] is True
    assert r.json()["anahtar_maske"] == "****9876"

    sifreli = await _ham_anahtar_sutunu(t["slug"])
    assert sifreli is not None and ANAHTAR not in sifreli
    assert secretbox.coz(sifreli) == ANAHTAR

    r = await client.get(ENTEGRATOR_URL, headers=h)
    assert r.status_code == 200
    assert ANAHTAR not in r.text
    assert r.json()["saglayici"] == "nilvera" and r.json()["ortam"] == "test"
    assert r.json()["etiket"] == "ACME-GON" and r.json()["anahtar_kayitli"] is True


async def test_anahtarsiz_put_mevcut_anahtari_korur(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    h = t["headers"]
    await client.put(ENTEGRATOR_URL, json={"saglayici": "nilvera", "ortam": "test", "api_anahtar": ANAHTAR}, headers=h)
    before = await _ham_anahtar_sutunu(t["slug"])
    r = await client.put(ENTEGRATOR_URL, json={"saglayici": "nilvera", "ortam": "canli", "etiket": "Yeni"}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["ortam"] == "canli" and r.json()["anahtar_kayitli"] is True
    after = await _ham_anahtar_sutunu(t["slug"])
    assert after == before
    assert secretbox.coz(after) == ANAHTAR


async def test_nilvera_ilk_kayitta_anahtar_zorunlu(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await client.put(ENTEGRATOR_URL, json={"saglayici": "nilvera", "ortam": "test"}, headers=t["headers"])
    assert r.status_code == 422
    assert "API anahtarı" in r.json()["detail"]


async def test_mock_prod_ortaminda_reddedilir(client: AsyncClient, make_tenant, monkeypatch) -> None:
    t = await make_tenant()
    monkeypatch.setattr(get_settings(), "app_env", "production")
    try:
        r = await client.put(ENTEGRATOR_URL, json={"saglayici": "mock", "ortam": "test"}, headers=t["headers"])
    finally:
        monkeypatch.undo()
    assert r.status_code == 422
    assert "mock" in r.json()["detail"]


async def test_yalniz_yonetici(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    for rol in ("satis", "salt_okunur"):
        h = await _kullanici(client, t, rol)
        assert (await client.get(ENTEGRATOR_URL, headers=h)).status_code == 403
        r = await client.put(ENTEGRATOR_URL, json={"saglayici": "mock", "ortam": "test"}, headers=h)
        assert r.status_code == 403
        assert (await client.post(f"{ENTEGRATOR_URL}/test", headers=h)).status_code == 403


async def test_prod_ayar_yokken_gonderim_anlasilir_hata(client: AsyncClient, make_tenant, monkeypatch) -> None:
    t = await make_tenant()
    h = t["headers"]
    fid = await _fatura(client, t)
    monkeypatch.setattr(get_settings(), "app_env", "production")
    try:
        r = await client.post(f"/api/efatura/fatura/{fid}/gonder", headers=h)
    finally:
        monkeypatch.undo()
    assert r.status_code == 201, r.text
    assert r.json()["durum"] == "hata"
    assert r.json()["mesaj"] == "e-Fatura entegratör ayarı yapılmamış"
    await _isleri_bosalt()
    r = await client.get(f"/api/efatura/fatura/{fid}/gonderimler", headers=h)
    assert [x["durum"] for x in r.json()] == ["hata"]


async def test_dev_ortamda_ayar_yokken_mock_gonderim(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    fid = await _fatura(client, t)
    r = await client.post(f"/api/efatura/fatura/{fid}/gonder", headers=t["headers"])
    assert r.status_code == 201, r.text
    assert r.json()["saglayici"] == "mock" and r.json()["durum"] == "kuyrukta"


async def test_nilvera_ayari_isleyiciye_dogru_anahtar_ve_ortamla_gider(
    client: AsyncClient, make_tenant, monkeypatch
) -> None:
    t = await make_tenant()
    h = t["headers"]
    fid = await _fatura(client, t)
    r = await client.put(
        ENTEGRATOR_URL, json={"saglayici": "nilvera", "ortam": "canli", "api_anahtar": ANAHTAR}, headers=h
    )
    assert r.status_code == 200, r.text
    cagrilar: list[tuple[str, str]] = []

    async def sahte_gonder(self: NilveraProvider, xml_bytes: bytes, fatura_no: str, ettn: str) -> GonderimSonuc:
        cagrilar.append((self._api_anahtar, self._base_url))
        return GonderimSonuc("gonderildi", "efatura:abc", "tamam")

    monkeypatch.setattr(NilveraProvider, "gonder", sahte_gonder)
    r = await client.post(f"/api/efatura/fatura/{fid}/gonder", headers=h)
    assert r.status_code == 201, r.text
    assert r.json()["saglayici"] == "nilvera"
    await _isleri_bosalt()
    assert cagrilar == [(ANAHTAR, get_settings().nilvera_api_url_canli)]
    r = await client.get(f"/api/efatura/fatura/{fid}/gonderimler", headers=h)
    assert [x["durum"] for x in r.json()] == ["gonderildi"]
    assert r.json()[0]["saglayici"] == "nilvera"


async def test_test_ucu_mock(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    h = t["headers"]
    r = await client.post(f"{ENTEGRATOR_URL}/test", headers=h)
    assert r.status_code == 404
    await client.put(ENTEGRATOR_URL, json={"saglayici": "mock", "ortam": "test"}, headers=h)
    r = await client.post(f"{ENTEGRATOR_URL}/test", headers=h)
    assert r.status_code == 200 and r.json()["basarili"] is True


@pytest.mark.parametrize(
    ("durum", "basarili", "mesaj_parca"),
    [
        (200, True, "mükellefi"),
        (404, True, "e-Arşiv"),
        (401, False, "anahtarı geçersiz"),
    ],
)
async def test_test_ucu_nilvera_mukellef_sorgusu(
    client: AsyncClient, make_tenant, monkeypatch, durum: int, basarili: bool, mesaj_parca: str
) -> None:
    t = await make_tenant()
    h = t["headers"]
    await client.put(ENTEGRATOR_URL, json={"saglayici": "nilvera", "ortam": "test", "api_anahtar": ANAHTAR}, headers=h)
    await client.put(
        "/api/efatura/firma-profili", json=PROFIL, headers=h
    )
    sorgular: list[httpx.Request] = []

    def sunucu(request: httpx.Request) -> httpx.Response:
        sorgular.append(request)
        return httpx.Response(durum, json={"message": "x"})

    def istemci(anahtar: str, ortam: str) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=get_settings().nilvera_api_url_test,
            headers={"Authorization": f"Bearer {anahtar}"},
            transport=httpx.MockTransport(sunucu),
        )

    monkeypatch.setattr(service, "_nilvera_istemci", istemci)
    r = await client.post(f"{ENTEGRATOR_URL}/test", headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["basarili"] is basarili
    assert mesaj_parca in r.json()["mesaj"]
    assert len(sorgular) == 1
    assert sorgular[0].url.path.endswith("/1234567890")
    assert sorgular[0].headers["Authorization"] == f"Bearer {ANAHTAR}"
