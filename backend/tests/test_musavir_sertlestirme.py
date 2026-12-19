from __future__ import annotations

import uuid
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.db import get_sessionmaker, set_tenant
from app.modules.identity import baglam
from tests.test_musavir import MUSAVIR_CSRF_CEREZ

KAYIT_MESAJI = "Kayıt alındı. E-posta adresinize gönderilen bağlantıyla hesabınızı doğrulayın."


@pytest_asyncio.fixture
async def sahip_session() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


async def _verify(sm: async_sessionmaker[AsyncSession], email: str) -> None:
    async with sm() as s:
        async with s.begin():
            await s.execute(
                text("UPDATE musavirler SET email_verified_at = now() WHERE email = :e"),
                {"e": email.lower()},
            )


async def _giris(client: AsyncClient, email: str) -> dict:
    r = await client.post("/api/musavir/auth/login", json={"email": email, "password": "supersecret1"})
    assert r.status_code == 200, r.text
    giris = {
        "access_token": r.json()["access_token"],
        "refresh_token": r.cookies.get("erp_m_refresh"),
        "csrf": r.cookies.get(MUSAVIR_CSRF_CEREZ),
    }
    client.cookies.clear()
    return giris


async def _register(client: AsyncClient, sm: async_sessionmaker[AsyncSession], ad: str = "Mali Musavir") -> dict:
    email = f"sert-{uuid.uuid4().hex[:10]}@example.com"
    r = await client.post(
        "/api/musavir/auth/register",
        json={"email": email, "password": "supersecret1", "ad": ad},
    )
    assert r.status_code == 201, r.text
    await _verify(sm, email)
    giris = await _giris(client, email)
    return {"email": email, "headers": {"Authorization": f"Bearer {giris['access_token']}"}}


async def _musavir_id(sm: async_sessionmaker[AsyncSession], email: str) -> str:
    async with sm() as s:
        async with s.begin():
            return str(
                (await s.execute(text("SELECT id FROM musavirler WHERE email = :e"), {"e": email})).scalar_one()
            )


async def _app_scalar(
    sm: async_sessionmaker[AsyncSession],
    sql: str,
    params: dict | None = None,
    musavir_id: str | None = None,
    tenant_id: str | None = None,
):
    async with sm() as s:
        async with s.begin():
            if musavir_id is not None:
                await baglam.guc_ayarla(s, baglam.MUSAVIR_GUC, musavir_id)
            if tenant_id is not None:
                await set_tenant(s, uuid.UUID(tenant_id))
            return (await s.execute(text(sql), params or {})).scalar()


async def test_guc_siz_app_rw_musavirler_bos(client: AsyncClient, sahip_session) -> None:
    sm = get_sessionmaker()
    m = await _register(client, sahip_session)
    mid = await _musavir_id(sahip_session, m["email"])
    assert await _app_scalar(sm, "SELECT count(*) FROM musavirler") == 0
    assert await _app_scalar(sm, "SELECT count(*) FROM musavirler WHERE email = :e", {"e": m["email"]}) == 0
    assert await _app_scalar(sm, "SELECT count(*) FROM musavirler", musavir_id=mid) == 1


async def test_baska_musavir_guc_ile_hash_okunamaz(client: AsyncClient, sahip_session) -> None:
    sm = get_sessionmaker()
    a = await _register(client, sahip_session)
    b = await _register(client, sahip_session)
    aid = await _musavir_id(sahip_session, a["email"])
    bid = await _musavir_id(sahip_session, b["email"])
    assert await _app_scalar(sm, "SELECT password_hash FROM musavirler WHERE id = :i", {"i": aid}, musavir_id=bid) is None
    assert await _app_scalar(sm, "SELECT totp_secret_enc FROM musavirler WHERE id = :i", {"i": aid}, musavir_id=bid) is None
    assert await _app_scalar(sm, "SELECT count(*) FROM musavirler", musavir_id=bid) == 1
    assert await _app_scalar(sm, "SELECT email FROM musavirler WHERE id = :i", {"i": bid}, musavir_id=bid) == b["email"]
    assert await _app_scalar(sm, "SELECT password_hash FROM musavirler WHERE id = :i", {"i": bid}, musavir_id=bid)


async def test_baska_musavir_guc_ile_guncelleme_etkisiz(client: AsyncClient, sahip_session) -> None:
    sm = get_sessionmaker()
    a = await _register(client, sahip_session)
    b = await _register(client, sahip_session)
    aid = await _musavir_id(sahip_session, a["email"])
    bid = await _musavir_id(sahip_session, b["email"])
    async with sm() as s:
        async with s.begin():
            await baglam.musavir_baglami(s, uuid.UUID(bid))
            sonuc = await s.execute(
                text("UPDATE musavirler SET ad = 'ele-gecirildi' WHERE id = :i"), {"i": aid}
            )
            assert sonuc.rowcount == 0
    assert await _app_scalar(sm, "SELECT ad FROM musavirler WHERE id = :i", {"i": aid}, musavir_id=aid) == "Mali Musavir"


async def test_baska_musavir_adina_insert_reddedilir(sahip_session) -> None:
    sm = get_sessionmaker()
    with pytest.raises(DBAPIError):
        async with sm() as s:
            async with s.begin():
                await baglam.musavir_baglami(s, uuid.uuid4())
                await s.execute(
                    text(
                        "INSERT INTO musavirler (id, email, password_hash, ad) "
                        "VALUES (:i, :e, 'x', 'Sahte')"
                    ),
                    {"i": str(uuid.uuid4()), "e": f"sahte-{uuid.uuid4().hex[:8]}@example.com"},
                )


