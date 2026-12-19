from __future__ import annotations

import base64
import json
import re
import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest
import pytest_asyncio
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core import ratelimit
from app.core.config import Settings, get_settings
from app.core.db import get_engine, get_sessionmaker
from tests.test_musavir import (  # noqa: F401
    _accept,
    _connect,
    _h,
    _link,
    _tenant_id,
    _tenant_token,
    make_musavir,
    musavir_giris,
    musavir_yenile,
    verify_musavir_email,
)


async def _owner_scalar(sql: str, params: dict | None = None):
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        async with engine.begin() as c:
            return (await c.execute(text(sql), params or {})).scalar()
    finally:
        await engine.dispose()


def forge(payload: dict, secret: str | None = None, alg: str = "HS256") -> str:
    now = datetime.now(timezone.utc)
    body = {"iat": now, "exp": now + timedelta(minutes=10), **payload}
    return jwt.encode(body, secret or get_settings().jwt_secret, algorithm=alg)


@pytest_asyncio.fixture(scope="module")
async def ta(client):
    return await _make_tenant(client)


@pytest_asyncio.fixture(scope="module")
async def tb(client):
    return await _make_tenant(client)


async def _make_tenant(client) -> dict:
    slug = f"sec-{uuid.uuid4().hex[:10]}"
    email = f"admin@{slug}.example.com"
    resp = await client.post(
        "/api/auth/register",
        json={"tenant_name": slug, "tenant_slug": slug, "email": email, "password": "supersecret1"},
    )
    assert resp.status_code == 201, resp.text
    dogrula = await client.post("/api/dev/eposta-dogrula", json={"email": email})
    assert dogrula.status_code == 204, dogrula.text
    giris = await client.post(
        "/api/auth/login", json={"tenant_slug": slug, "email": email, "password": "supersecret1"}
    )
    assert giris.status_code == 200, giris.text
    tokens = {"access_token": giris.json()["access_token"], "refresh_token": giris.cookies.get("erp_refresh")}
    client.cookies.clear()
    return {
        "slug": slug,
        "email": email,
        "password": "supersecret1",
        "headers": _h(tokens["access_token"]),
        "tokens": tokens,
    }


@pytest_asyncio.fixture(scope="module")
async def mus(client):
    email = f"sec-m-{uuid.uuid4().hex[:10]}@example.com"
    r = await client.post(
        "/api/musavir/auth/register", json={"email": email, "password": "supersecret1", "ad": "Sec"}
    )
    assert r.status_code == 201, r.text
    await verify_musavir_email(email)
    giris = await musavir_giris(client, email)
    return {
        "email": email,
        "tokens": {"access_token": giris["access_token"], "refresh_token": giris["refresh_token"], "csrf": giris["csrf"]},
        "headers": _h(giris["access_token"]),
    }


async def _reconnect(client, t: dict, m: dict) -> str:
    link = await _connect(client, t, m)
    return link


@pytest.fixture(autouse=True)
def _reset_limiter(monkeypatch):
    ratelimit.reset_memory()
    frozen = (int(ratelimit.time.time() // 60) * 60) + 1.0
    monkeypatch.setattr(ratelimit.time, "time", lambda: frozen)


def test_secret_is_not_default_and_strong() -> None:
    secret = get_settings().jwt_secret
    assert len(secret) >= 32
    assert not secret.lower().startswith("change-me")


@pytest.mark.parametrize(
    "value",
    ["", "short", "change-me-in-production-please-32bytes", "your-secret-key-here-change-in-production", "x" * 31],
)
def test_settings_reject_weak_secret(value: str) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, jwt_secret=value)


def test_settings_require_secret(monkeypatch) -> None:
    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_settings_reject_bad_algorithm() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, jwt_secret="a" * 40, jwt_algorithm="none")


async def test_alg_none_and_wrong_secret(client, ta) -> None:
    tid = await _tenant_id(client, ta)
    uid = jwt.decode(ta["tokens"]["access_token"], get_settings().jwt_secret, algorithms=["HS256"])["sub"]
    base = {"sub": uid, "tenant_id": tid, "roles": ["admin"], "type": "access"}
    for tok in (
        jwt.encode(base, None, algorithm="none"),
        forge(base, secret="x" * 40),
        forge(base, secret="change-me-in-production-please-32bytes"),
    ):
        assert (await client.get("/api/cari", headers=_h(tok))).status_code == 401
    parts = ta["tokens"]["access_token"].split(".")
    pl = json.loads(base64.urlsafe_b64decode(parts[1] + "=="))
    pl["tenant_id"] = str(uuid.uuid4())
    newp = base64.urlsafe_b64encode(json.dumps(pl).encode()).rstrip(b"=").decode()
    tampered = ".".join([parts[0], newp, parts[2]])
    assert (await client.get("/api/cari", headers=_h(tampered))).status_code == 401


