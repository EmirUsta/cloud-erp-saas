from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.db import get_sessionmaker, set_tenant
from app.modules.doviz import service
from app.modules.doviz.router import get_tcmb
from app.modules.doviz.tcmb import TcmbClient, TcmbHatasi, bulten_ayristir
from tests.test_muhasebe_cekirdek import _connect, _tenant_id, _tenant_token
from tests.test_musavir import make_musavir

FIXTURE = Path(__file__).parent / "fixtures" / "tcmb_ornek.xml"
FIXTURE_TARIH = 'Tarih="08.10.2026"'
TEST_BASE = date(1850, 1, 1)
TEST_BITIS = date(1851, 1, 1)
CUMA = next(TEST_BASE + timedelta(days=i) for i in range(7) if (TEST_BASE + timedelta(days=i)).weekday() == 4)


def _bulten_xml(gun: date, xml: bytes | None = None) -> bytes:
    kaynak = xml if xml is not None else FIXTURE.read_bytes()
    return kaynak.replace(FIXTURE_TARIH.encode(), f'Tarih="{gun:%d.%m.%Y}"'.encode())


def _gun_url(url: httpx.URL) -> date:
    return datetime.strptime(url.path.rsplit("/", 1)[-1][:-4], "%d%m%Y").date()


class FakeTcmb:
    def __init__(self, yayinli: set[date] | None = None, hata: bool = False, xml: bytes | None = None) -> None:
        self.yayinli = yayinli or set()
        self.hata = hata
        self.xml = xml
        self.istekler: list[str] = []

    def _handler(self, request: httpx.Request) -> httpx.Response:
        self.istekler.append(str(request.url))
        if self.hata:
            raise httpx.ConnectError("ağ yok", request=request)
        gun = _gun_url(request.url)
        if gun not in self.yayinli:
            return httpx.Response(404)
        return httpx.Response(200, content=_bulten_xml(gun, self.xml))

    def client(self) -> TcmbClient:
        return TcmbClient("https://tcmb.test/kurlar", 5.0, transport=httpx.MockTransport(self._handler))


@pytest_asyncio.fixture(autouse=True)
async def _temiz_kurlar() -> AsyncIterator[None]:
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    sil = text("DELETE FROM doviz_kurlari WHERE tarih >= :a AND tarih < :b")
    async with engine.begin() as conn:
        await conn.execute(sil, {"a": TEST_BASE, "b": TEST_BITIS})
    yield
    async with engine.begin() as conn:
        await conn.execute(sil, {"a": TEST_BASE, "b": TEST_BITIS})
    await engine.dispose()


@asynccontextmanager
async def _oturum(tenant_id: uuid.UUID) -> AsyncIterator[AsyncSession]:
    async with get_sessionmaker()() as session:
        async with session.begin():
            await set_tenant(session, tenant_id)
            yield session


@pytest_asyncio.fixture
async def app(migrated_db: None, fake_default: FakeTcmb) -> AsyncIterator[FastAPI]:
    from app.main import create_app

    application = create_app()
    application.dependency_overrides[get_tcmb] = lambda: fake_default.client()
    yield application


