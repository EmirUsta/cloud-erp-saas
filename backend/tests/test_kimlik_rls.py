from __future__ import annotations

from tests.conftest import musavir_eposta_dogrula
from tests.test_musavir import musavir_giris

import hashlib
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
from app.core.roller import ROLLER
from app.modules.identity import baglam, email_tokens


@pytest_asyncio.fixture
async def yonetici_session() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


async def _me(client: AsyncClient, t: dict) -> dict:
    resp = await client.get("/api/auth/me", headers=t["headers"])
    assert resp.status_code == 200, resp.text
    return resp.json()


def _sha(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


async def _scalar(sm: async_sessionmaker[AsyncSession], tenant_id: uuid.UUID | None, sql: str, params: dict | None = None):
    async with sm() as s:
        async with s.begin():
            if tenant_id is not None:
                await set_tenant(s, tenant_id)
            return (await s.execute(text(sql), params or {})).scalar()


async def test_tenant_a_cannot_read_b_users_or_roles(client, make_tenant) -> None:
    a = await make_tenant("a")
    b = await make_tenant("b")
    ma, mb = await _me(client, a), await _me(client, b)
    tid_a, tid_b = uuid.UUID(ma["tenant_id"]), uuid.UUID(mb["tenant_id"])
    sm = get_sessionmaker()
    assert await _scalar(sm, tid_a, "SELECT count(*) FROM users WHERE id = :u", {"u": mb["id"]}) == 0
    assert await _scalar(sm, tid_a, "SELECT count(*) FROM users") == 1
    assert await _scalar(sm, tid_a, "SELECT count(*) FROM roles WHERE tenant_id = :t", {"t": tid_b}) == 0
    assert await _scalar(sm, tid_a, "SELECT count(*) FROM roles") == len(ROLLER)
    assert await _scalar(sm, tid_a, "SELECT count(*) FROM user_roles WHERE user_id = :u", {"u": mb["id"]}) == 0
    assert await _scalar(sm, tid_a, "SELECT count(*) FROM user_roles WHERE user_id = :u", {"u": ma["id"]}) == 1


async def test_tenant_a_cannot_update_b_users_or_roles(client, make_tenant, yonetici_session) -> None:
    a = await make_tenant("a")
    b = await make_tenant("b")
    ma, mb = await _me(client, a), await _me(client, b)
    tid_a, tid_b = uuid.UUID(ma["tenant_id"]), uuid.UUID(mb["tenant_id"])
    sm = get_sessionmaker()
    async with sm() as s:
        async with s.begin():
            await set_tenant(s, tid_a)
            r1 = await s.execute(
                text("UPDATE users SET full_name = 'hacked', is_active = false WHERE id = :u"), {"u": mb["id"]}
            )
            r2 = await s.execute(
                text("UPDATE roles SET name = 'hacked' WHERE tenant_id = :t"), {"t": tid_b}
            )
            r3 = await s.execute(
                text("DELETE FROM user_roles WHERE user_id = :u"), {"u": mb["id"]}
            )
            assert r1.rowcount == 0 and r2.rowcount == 0 and r3.rowcount == 0
    assert await _scalar(yonetici_session, None, "SELECT full_name FROM users WHERE id = :u", {"u": mb["id"]}) is None
    assert await _scalar(yonetici_session, None, "SELECT is_active FROM users WHERE id = :u", {"u": mb["id"]}) is True
    assert await _scalar(yonetici_session, None, "SELECT count(*) FROM user_roles WHERE user_id = :u", {"u": mb["id"]}) == 1
    assert (await client.get("/api/auth/me", headers=b["headers"])).status_code == 200


async def test_tenant_a_cannot_insert_rows_into_b(client, make_tenant) -> None:
    a = await make_tenant("a")
    b = await make_tenant("b")
    ma, mb = await _me(client, a), await _me(client, b)
    tid_a, tid_b = uuid.UUID(ma["tenant_id"]), uuid.UUID(mb["tenant_id"])
    sm = get_sessionmaker()
    role_a = await _scalar(sm, tid_a, "SELECT id FROM roles WHERE name = 'yonetici'")
    with pytest.raises(DBAPIError):
        async with sm() as s:
            async with s.begin():
                await set_tenant(s, tid_a)
                await s.execute(
                    text("INSERT INTO user_roles (user_id, role_id) VALUES (:u, :r)"),
                    {"u": mb["id"], "r": role_a},
                )
    with pytest.raises(DBAPIError):
        async with sm() as s:
            async with s.begin():
                await set_tenant(s, tid_a)
                await s.execute(
                    text("INSERT INTO roles (id, tenant_id, name) VALUES (gen_random_uuid(), :t, 'x')"),
                    {"t": tid_b},
                )


async def test_no_tenant_context_sees_no_identity_rows(client, make_tenant) -> None:
    a = await make_tenant("a")
    ma = await _me(client, a)
    sm = get_sessionmaker()
    for tablo in ("users", "roles", "user_roles", "mfa_kurtarma_kodlari", "email_tokenlari", "musavir_firmalar"):
        assert await _scalar(sm, None, f"SELECT count(*) FROM {tablo}") == 0, tablo
    assert await _scalar(sm, None, "SELECT count(*) FROM users WHERE id = :u", {"u": ma["id"]}) == 0


async def test_cross_tenant_password_hash_unreachable(client, make_tenant, yonetici_session) -> None:
    a = await make_tenant("a")
    b = await make_tenant("b")
    ma, mb = await _me(client, a), await _me(client, b)
    tid_a = uuid.UUID(ma["tenant_id"])
    hash_b = await _scalar(yonetici_session, None, "SELECT password_hash FROM users WHERE id = :u", {"u": mb["id"]})
    assert hash_b
    sm = get_sessionmaker()
    assert await _scalar(sm, tid_a, "SELECT count(*) FROM users WHERE password_hash = :h", {"h": hash_b}) == 0
    assert await _scalar(sm, tid_a, "SELECT count(*) FROM users WHERE id = :u", {"u": mb["id"]}) == 0
    assert await _scalar(sm, None, "SELECT count(*) FROM users WHERE password_hash = :h", {"h": hash_b}) == 0


async def _issue_reset_token(tenant_id: uuid.UUID, user_id: str) -> str:
    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, tenant_id)
            return await email_tokens.issue(
                s, email_tokens.KIND_USER, uuid.UUID(user_id), email_tokens.RESET_PASSWORD
            )