async def test_token_confusion(client, ta, mus) -> None:
    await _reconnect_if_needed(client, ta, mus)
    tt = (await _tenant_token(client, mus, ta))["Authorization"].split()[1]
    usr_refresh = ta["tokens"]["refresh_token"]
    cases = [
        (mus["headers"], "/api/cari"),
        (_h(mus["tokens"]["refresh_token"]), "/api/cari"),
        (ta["headers"], "/api/musavir/me"),
        (_h(usr_refresh), "/api/cari"),
        (_h(usr_refresh), "/api/musavir/me"),
        (_h(tt), "/api/musavir/me"),
        (_h(tt), "/api/musavir/firmalar"),
        (_h(tt), "/api/musavir-davet"),
    ]
    for h, path in cases:
        assert (await client.get(path, headers=h)).status_code in (401, 403), path
    assert (await client.post("/api/auth/refresh", json={"refresh_token": tt})).status_code != 200
    assert (await client.post("/api/auth/refresh", json={"refresh_token": mus["tokens"]["refresh_token"]})).status_code != 200
    assert (await musavir_yenile(client, usr_refresh, "deneme")).status_code == 401
    assert (await musavir_yenile(client, tt, "deneme")).status_code == 401


async def _reconnect_if_needed(client, t: dict, m: dict) -> None:
    if (await client.get("/api/musavir/ozet", headers=m["headers"])).status_code == 401:
        giris = await musavir_giris(client, m["email"])
        m["tokens"] = {"access_token": giris["access_token"], "refresh_token": giris["refresh_token"], "csrf": giris["csrf"]}
        m["headers"] = _h(giris["access_token"])
    tid = await _tenant_id(client, t)
    r = await client.post(f"/api/musavir/firmalar/{tid}/token", headers=m["headers"])
    if r.status_code != 200:
        await _reconnect(client, t, m)


async def test_cross_tenant_token(client, ta, tb, mus) -> None:
    await _reconnect_if_needed(client, ta, mus)
    bid = await _tenant_id(client, tb)
    assert (await client.post(f"/api/musavir/firmalar/{bid}/token", headers=mus["headers"])).status_code == 403
    tth = await _tenant_token(client, mus, ta)
    assert (await client.get("/api/cari", headers=tth)).status_code == 200


async def test_readonly_all_routes(client, ta, mus) -> None:
    await _reconnect_if_needed(client, ta, mus)
    tth = await _tenant_token(client, mus, ta)
    spec = (await client.get("/openapi.json")).json()
    bad = []
    for path, ops in spec["paths"].items():
        if path.startswith(("/api/musavir/", "/api/auth/", "/api/dev/")):
            continue
        if path.endswith("{tur}"):
            url = re.sub(r"\{[^}]+\}", "cari", path)
        else:
            url = re.sub(r"\{[^}]+\}", str(uuid.uuid4()), path)
        for mth in ops:
            if mth.upper() == "GET":
                continue
            r = await client.request(mth.upper(), url, headers=tth, json={})
            if r.status_code != 403:
                bad.append((mth.upper(), path, r.status_code))
    assert not bad


async def test_method_override_headers(client, ta, mus) -> None:
    await _reconnect_if_needed(client, ta, mus)
    tth = await _tenant_token(client, mus, ta)
    h = {**tth, "X-HTTP-Method-Override": "POST", "X-Method-Override": "POST"}
    assert (await client.get("/api/cari?_method=POST", headers=h)).status_code == 200
    assert (await client.request("POST", "/api/cari", headers=h, json={"ad": "x"})).status_code == 403
    assert (await client.request("PATCH", f"/api/cari/{uuid.uuid4()}", headers=h, json={})).status_code == 403