async def test_giris_ara_yalniz_id_dondurur(client: AsyncClient, sahip_session) -> None:
    sm = get_sessionmaker()
    m = await _register(client, sahip_session)
    mid = await _musavir_id(sahip_session, m["email"])
    assert await _app_scalar(sm, "SELECT musavir_giris_ara(:e)::text", {"e": m["email"].upper()}) == mid
    assert await _app_scalar(sm, "SELECT musavir_giris_ara(:e)::text", {"e": "yok@example.com"}) is None

    async with sahip_session() as s:
        async with s.begin():
            rettype = (
                await s.execute(
                    text("SELECT prorettype::regtype::text FROM pg_proc WHERE proname = 'musavir_giris_ara'")
                )
            ).scalar_one()
            retset = (
                await s.execute(text("SELECT proretset FROM pg_proc WHERE proname = 'musavir_giris_ara'"))
            ).scalar_one()
            secdef = (
                await s.execute(text("SELECT prosecdef FROM pg_proc WHERE proname = 'musavir_giris_ara'"))
            ).scalar_one()
            assert rettype == "uuid"
            assert retset is False
            assert secdef is True
            assert (
                await s.execute(
                    text("SELECT has_function_privilege('public', 'musavir_giris_ara(text)', 'EXECUTE')")
                )
            ).scalar_one() is False
    assert await _app_scalar(sm, "SELECT has_function_privilege('app_rw', 'musavir_giris_ara(text)', 'EXECUTE')") is True


async def test_giris_ara_hash_sutunu_dondurmez(client: AsyncClient, sahip_session) -> None:
    sm = get_sessionmaker()
    m = await _register(client, sahip_session)
    async with sm() as s:
        async with s.begin():
            with pytest.raises(DBAPIError):
                await s.execute(text("SELECT password_hash FROM musavir_giris_ara(:e)"), {"e": m["email"]})


async def test_firma_gorunumu_ad_email_gorur_hash_gormez(
    client: AsyncClient, make_tenant, sahip_session
) -> None:
    sm = get_sessionmaker()
    t = await make_tenant("sert")
    tenant_id = (await client.get("/api/auth/me", headers=t["headers"])).json()["tenant_id"]
    m = await _register(client, sahip_session, ad="Gorunur Ad")
    mid = await _musavir_id(sahip_session, m["email"])

    r = await client.post("/api/musavir-davet", json={"email": m["email"]}, headers=t["headers"])
    assert r.status_code == 201, r.text
    kod = r.json()["kod"]
    r = await client.post("/api/musavir/davetler/kabul", json={"kod": kod}, headers=m["headers"])
    assert r.status_code == 204, r.text

    rows = (
        await _app_scalar(
            sm,
            "SELECT count(*) FROM musavir_firma_gorunumu WHERE musavir_id = :i AND ad = 'Gorunur Ad' AND email = :e",
            {"i": mid, "e": m["email"]},
            tenant_id=tenant_id,
        )
    )
    assert rows == 1

    assert await _app_scalar(sm, "SELECT count(*) FROM musavir_firma_gorunumu WHERE musavir_id = :i", {"i": mid}, tenant_id=str(uuid.uuid4())) == 0

    async with sm() as s:
        async with s.begin():
            await set_tenant(s, uuid.UUID(tenant_id))
            with pytest.raises(DBAPIError):
                await s.execute(text("SELECT password_hash FROM musavir_firma_gorunumu"))

    assert await _app_scalar(sm, "SELECT count(*) FROM musavirler", tenant_id=tenant_id) == 0

    r = await client.get("/api/musavir-davet", headers=t["headers"])
    assert r.status_code == 200, r.text
    satir = [x for x in r.json() if x["email"] == m["email"]]
    assert satir and satir[0]["musavir_ad"] == "Gorunur Ad"
    assert "password_hash" not in satir[0]


async def test_musavir_akisi_rls_altinda_calisir(client: AsyncClient, sahip_session) -> None:
    email = f"akis-{uuid.uuid4().hex[:10]}@example.com"
    r = await client.post(
        "/api/musavir/auth/register",
        json={"email": email, "password": "supersecret1", "ad": "Akis"},
    )
    assert r.status_code == 201, r.text
    await _verify(sahip_session, email)

    giris = await _giris(client, email)
    headers = {"Authorization": f"Bearer {giris['access_token']}"}

    r = await client.get("/api/musavir/me", headers=headers)
    assert r.status_code == 200 and r.json()["email"] == email

    r = await client.post(
        "/api/musavir/auth/refresh",
        cookies={"erp_m_refresh": giris["refresh_token"], MUSAVIR_CSRF_CEREZ: giris["csrf"]},
        headers={"X-CSRF-Token": giris["csrf"]},
    )
    assert r.status_code == 200, r.text

    r = await client.post(
        "/api/musavir/auth/password-reset/request", json={"email": "yok-sert@example.com"}
    )
    assert r.status_code == 202

    r = await client.post("/api/musavir/auth/logout-all", headers=headers)
    assert r.status_code == 204
    r = await client.post(
        "/api/musavir/auth/refresh",
        cookies={"erp_m_refresh": giris["refresh_token"], MUSAVIR_CSRF_CEREZ: giris["csrf"]},
        headers={"X-CSRF-Token": giris["csrf"]},
    )
    assert r.status_code == 401

    r = await client.post("/api/musavir/auth/login", json={"email": email, "password": "yanlis-parola"})
    assert r.status_code == 401

    r = await client.post("/api/musavir/auth/register", json={"email": email, "password": "supersecret1", "ad": "Ikinci"})
    assert r.status_code == 201 and r.json()["mesaj"] == KAYIT_MESAJI