async def test_token_hash_exposes_only_its_own_row(client, make_tenant, yonetici_session) -> None:
    a = await make_tenant("a")
    b = await make_tenant("b")
    ma, mb = await _me(client, a), await _me(client, b)
    raw_b = await _issue_reset_token(uuid.UUID(mb["tenant_id"]), mb["id"])
    await _issue_reset_token(uuid.UUID(ma["tenant_id"]), ma["id"])
    sm = get_sessionmaker()

    async with sm() as s:
        async with s.begin():
            await baglam.guc_ayarla(s, baglam.EMAIL_TOKEN_GUC, _sha(raw_b))
            rows = (await s.execute(text("SELECT subject_id FROM email_tokenlari"))).all()
            assert [str(r[0]) for r in rows] == [mb["id"]]
            assert (await s.execute(text("SELECT count(*) FROM users"))).scalar_one() == 0

    async with sm() as s:
        async with s.begin():
            await baglam.guc_ayarla(s, baglam.EMAIL_TOKEN_GUC, _sha("yanlis-token"))
            assert (await s.execute(text("SELECT count(*) FROM email_tokenlari"))).scalar_one() == 0


async def test_token_binding_blocks_foreign_user_row(client, make_tenant, yonetici_session) -> None:
    a = await make_tenant("a")
    b = await make_tenant("b")
    ma, mb = await _me(client, a), await _me(client, b)
    raw_b = await _issue_reset_token(uuid.UUID(mb["tenant_id"]), mb["id"])
    sm = get_sessionmaker()

    async with sm() as s:
        async with s.begin():
            await baglam.guc_ayarla(s, baglam.EMAIL_TOKEN_GUC, _sha(raw_b))
            assert (await s.execute(text("SELECT kimlik_token_bagli(:u)"), {"u": mb["id"]})).scalar_one() is True
            assert (await s.execute(text("SELECT kimlik_token_bagli(:u)"), {"u": ma["id"]})).scalar_one() is False

    async with sm() as s:
        async with s.begin():
            await baglam.guc_ayarla(s, baglam.EMAIL_TOKEN_GUC, _sha(raw_b))
            await baglam.guc_ayarla(s, baglam.EMAIL_SUBJECT_USER_GUC, ma["id"])
            assert (await s.execute(text("SELECT count(*) FROM users"))).scalar_one() == 0
            hashes = (await s.execute(text("SELECT password_hash FROM users WHERE id = :u"), {"u": ma["id"]})).all()
            assert hashes == []

    async with sm() as s:
        async with s.begin():
            await baglam.guc_ayarla(s, baglam.EMAIL_TOKEN_GUC, _sha(raw_b))
            await baglam.guc_ayarla(s, baglam.EMAIL_SUBJECT_USER_GUC, mb["id"])
            ids = (await s.execute(text("SELECT id::text FROM users"))).scalars().all()
            assert ids == [mb["id"]]