async def test_revocation_is_immediate(client, ta, mus) -> None:
    await _reconnect_if_needed(client, ta, mus)
    link = await _link_id(client, ta, mus)
    tth = await _tenant_token(client, mus, ta)
    assert (await client.get("/api/cari", headers=tth)).status_code == 200
    assert (await client.delete(f"/api/musavir-davet/{link}", headers=ta["headers"])).status_code == 204
    assert (await client.get("/api/cari", headers=tth)).status_code == 403
    assert (await client.get("/api/rapor/cari-bakiyeler", headers=tth)).status_code == 403
    tid = await _tenant_id(client, ta)
    assert (await client.post(f"/api/musavir/firmalar/{tid}/token", headers=mus["headers"])).status_code == 403
    await _reconnect(client, ta, mus)
    assert (await client.get("/api/cari", headers=tth)).status_code == 200


async def _link_id(client, t: dict, m: dict) -> str:
    rows = (await client.get("/api/musavir-davet", headers=t["headers"])).json()
    return next(x["id"] for x in rows if x["email"] == m["email"] and x["durum"] == "aktif")


async def test_revoke_other_tenant_and_nonadmin(client, ta, tb, mus) -> None:
    await _reconnect_if_needed(client, ta, mus)
    link = await _link_id(client, ta, mus)
    assert (await client.delete(f"/api/musavir-davet/{link}", headers=tb["headers"])).status_code == 404
    assert all(x["id"] != link for x in (await client.get("/api/musavir-davet", headers=tb["headers"])).json())
    fake = forge(
        {"sub": str(uuid.uuid4()), "tenant_id": await _tenant_id(client, ta), "roles": ["staff"], "type": "access"}
    )
    r = await client.post("/api/musavir-davet", headers=_h(fake), json={"email": "z@example.com"})
    assert r.status_code == 401


async def test_invite_code_flow_and_no_hijack(client, ta, tb, make_musavir) -> None:
    victim = f"victim-{uuid.uuid4().hex[:8]}@example.com"
    r = await client.post("/api/musavir-davet", json={"email": victim}, headers=ta["headers"])
    assert r.status_code == 201
    body = r.json()
    assert "musavir_id" not in body and body["kod"]
    kod = body["kod"]
    listed = (await client.get("/api/musavir-davet", headers=ta["headers"])).json()
    assert all("kod" not in x and "kod_hash" not in x and "musavir_id" not in x for x in listed)
    stored = await _owner_scalar("select kod_hash from musavir_firmalar where id=:i", {"i": body["id"]})
    assert stored and stored != kod and kod not in stored

    attacker = await make_musavir(victim)
    tid = await _tenant_id(client, ta)
    assert (await client.post(f"/api/musavir/firmalar/{tid}/token", headers=attacker["headers"])).status_code == 403
    wrong = await client.post("/api/musavir/davetler/kabul", json={"kod": "nope"}, headers=attacker["headers"])
    assert wrong.status_code == 404

    owner = await make_musavir()
    ok = await client.post("/api/musavir/davetler/kabul", json={"kod": kod}, headers=owner["headers"])
    assert ok.status_code == 204
    reuse = await client.post("/api/musavir/davetler/kabul", json={"kod": kod}, headers=attacker["headers"])
    assert reuse.status_code == 404 and reuse.json() == wrong.json()
    assert (await client.post(f"/api/musavir/firmalar/{tid}/token", headers=attacker["headers"])).status_code == 403
    assert (await client.post(f"/api/musavir/firmalar/{tid}/token", headers=owner["headers"])).status_code == 200


async def test_invite_code_expired_and_revoked(client, ta, tb, mus) -> None:
    email = f"exp-{uuid.uuid4().hex[:8]}@example.com"
    r = await client.post("/api/musavir-davet", json={"email": email}, headers=tb["headers"])
    kod, link = r.json()["kod"], r.json()["id"]
    await _owner_scalar(
        "update musavir_firmalar set kod_son_kullanma = now() - interval '1 minute' where id=:i returning id",
        {"i": link},
    )
    expired = await client.post("/api/musavir/davetler/kabul", json={"kod": kod}, headers=mus["headers"])
    assert expired.status_code == 404
    r2 = await client.post("/api/musavir-davet", json={"email": f"rev-{uuid.uuid4().hex[:8]}@example.com"}, headers=tb["headers"])
    kod2, link2 = r2.json()["kod"], r2.json()["id"]
    assert (await client.delete(f"/api/musavir-davet/{link2}", headers=tb["headers"])).status_code == 204
    revoked = await client.post("/api/musavir/davetler/kabul", json={"kod": kod2}, headers=mus["headers"])
    assert revoked.status_code == 404 and revoked.json() == expired.json()
    for lid in (link, link2):
        await client.delete(f"/api/musavir-davet/{lid}", headers=tb["headers"])