@pytest_asyncio.fixture
async def api(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture
def fake_default() -> FakeTcmb:
    return FakeTcmb(yayinli={CUMA})


async def _tenant_uuid(t: dict) -> uuid.UUID:
    return uuid.UUID(await _tenant_id(t))


def test_xml_ayristirma() -> None:
    bulten = bulten_ayristir(FIXTURE.read_bytes())
    assert bulten.tarih == date(2026, 10, 8)
    kodlar = {k.para_birimi: k for k in bulten.kurlar}
    assert "TRY" not in kodlar and len(kodlar) == 22
    usd = kodlar["USD"]
    assert usd.birim == 1 and usd.doviz_satis == Decimal("49.2152")
    assert usd.efektif_alis == Decimal("49.0923") and usd.efektif_satis == Decimal("49.2890")
    jpy = kodlar["JPY"]
    assert jpy.birim == 100
    assert jpy.doviz_alis == Decimal("30.9711") and jpy.doviz_satis == Decimal("31.1762")
    assert all(isinstance(k.doviz_satis, Decimal) for k in bulten.kurlar if k.doviz_satis is not None)


def test_xxe_reddedilir() -> None:
    dtd = (
        b'<?xml version="1.0" encoding="UTF-8"?>\n'
        b'<!DOCTYPE Tarih_Date [<!ENTITY xxe SYSTEM "file:///etc/hostname">]>\n'
        b'<Tarih_Date Tarih="08.10.2026">\n'
        b'<Currency CurrencyCode="USD"><Unit>1</Unit><ForexBuying>&xxe;</ForexBuying></Currency>\n'
        b"</Tarih_Date>"
    )
    with pytest.raises(TcmbHatasi):
        bulten_ayristir(dtd)
    yalin = (
        b'<?xml version="1.0"?><Tarih_Date Tarih="08.10.2026">'
        b'<Currency CurrencyCode="USD"><Unit>1</Unit><ForexBuying>&xxe;</ForexBuying></Currency>'
        b"</Tarih_Date>"
    )
    with pytest.raises(TcmbHatasi):
        bulten_ayristir(yalin)


async def test_birim_bolme_ve_tur(make_tenant) -> None:
    t = await make_tenant("dvz")
    fake = FakeTcmb(yayinli={CUMA})
    async with _oturum(await _tenant_uuid(t)) as s:
        jpy = await service.kur_getir(s, await _tenant_uuid(t), CUMA, "jpy", tcmb=fake.client())
        usd = await service.kur_getir(s, await _tenant_uuid(t), CUMA, "USD", "efektif_satis", tcmb=fake.client())
    assert jpy == (Decimal("0.311762"), "tcmb", CUMA)
    assert usd == (Decimal("49.2890"), "tcmb", CUMA)


async def test_hafta_sonu_geri_dusme(make_tenant) -> None:
    t = await make_tenant("dvz")
    fake = FakeTcmb(yayinli={CUMA})
    pazar = CUMA + timedelta(days=2)
    async with _oturum(await _tenant_uuid(t)) as s:
        kur, kaynak, gercek = await service.kur_getir(s, await _tenant_uuid(t), pazar, "USD", tcmb=fake.client())
    assert (kur, kaynak, gercek) == (Decimal("49.2152"), "tcmb", CUMA)
    assert len(fake.istekler) == 3


async def test_kaydedilmis_kur_tekrar_cekilmez(make_tenant) -> None:
    t = await make_tenant("dvz")
    fake = FakeTcmb(yayinli={CUMA})
    tid = await _tenant_uuid(t)
    async with _oturum(tid) as s:
        ilk = await service.kur_getir(s, tid, CUMA, "USD", tcmb=fake.client())
    assert len(fake.istekler) == 1
    async with _oturum(tid) as s:
        ikinci = await service.kur_getir(s, tid, CUMA, "USD", tcmb=fake.client())
        liste_gun, liste = await service.kurlar_getir(s, CUMA, tcmb=fake.client())
    assert ilk == ikinci and liste_gun == CUMA and len(liste) == 22
    assert len(fake.istekler) == 1


async def test_firma_kuru_tcmbye_oncelikli(make_tenant) -> None:
    t = await make_tenant("dvz")
    fake = FakeTcmb(yayinli={CUMA})
    tid = await _tenant_uuid(t)
    async with _oturum(tid) as s:
        await service.firma_kuru_olustur(s, tid, CUMA, "USD", Decimal("50.000000"), "kendi kurumuz")
    async with _oturum(tid) as s:
        kur = await service.kur_getir(s, tid, CUMA, "USD", tcmb=fake.client())
    assert kur == (Decimal("50.000000"), "firma", CUMA)
    assert fake.istekler == []


async def test_try_bir(make_tenant) -> None:
    t = await make_tenant("dvz")
    fake = FakeTcmb()
    tid = await _tenant_uuid(t)
    async with _oturum(tid) as s:
        assert await service.kur_getir(s, tid, CUMA, "TRY", tcmb=fake.client()) == (Decimal(1), "sabit", CUMA)
    assert fake.istekler == []


async def test_bulunamayan_kur(make_tenant) -> None:
    t = await make_tenant("dvz")
    tid = await _tenant_uuid(t)
    bos = FakeTcmb()
    async with _oturum(tid) as s:
        with pytest.raises(service.KurBulunamadi):
            await service.kur_getir(s, tid, CUMA, "USD", tcmb=bos.client())
    assert len(bos.istekler) == service.GERI_GUN + 1
    async with _oturum(tid) as s:
        with pytest.raises(service.KurBulunamadi):
            await service.kur_getir(s, tid, CUMA, "ZZZ", tcmb=FakeTcmb({CUMA}).client())


async def test_tcmb_ulasilamiyor(make_tenant) -> None:
    t = await make_tenant("dvz")
    tid = await _tenant_uuid(t)
    async with _oturum(tid) as s:
        with pytest.raises(TcmbHatasi):
            await service.kur_getir(s, tid, CUMA, "USD", tcmb=FakeTcmb(hata=True).client())


async def test_tenant_izolasyonu_firma_kurlari(api: AsyncClient, make_tenant) -> None:
    a = await make_tenant("dvz")
    b = await make_tenant("dvz")
    body = {"tarih": CUMA.isoformat(), "para_birimi": "EUR", "kur": "60.123456", "aciklama": "a"}
    created = await api.post("/api/doviz/firma-kurlari", json=body, headers=a["headers"])
    assert created.status_code == 201, created.text
    a_id = created.json()["id"]
    assert (await api.get("/api/doviz/firma-kurlari", headers=b["headers"])).json() == []
    assert (await api.get(f"/api/doviz/firma-kurlari/{a_id}", headers=b["headers"])).status_code == 404
    assert (await api.patch(f"/api/doviz/firma-kurlari/{a_id}", json={"kur": "1"}, headers=b["headers"])).status_code == 404
    assert (await api.delete(f"/api/doviz/firma-kurlari/{a_id}", headers=b["headers"])).status_code == 404
    kur_b = await api.get("/api/doviz/kur", params={"tarih": CUMA.isoformat(), "para_birimi": "EUR"}, headers=b["headers"])
    assert kur_b.status_code == 200 and kur_b.json()["kaynak"] == "tcmb"


async def test_api_kurlar_ve_kur(api: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dvz")
    gun = CUMA.isoformat()
    liste = await api.get("/api/doviz/kurlar", params={"tarih": gun}, headers=t["headers"])
    assert liste.status_code == 200, liste.text
    body = liste.json()
    assert body["gercek_tarih"] == gun and len(body["kurlar"]) == 22
    assert any(k["para_birimi"] == "USD" and Decimal(k["doviz_satis"]) == Decimal("49.2152") for k in body["kurlar"])
    kur = await api.get("/api/doviz/kur", params={"tarih": gun, "para_birimi": "usd"}, headers=t["headers"])
    assert kur.status_code == 200
    assert Decimal(kur.json()["kur"]) == Decimal("49.2152") and kur.json()["kaynak"] == "tcmb"
    assert (await api.get("/api/doviz/kur", params={"tarih": gun, "para_birimi": "US1"}, headers=t["headers"])).status_code == 422
    assert (await api.get("/api/doviz/kur", params={"tarih": gun, "para_birimi": "USD", "tur": "x"}, headers=t["headers"])).status_code == 422
    assert (await api.get("/api/doviz/kur", params={"tarih": gun, "para_birimi": "ZZZ"}, headers=t["headers"])).status_code == 404


async def test_api_tcmb_hata_502(api: AsyncClient, make_tenant, fake_default: FakeTcmb) -> None:
    t = await make_tenant("dvz")
    fake_default.hata = True
    r = await api.get("/api/doviz/kurlar", params={"tarih": CUMA.isoformat()}, headers=t["headers"])
    assert r.status_code == 502


async def test_api_tcmb_guncelle_admin_ve_musavir(api: AsyncClient, app: FastAPI, make_tenant, make_musavir) -> None:
    t = await make_tenant("dvz")
    gun = (CUMA + timedelta(days=1)).isoformat()
    m = await make_musavir()
    await _connect(api, t, m)
    headers = await _tenant_token(api, m, t)
    assert (await api.post("/api/doviz/tcmb/guncelle", params={"tarih": gun}, headers=headers)).status_code == 403
    assert (await api.get("/api/doviz/kur", params={"tarih": CUMA.isoformat(), "para_birimi": "USD"}, headers=headers)).status_code == 200
    assert (await api.post("/api/doviz/tcmb/guncelle", params={"tarih": gun}, headers=t["headers"])).status_code == 404
    app.dependency_overrides[get_tcmb] = lambda: FakeTcmb({CUMA + timedelta(days=1)}).client()
    ok = await api.post("/api/doviz/tcmb/guncelle", params={"tarih": gun}, headers=t["headers"])
    assert ok.status_code == 200, ok.text
    assert ok.json() == {"istenen_tarih": gun, "bulten_tarihi": gun, "kur_sayisi": 22}


async def test_api_firma_kuru_crud_ve_yetki(api: AsyncClient, make_tenant, make_musavir) -> None:
    t = await make_tenant("dvz")
    gun = CUMA.isoformat()
    body = {"tarih": gun, "para_birimi": "GBP", "kur": "70.5", "aciklama": "manuel"}
    created = await api.post("/api/doviz/firma-kurlari", json=body, headers=t["headers"])
    assert created.status_code == 201, created.text
    kur_id = created.json()["id"]
    assert Decimal(created.json()["kur"]) == Decimal("70.5")
    assert (await api.post("/api/doviz/firma-kurlari", json=body, headers=t["headers"])).status_code == 409
    assert (await api.post("/api/doviz/firma-kurlari", json={**body, "para_birimi": "TRY"}, headers=t["headers"])).status_code == 422
    assert (await api.post("/api/doviz/firma-kurlari", json={**body, "kur": "0"}, headers=t["headers"])).status_code == 422
    patch = await api.patch(f"/api/doviz/firma-kurlari/{kur_id}", json={"kur": "71.25"}, headers=t["headers"])
    assert patch.status_code == 200 and Decimal(patch.json()["kur"]) == Decimal("71.25")
    assert (await api.patch(f"/api/doviz/firma-kurlari/{kur_id}", json={"kur": None}, headers=t["headers"])).status_code == 422
    kur = await api.get("/api/doviz/kur", params={"tarih": gun, "para_birimi": "GBP"}, headers=t["headers"])
    assert Decimal(kur.json()["kur"]) == Decimal("71.25") and kur.json()["kaynak"] == "firma"

    m = await make_musavir()
    await _connect(api, t, m)
    headers = await _tenant_token(api, m, t)
    assert (await api.get("/api/doviz/firma-kurlari", headers=headers)).status_code == 200
    assert (await api.post("/api/doviz/firma-kurlari", json=body, headers=headers)).status_code == 403
    assert (await api.patch(f"/api/doviz/firma-kurlari/{kur_id}", json={"kur": "1"}, headers=headers)).status_code == 403
    assert (await api.delete(f"/api/doviz/firma-kurlari/{kur_id}", headers=headers)).status_code == 403

    assert (await api.delete(f"/api/doviz/firma-kurlari/{kur_id}", headers=t["headers"])).status_code == 204
    assert (await api.get(f"/api/doviz/firma-kurlari/{kur_id}", headers=t["headers"])).status_code == 404