async def test_kimlik_token_bagli_not_callable_by_public(yonetici_session) -> None:
    async with yonetici_session() as s:
        async with s.begin():
            assert (
                await s.execute(
                    text("SELECT has_function_privilege('app_rw', 'kimlik_token_bagli(uuid)', 'EXECUTE')")
                )
            ).scalar_one() is True
            assert (
                await s.execute(
                    text("SELECT has_function_privilege('public', 'kimlik_token_bagli(uuid)', 'EXECUTE')")
                )
            ).scalar_one() is False


async def test_password_reset_with_foreign_token_changes_nothing(client, make_tenant, yonetici_session) -> None:
    a = await make_tenant("a")
    b = await make_tenant("b")
    ma, mb = await _me(client, a), await _me(client, b)
    raw_b = await _issue_reset_token(uuid.UUID(mb["tenant_id"]), mb["id"])
    hash_a_before = await _scalar(yonetici_session, None, "SELECT password_hash FROM users WHERE id = :u", {"u": ma["id"]})

    ok = await client.post(
        "/api/auth/password-reset/confirm", json={"token": raw_b, "new_password": "yeniparola123"}
    )
    assert ok.status_code == 204, ok.text
    assert (
        await client.post(
            "/api/auth/login", json={"tenant_slug": b["slug"], "email": b["email"], "password": "yeniparola123"}
        )
    ).status_code == 200
    assert (
        await client.post(
            "/api/auth/login", json={"tenant_slug": a["slug"], "email": a["email"], "password": a["password"]}
        )
    ).status_code == 200
    assert await _scalar(yonetici_session, None, "SELECT password_hash FROM users WHERE id = :u", {"u": ma["id"]}) == hash_a_before
    assert (
        await client.post("/api/auth/password-reset/confirm", json={"token": raw_b, "new_password": "baskaparola1"})
    ).status_code == 400