async def test_login_enumeration_same_response_and_work(client, ta, mus, monkeypatch) -> None:
    import app.core.security as sec

    calls: list[int] = []
    real = sec.bcrypt.checkpw

    def counting(pw: bytes, hashed: bytes) -> bool:
        calls.append(1)
        return real(pw, hashed)

    monkeypatch.setattr(sec.bcrypt, "checkpw", counting)

    async def probe(url: str, payload: dict) -> tuple[str, int]:
        calls.clear()
        r = await client.post(url, json=payload)
        assert r.status_code == 401
        return r.text, len(calls)

    wrong = "wrongwrong1"
    m_exist = await probe("/api/musavir/auth/login", {"email": mus["email"], "password": wrong})
    m_none = await probe("/api/musavir/auth/login", {"email": "nobody@example.com", "password": wrong})
    assert m_exist == m_none and m_exist[1] == 1
    u_real = await probe("/api/auth/login", {"tenant_slug": ta["slug"], "email": ta["email"], "password": wrong})
    u_nouser = await probe("/api/auth/login", {"tenant_slug": ta["slug"], "email": "x@example.com", "password": wrong})
    u_notenant = await probe("/api/auth/login", {"tenant_slug": "nonexistent-zz", "email": "x@example.com", "password": wrong})
    assert u_real == u_nouser == u_notenant and u_real[1] == 1


async def _kullanici_yenile(client, refresh: str, csrf: str):
    r = await client.post(
        "/api/auth/refresh",
        cookies={"erp_refresh": refresh, "erp_csrf": csrf},
        headers={"X-CSRF-Token": csrf},
    )
    client.cookies.clear()
    return r


async def test_user_refresh_rotation_and_logout_all(client) -> None:
    tc = await _make_tenant(client)
    login = await client.post(
        "/api/auth/login", json={"tenant_slug": tc["slug"], "email": tc["email"], "password": tc["password"]}
    )
    access, refresh, csrf = login.json()["access_token"], login.cookies.get("erp_refresh"), login.cookies.get("erp_csrf")
    client.cookies.clear()
    r = await _kullanici_yenile(client, refresh, csrf)
    assert r.status_code == 200 and r.json()["access_token"]
    yeni = r.cookies.get("erp_refresh")
    client.cookies.clear()
    assert (await client.post("/api/auth/logout-all", headers=_h(access))).status_code == 204
    assert (await _kullanici_yenile(client, refresh, csrf)).status_code == 401
    assert (await _kullanici_yenile(client, yeni, csrf)).status_code == 401
    fresh = await client.post(
        "/api/auth/login", json={"tenant_slug": tc["slug"], "email": tc["email"], "password": tc["password"]}
    )
    client.cookies.clear()
    assert (await _kullanici_yenile(client, fresh.cookies.get("erp_refresh"), fresh.cookies.get("erp_csrf"))).status_code == 200
    assert (await client.post("/api/auth/logout-all")).status_code == 401


async def test_musavir_refresh_rotation_and_logout_all(client, mus) -> None:
    giris = await musavir_giris(client, mus["email"])
    r = await musavir_yenile(client, giris["refresh_token"], giris["csrf"])
    assert r.status_code == 200 and r.json()["access_token"]
    yeni_refresh = r.cookies.get("erp_m_refresh")
    assert yeni_refresh and yeni_refresh != giris["refresh_token"]
    assert (await client.post("/api/musavir/auth/logout-all", headers=_h(giris["access_token"]))).status_code == 204
    assert (await musavir_yenile(client, giris["refresh_token"], giris["csrf"])).status_code == 401
    assert (await musavir_yenile(client, yeni_refresh, giris["csrf"])).status_code == 401
    fresh = await musavir_giris(client, mus["email"])
    assert (await musavir_yenile(client, fresh["refresh_token"], fresh["csrf"])).status_code == 200
    assert (await client.post("/api/musavir/auth/logout-all")).status_code == 401


async def test_rate_limit_login_and_headers(client, ta, monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    payload = {"tenant_slug": ta["slug"], "email": "rl@example.com", "password": "wrongwrong1"}
    for _ in range(ratelimit.HESAP_BASARISIZ_MUSAMAHA):
        assert (await client.post("/api/auth/login", json=payload)).status_code == 401
    blocked = await client.post("/api/auth/login", json=payload, headers={"X-Forwarded-For": "9.9.9.9"})
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) >= 1
    other = await client.post("/api/auth/login", json={**payload, "email": "rl2@example.com"})
    assert other.status_code == 401


async def test_rate_limit_register_and_invite(client, ta, monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_register_per_min", 2)
    monkeypatch.setattr(settings, "rate_limit_davet_per_min", 2)
    body = {"email": "bad", "password": "supersecret1", "ad": "x"}
    for _ in range(2):
        assert (await client.post("/api/musavir/auth/register", json={**body, "email": "dup@example.com"})).status_code in (201, 409)
    assert (await client.post("/api/musavir/auth/register", json={**body, "email": "dup@example.com"})).status_code == 429
    stats = []
    for i in range(3):
        stats.append(
            (await client.post("/api/musavir-davet", json={"email": f"rl{i}-{uuid.uuid4().hex[:6]}@example.com"}, headers=ta["headers"])).status_code
        )
    assert stats[:2] == [201, 201] and stats[2] == 429


async def test_rate_limit_ignores_untrusted_forwarded_for(client, ta, monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_login_per_min", 2)
    payload = {"tenant_slug": ta["slug"], "email": "xff@example.com", "password": "wrongwrong1"}
    codes = [
        (await client.post("/api/auth/login", json=payload, headers={"X-Forwarded-For": f"1.1.1.{i}"})).status_code
        for i in range(3)
    ]
    assert codes == [401, 401, 429]
    ratelimit.reset_memory()
    monkeypatch.setattr(settings, "trusted_proxy_count", 1)
    codes = [
        (await client.post("/api/auth/login", json=payload, headers={"X-Forwarded-For": f"8.8.8.8, 1.1.1.{i}"})).status_code
        for i in range(3)
    ]
    assert codes == [401, 401, 401]


def test_bcrypt_cost() -> None:
    from app.core.security import hash_password

    assert hash_password("x" * 10).startswith("$2b$12$")


async def test_rls_and_grants() -> None:
    async with get_sessionmaker()() as s:
        async with s.begin():
            flags = (await s.execute(text("select rolsuper, rolbypassrls from pg_roles where rolname=current_user"))).one()
            assert not flags[0] and not flags[1]
            assert (await s.execute(text("select count(*) from cariler"))).scalar() == 0


async def test_guc_leak_after_requests(client, ta, mus) -> None:
    await _reconnect_if_needed(client, ta, mus)
    assert (await client.get("/api/musavir/ozet", headers=mus["headers"])).status_code == 200
    async with get_engine().connect() as c:
        v = (await c.execute(text("select current_setting('app.tenant_id', true)"))).scalar()
        assert v in (None, "")


async def test_unauthenticated_surface(client) -> None:
    spec = (await client.get("/openapi.json")).json()
    open_eps = set()
    for path, ops in spec["paths"].items():
        url = re.sub(r"\{[^}]+\}", str(uuid.uuid4()), path.replace("{tur}", "cari"))
        for mth in ops:
            r = await client.request(mth.upper(), url, json={})
            if r.status_code not in (401, 403):
                open_eps.add((mth.upper(), path))
    allowed = {
        ("POST", "/api/auth/register"),
        ("POST", "/api/auth/login"),
        ("POST", "/api/auth/login/2fa"),
        ("POST", "/api/auth/refresh"),
        ("POST", "/api/auth/davet-kabul"),
        ("POST", "/api/musavir/auth/register"),
        ("POST", "/api/musavir/auth/login"),
        ("POST", "/api/musavir/auth/login/2fa"),
        ("POST", "/api/musavir/auth/refresh"),
        ("POST", "/api/auth/password-reset/request"),
        ("POST", "/api/auth/dogrulama-yeniden-gonder"),
        ("POST", "/api/musavir/auth/dogrulama-yeniden-gonder"),
        ("POST", "/api/dev/eposta-dogrula"),
        ("POST", "/api/auth/password-reset/confirm"),
        ("POST", "/api/auth/verify-email/confirm"),
        ("POST", "/api/musavir/auth/password-reset/request"),
        ("POST", "/api/musavir/auth/password-reset/confirm"),
        ("POST", "/api/musavir/auth/verify-email/confirm"),
        ("GET", "/health"),
        ("GET", "/health/detay"),
        ("GET", "/api/goc/sablon/{tur}"),
    }
    assert open_eps <= allowed, open_eps - allowed