async def test_musavir_firm_links_are_scoped(client, make_tenant, yonetici_session) -> None:
    a = await make_tenant("a")
    b = await make_tenant("b")
    ma = await _me(client, a)
    tid_a, tid_b = uuid.UUID(ma["tenant_id"]), uuid.UUID((await _me(client, b))["tenant_id"])
    m1 = uuid.uuid4()
    m2 = uuid.uuid4()
    async with yonetici_session() as s:
        async with s.begin():
            for mid in (m1, m2):
                await s.execute(
                    text(
                        "INSERT INTO musavirler (id, email, password_hash, ad, token_version) "
                        "VALUES (:i, :e, 'x', 'M', 0)"
                    ),
                    {"i": mid, "e": f"m-{mid.hex[:10]}@example.com"},
                )
    link_id = uuid.uuid4()
    kod_hash = _sha(f"kod-{link_id}")
    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, tid_a)
            await s.execute(
                text(
                    "INSERT INTO musavir_firmalar (id, musavir_id, email, tenant_id, durum, kod_hash, kod_son_kullanma) "
                    "VALUES (:i, :m, :e, :t, 'aktif', NULL, NULL)"
                ),
                {"i": link_id, "m": m1, "e": f"l-{link_id.hex[:8]}@example.com", "t": tid_a},
            )
            davet_id = uuid.uuid4()
            await s.execute(
                text(
                    "INSERT INTO musavir_firmalar (id, musavir_id, email, tenant_id, durum, kod_hash, kod_son_kullanma) "
                    "VALUES (:i, NULL, :e, :t, 'davet', :h, now() + interval '1 day')"
                ),
                {"i": davet_id, "e": f"d-{davet_id.hex[:8]}@example.com", "t": tid_a, "h": kod_hash},
            )

    sm = get_sessionmaker()
    assert await _scalar(sm, None, "SELECT count(*) FROM musavir_firmalar WHERE id = :i", {"i": link_id}) == 0
    async with sm() as s:
        async with s.begin():
            await baglam.musavir_baglami(s, m1)
            assert (await s.execute(text("SELECT count(*) FROM musavir_firmalar WHERE id = :i"), {"i": link_id})).scalar_one() == 1
            assert (await s.execute(text("SELECT count(*) FROM musavir_firmalar WHERE id = :i"), {"i": davet_id})).scalar_one() == 0
    async with sm() as s:
        async with s.begin():
            await baglam.musavir_baglami(s, m2)
            assert (await s.execute(text("SELECT count(*) FROM musavir_firmalar WHERE id = :i"), {"i": link_id})).scalar_one() == 0
            upd = await s.execute(text("UPDATE musavir_firmalar SET durum = 'iptal' WHERE id = :i"), {"i": link_id})
            assert upd.rowcount == 0
    async with sm() as s:
        async with s.begin():
            await baglam.musavir_davet_baglami(s, kod_hash)
            assert (await s.execute(text("SELECT count(*) FROM musavir_firmalar WHERE id = :i"), {"i": davet_id})).scalar_one() == 1
            assert (await s.execute(text("SELECT count(*) FROM musavir_firmalar WHERE id = :i"), {"i": link_id})).scalar_one() == 0
    async with sm() as s:
        async with s.begin():
            await set_tenant(s, tid_b)
            assert (await s.execute(text("SELECT count(*) FROM musavir_firmalar"))).scalar_one() == 0
            with pytest.raises(DBAPIError):
                await s.execute(
                    text("INSERT INTO musavir_firmalar (id, email, tenant_id, durum) VALUES (gen_random_uuid(), 'z@example.com', :t, 'davet')"),
                    {"t": tid_a},
                )


async def test_musavir_invite_flow_end_to_end(client, make_tenant, yonetici_session) -> None:
    firma = await make_tenant("firma")
    email = f"mus-{uuid.uuid4().hex[:8]}@example.com"
    davet = await client.post("/api/musavir-davet", json={"email": email}, headers=firma["headers"])
    assert davet.status_code == 201, davet.text
    kod = davet.json()["kod"]

    reg = await client.post(
        "/api/musavir/auth/register", json={"email": email, "password": "supersecret1", "ad": "Müşavir"}
    )
    assert reg.status_code == 201, reg.text
    await musavir_eposta_dogrula(email)
    giris = await musavir_giris(client, email)
    mus_headers = {"Authorization": f"Bearer {giris['access_token']}"}

    assert (await client.get("/api/musavir/firmalar", headers=mus_headers)).json() == []
    kabul = await client.post("/api/musavir/davetler/kabul", json={"kod": kod}, headers=mus_headers)
    assert kabul.status_code == 204, kabul.text
    firmalar = (await client.get("/api/musavir/firmalar", headers=mus_headers)).json()
    assert [f["tenant_id"] for f in firmalar] == [(await _me(client, firma))["tenant_id"]]
    token = await client.post(f"/api/musavir/firmalar/{firmalar[0]['tenant_id']}/token", headers=mus_headers)
    assert token.status_code == 200, token.text
    listing = (await client.get("/api/musavir-davet", headers=firma["headers"])).json()
    assert any(x["email"] == email and x["durum"] == "aktif" for x in listing)
