from __future__ import annotations

import hashlib
import re
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

import app.core.email as email_mod
from app.core import ratelimit
from app.core.config import Settings, get_settings
from app.core.email import ConsoleEmailSender, SmtpEmailSender, build_sender
from app.modules.identity import email_tokens
from app.modules.musavir import service as musavir_service
from tests.conftest import cerez_degeri, musavir_eposta_dogrula, yenileme_basliklari
from tests.test_musavir import (  # noqa: F401
    MUSAVIR_CEREZ,
    _h,
    make_musavir,
    musavir_giris,
    musavir_yenile,
)

TOKEN_RE = re.compile(r"token=([A-Za-z0-9_\-]+)")
VERIFY_SUBJECT = "E-posta adresinizi doğrulayın"
RESET_SUBJECT = "Parola sıfırlama"


class RecordingSender:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str]] = []
        self.fail = False

    async def send(self, to: str, subject: str, body_text: str) -> None:
        if self.fail:
            raise RuntimeError("smtp down")
        self.sent.append((to, subject, body_text))

    def token(self, to: str, subject: str) -> str:
        for rcpt, subj, body in reversed(self.sent):
            if rcpt == to and subj == subject:
                return TOKEN_RE.search(body).group(1)
        raise AssertionError(f"no mail {subject!r} for {to}")

    def count(self, to: str) -> int:
        return sum(1 for rcpt, _, _ in self.sent if rcpt == to)


@pytest.fixture(autouse=True)
def mails(monkeypatch) -> RecordingSender:
    rec = RecordingSender()
    monkeypatch.setattr(email_mod, "_sender", rec)
    ratelimit.reset_memory()
    return rec


def _settings_patch(monkeypatch, **values) -> None:
    for key, value in values.items():
        monkeypatch.setattr(get_settings(), key, value)


async def _kayit(client, mails: RecordingSender) -> dict:
    slug = f"ed-{uuid.uuid4().hex[:10]}"
    email = f"u-{uuid.uuid4().hex[:8]}@{slug}.example.com"
    r = await client.post(
        "/api/auth/register",
        json={"tenant_name": slug, "tenant_slug": slug, "email": email, "password": "supersecret1"},
    )
    assert r.status_code == 201, r.text
    assert r.json() == {"mesaj": "Kayıt alındı. E-posta adresinize gönderilen bağlantıyla hesabınızı doğrulayın."}
    return {"slug": slug, "email": email}


async def _register_user(client, mails: RecordingSender) -> dict:
    t = await _kayit(client, mails)
    token = mails.token(t["email"], VERIFY_SUBJECT)
    assert (await client.post("/api/auth/verify-email/confirm", json={"token": token})).status_code == 204
    giris = await client.post(
        "/api/auth/login",
        json={"tenant_slug": t["slug"], "email": t["email"], "password": "supersecret1"},
    )
    assert giris.status_code == 200, giris.text
    access = giris.json()["access_token"]
    t.update(
        tokens={"access_token": access},
        headers=_h(access),
        refresh=cerez_degeri(giris, "erp_refresh"),
        csrf=cerez_degeri(giris, "erp_csrf"),
    )
    return t


async def _register_musavir(client, email: str | None = None, verified: bool = True) -> dict:
    email = email or f"m-{uuid.uuid4().hex[:10]}@example.com"
    r = await client.post(
        "/api/musavir/auth/register",
        json={"email": email, "password": "supersecret1", "ad": "Ed Musavir"},
    )
    assert r.status_code == 201, r.text
    if not verified:
        return {"email": email, "refresh": None, "csrf": None, "headers": _h(await _dogrulamasiz_erisim(email))}
    await musavir_eposta_dogrula(email)
    giris = await musavir_giris(client, email)
    return {
        "email": email,
        "refresh": giris["refresh_token"],
        "csrf": giris["csrf"],
        "headers": _h(giris["access_token"]),
    }


async def _dogrulamasiz_erisim(email: str) -> str:
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        async with engine.begin() as c:
            satir = (
                await c.execute(
                    text("SELECT id, token_version FROM musavirler WHERE email = :e"), {"e": email.lower()}
                )
            ).one()
    finally:
        await engine.dispose()
    return musavir_service.issue_access_token(satir.id, satir.token_version)


async def _db_scalar(sql: str, params: dict | None = None):
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        async with engine.begin() as c:
            return (await c.execute(text(sql), params or {})).scalar()
    finally:
        await engine.dispose()


def test_console_backend_rejected_in_production() -> None:
    secret = "a" * 40
    with pytest.raises(ValidationError):
        Settings(_env_file=None, cerez_secure=True, jwt_secret=secret, email_backend="console", app_env="production")
    with pytest.raises(RuntimeError):
        ConsoleEmailSender(
            Settings(_env_file=None, cerez_secure=True, jwt_secret=secret, email_backend="disabled", app_env="test")
        )
    ConsoleEmailSender(
        Settings(_env_file=None, cerez_secure=True, jwt_secret=secret, email_backend="console", app_env="development")
    )


def test_smtp_backend_requires_host_and_from() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, cerez_secure=True, jwt_secret="a" * 40, email_backend="smtp")
    s = Settings(
        _env_file=None,
        cerez_secure=True,
        jwt_secret="a" * 40,
        email_backend="smtp",
        smtp_host="smtp.example.com",
        smtp_from="noreply@example.com",
        database_url="postgresql+asyncpg://erp_sahip:Xq9vL2mR7tN4kP8w@db:5432/erp",
        database_url_app="postgresql+asyncpg://app_rw:Hk3pZ8sQ2wE6rT1y@db:5432/erp",
        app_db_password="Hk3pZ8sQ2wE6rT1y",
        database_url_worker="postgresql+asyncpg://isci_rw:Mz7bN4cV9xL2qW5e@db:5432/erp",
        isci_db_password="Mz7bN4cV9xL2qW5e",
        redis_url="redis://:parola@redis:6379/0",
    )
    assert isinstance(build_sender(s), SmtpEmailSender)


async def test_smtp_sender_starttls_then_login(monkeypatch) -> None:
    calls: list = []

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            calls.append(("connect", host, port))

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def starttls(self, context):
            calls.append(("starttls",))

        def login(self, user, password):
            calls.append(("login", user))

        def send_message(self, msg):
            calls.append(("send", msg["To"], msg["Subject"]))

    monkeypatch.setattr(email_mod.smtplib, "SMTP", FakeSMTP)
    s = Settings(
        _env_file=None,
        cerez_secure=True,
        jwt_secret="a" * 40,
        email_backend="smtp",
        smtp_host="smtp.example.com",
        smtp_port=587,
        smtp_user="u",
        smtp_password="p",
        smtp_from="noreply@example.com",
        database_url="postgresql+asyncpg://erp_sahip:Xq9vL2mR7tN4kP8w@db:5432/erp",
        database_url_app="postgresql+asyncpg://app_rw:Hk3pZ8sQ2wE6rT1y@db:5432/erp",
        app_db_password="Hk3pZ8sQ2wE6rT1y",
        database_url_worker="postgresql+asyncpg://isci_rw:Mz7bN4cV9xL2qW5e@db:5432/erp",
        isci_db_password="Mz7bN4cV9xL2qW5e",
        redis_url="redis://:parola@redis:6379/0",
    )
    await SmtpEmailSender(s).send("x@example.com", "Konu", "govde")
    assert calls == [
        ("connect", "smtp.example.com", 587),
        ("starttls",),
        ("login", "u"),
        ("send", "x@example.com", "Konu"),
    ]


async def test_register_sends_verify_mail_and_failure_does_not_block(client, mails) -> None:
    t = await _kayit(client, mails)
    assert mails.count(t["email"]) == 1
    assert mails.token(t["email"], VERIFY_SUBJECT)

    mails.fail = True
    slug = f"ed-{uuid.uuid4().hex[:10]}"
    r = await client.post(
        "/api/auth/register",
        json={"tenant_name": slug, "tenant_slug": slug, "email": f"f@{slug}.example.com", "password": "supersecret1"},
    )
    assert r.status_code == 201, r.text
    mails.fail = False

    r = await client.post(
        "/api/musavir/auth/register",
        json={"email": f"fail-{uuid.uuid4().hex[:8]}@example.com", "password": "supersecret1", "ad": "A"},
    )
    assert r.status_code == 201, r.text


async def test_me_reports_email_verified(client, mails) -> None:
    t = await _kayit(client, mails)
    giris = await client.post(
        "/api/auth/login",
        json={"tenant_slug": t["slug"], "email": t["email"], "password": "supersecret1"},
    )
    assert giris.status_code == 403
    assert giris.json() == {"detail": "E-posta adresiniz doğrulanmadı", "kod": "eposta_dogrulanmadi"}
    token = mails.token(t["email"], VERIFY_SUBJECT)
    assert (await client.post("/api/auth/verify-email/confirm", json={"token": token})).status_code == 204
    assert (await client.post("/api/auth/verify-email/confirm", json={"token": token})).status_code == 400
    giris = await client.post(
        "/api/auth/login",
        json={"tenant_slug": t["slug"], "email": t["email"], "password": "supersecret1"},
    )
    assert giris.status_code == 200
    me = (await client.get("/api/auth/me", headers=_h(giris.json()["access_token"]))).json()
    assert me["email_verified"] is True


async def test_dogrulanmamis_kullanici_firma_erisimi_alamaz(client, mails) -> None:
    t = await _kayit(client, mails)
    giris = await client.post(
        "/api/auth/login",
        json={"tenant_slug": t["slug"], "email": t["email"], "password": "supersecret1"},
    )
    assert giris.status_code == 403
    assert giris.json()["kod"] == "eposta_dogrulanmadi"
    yenile = await client.post(
        "/api/auth/refresh", headers=yenileme_basliklari({"refresh": "yok", "csrf": "yok"}, refresh="yok")
    )
    assert yenile.status_code == 401


async def test_token_stored_only_as_hash(client, mails) -> None:
    t = await _kayit(client, mails)
    await client.post(
        "/api/auth/password-reset/request",
        json={"tenant_slug": t["slug"], "email": t["email"]},
    )
    raw = mails.token(t["email"], RESET_SUBJECT)
    digest = hashlib.sha256(raw.encode()).hexdigest()
    assert await _db_scalar(
        "SELECT count(*) FROM email_tokenlari WHERE token_hash = :h", {"h": digest}
    ) == 1
    assert await _db_scalar(
        "SELECT count(*) FROM email_tokenlari WHERE token_hash = :h", {"h": raw}
    ) == 0


async def test_user_password_reset_single_use_and_revokes_refresh(client, mails) -> None:
    t = await _register_user(client, mails)
    old_refresh = t["refresh"]
    r = await client.post(
        "/api/auth/password-reset/request",
        json={"tenant_slug": t["slug"], "email": t["email"]},
    )
    assert r.status_code == 202
    token = mails.token(t["email"], RESET_SUBJECT)

    r = await client.post(
        "/api/auth/password-reset/confirm", json={"token": token, "new_password": "newpassword1"}
    )
    assert r.status_code == 204, r.text
    again = await client.post(
        "/api/auth/password-reset/confirm", json={"token": token, "new_password": "otherpassword1"}
    )
    assert again.status_code == 400

    assert (
        await client.post("/api/auth/refresh", headers=yenileme_basliklari(t, refresh=old_refresh))
    ).status_code == 401
    login = await client.post(
        "/api/auth/login",
        json={"tenant_slug": t["slug"], "email": t["email"], "password": "newpassword1"},
    )
    assert login.status_code == 200, login.text


async def test_reset_request_same_response_for_unknown_account(client, mails) -> None:
    t = await _kayit(client, mails)
    known = await client.post(
        "/api/auth/password-reset/request", json={"tenant_slug": t["slug"], "email": t["email"]}
    )
    unknown = await client.post(
        "/api/auth/password-reset/request",
        json={"tenant_slug": t["slug"], "email": f"yok-{uuid.uuid4().hex[:6]}@example.com"},
    )
    ghost_tenant = await client.post(
        "/api/auth/password-reset/request",
        json={"tenant_slug": "yok-tenant-" + uuid.uuid4().hex[:6], "email": t["email"]},
    )
    assert known.status_code == unknown.status_code == ghost_tenant.status_code == 202
    assert known.json() == unknown.json() == ghost_tenant.json()
    assert mails.count(t["email"]) == 2
    assert all(rcpt == t["email"] for rcpt, _, _ in mails.sent[1:])


async def test_reset_cooldown_keeps_active_token(client, mails) -> None:
    t = await _kayit(client, mails)
    for _ in range(2):
        r = await client.post(
            "/api/auth/password-reset/request", json={"tenant_slug": t["slug"], "email": t["email"]}
        )
        assert r.status_code == 202
    tokens = [TOKEN_RE.search(b).group(1) for r, s, b in mails.sent if s == RESET_SUBJECT]
    assert len(tokens) == 1
    assert (
        await client.post("/api/auth/password-reset/confirm", json={"token": tokens[0], "new_password": "abcdefgh12"})
    ).status_code == 204


async def test_expired_token_rejected(client, mails, monkeypatch) -> None:
    t = await _kayit(client, mails)
    await client.post(
        "/api/auth/password-reset/request", json={"tenant_slug": t["slug"], "email": t["email"]}
    )
    token = mails.token(t["email"], RESET_SUBJECT)
    later = datetime.now(timezone.utc) + timedelta(minutes=get_settings().email_token_minutes + 1)
    monkeypatch.setattr(email_tokens, "_now", lambda: later)
    r = await client.post(
        "/api/auth/password-reset/confirm", json={"token": token, "new_password": "abcdefgh12"}
    )
    assert r.status_code == 400
    assert r.json()["detail"] == "Invalid or expired token"


async def test_invalid_token_same_error(client) -> None:
    r = await client.post(
        "/api/auth/password-reset/confirm", json={"token": "nope-" + uuid.uuid4().hex, "new_password": "abcdefgh12"}
    )
    assert r.status_code == 400
    assert r.json()["detail"] == "Invalid or expired token"


async def test_change_password_user(client, mails) -> None:
    t = await _register_user(client, mails)
    old_refresh = t["refresh"]
    bad = await client.post(
        "/api/auth/change-password",
        json={"old_password": "wrongpass1", "new_password": "newpassword1"},
        headers=t["headers"],
    )
    assert bad.status_code == 400
    ok = await client.post(
        "/api/auth/change-password",
        json={"old_password": "supersecret1", "new_password": "newpassword1"},
        headers=t["headers"],
    )
    assert ok.status_code == 200, ok.text
    assert (
        await client.post("/api/auth/refresh", headers=yenileme_basliklari(t, refresh=old_refresh))
    ).status_code == 401
    fresh_refresh = cerez_degeri(ok, "erp_refresh")
    fresh_csrf = cerez_degeri(ok, "erp_csrf")
    assert (await client.get("/api/auth/me", headers=_h(ok.json()["access_token"]))).status_code == 200
    assert (
        await client.post(
            "/api/auth/refresh",
            headers=yenileme_basliklari(t, refresh=fresh_refresh, csrf=fresh_csrf),
        )
    ).status_code == 200
    assert (
        await client.post(
            "/api/auth/login",
            json={"tenant_slug": t["slug"], "email": t["email"], "password": "supersecret1"},
        )
    ).status_code == 401


async def test_musavir_change_password(client, mails) -> None:
    m = await _register_musavir(client)
    old_refresh = m["refresh"]
    bad = await client.post(
        "/api/musavir/auth/change-password",
        json={"old_password": "wrongpass1", "new_password": "newpassword1"},
        headers=m["headers"],
    )
    assert bad.status_code == 400
    ok = await client.post(
        "/api/musavir/auth/change-password",
        json={"old_password": "supersecret1", "new_password": "newpassword1"},
        headers=m["headers"],
    )
    assert ok.status_code == 200, ok.text
    assert (await musavir_yenile(client, old_refresh, m["csrf"])).status_code == 401
    assert (await musavir_yenile(client, ok.cookies.get(MUSAVIR_CEREZ), m["csrf"])).status_code == 200
    assert (
        await client.post("/api/musavir/auth/login", json={"email": m["email"], "password": "supersecret1"})
    ).status_code == 401


async def test_musavir_password_reset_flow(client, mails) -> None:
    m = await _register_musavir(client)
    old_refresh = m["refresh"]
    known = await client.post("/api/musavir/auth/password-reset/request", json={"email": m["email"]})
    unknown = await client.post(
        "/api/musavir/auth/password-reset/request", json={"email": f"yok-{uuid.uuid4().hex[:6]}@example.com"}
    )
    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()
    token = mails.token(m["email"], RESET_SUBJECT)
    assert (
        await client.post(
            "/api/musavir/auth/password-reset/confirm", json={"token": token, "new_password": "newpassword1"}
        )
    ).status_code == 204
    assert (
        await client.post(
            "/api/musavir/auth/password-reset/confirm", json={"token": token, "new_password": "otherpassword1"}
        )
    ).status_code == 400
    assert (await musavir_yenile(client, old_refresh, m["csrf"])).status_code == 401
    assert (
        await client.post("/api/musavir/auth/login", json={"email": m["email"], "password": "newpassword1"})
    ).status_code == 200


async def test_musavir_password_reset_expired_token(client, mails, monkeypatch) -> None:
    m = await _register_musavir(client)
    await client.post("/api/musavir/auth/password-reset/request", json={"email": m["email"]})
    token = mails.token(m["email"], RESET_SUBJECT)
    later = datetime.now(timezone.utc) + timedelta(minutes=get_settings().email_token_minutes + 1)
    monkeypatch.setattr(email_tokens, "_now", lambda: later)
    r = await client.post(
        "/api/musavir/auth/password-reset/confirm", json={"token": token, "new_password": "abcdefgh12"}
    )
    assert r.status_code == 400


async def test_unverified_musavir_blocked_from_kabul_and_firma_token(client, mails) -> None:
    t = await _register_user(client, mails)
    m = await _register_musavir(client, verified=False)
    r = await client.post("/api/musavir-davet", json={"email": m["email"]}, headers=t["headers"])
    assert r.status_code == 201, r.text
    kod = r.json()["kod"]
    tid = (
        await client.get("/api/auth/me", headers=t["headers"])
    ).json()["tenant_id"]

    kabul = await client.post("/api/musavir/davetler/kabul", json={"kod": kod}, headers=m["headers"])
    assert kabul.status_code == 403
    assert kabul.json()["detail"] == "email not verified"
    tok = await client.post(f"/api/musavir/firmalar/{tid}/token", headers=m["headers"])
    assert tok.status_code == 403
    assert tok.json()["detail"] == "email not verified"
    assert (await client.get("/api/musavir/me", headers=m["headers"])).json()["email_verified"] is False

    assert (await client.post("/api/musavir/auth/verify-email/request", headers=m["headers"])).status_code == 202
    vtoken = mails.token(m["email"], VERIFY_SUBJECT)
    assert (
        await client.post("/api/musavir/auth/verify-email/confirm", json={"token": vtoken})
    ).status_code == 204
    assert (await client.get("/api/musavir/me", headers=m["headers"])).json()["email_verified"] is True

    kabul = await client.post("/api/musavir/davetler/kabul", json={"kod": kod}, headers=m["headers"])
    assert kabul.status_code == 204, kabul.text
    tok = await client.post(f"/api/musavir/firmalar/{tid}/token", headers=m["headers"])
    assert tok.status_code == 200, tok.text


async def test_musavir_verify_request_noop_when_verified(client, make_musavir) -> None:
    m = await make_musavir()
    r = await client.post("/api/musavir/auth/verify-email/request", headers=m["headers"])
    assert r.status_code == 202


async def test_musavir_verify_confirm_invalid_token(client) -> None:
    r = await client.post("/api/musavir/auth/verify-email/confirm", json={"token": "abc"})
    assert r.status_code == 400


async def test_verify_request_requires_auth(client) -> None:
    assert (await client.post("/api/auth/verify-email/request")).status_code == 401
    assert (await client.post("/api/musavir/auth/verify-email/request")).status_code == 401


async def test_reset_request_rate_limited(client, mails, monkeypatch) -> None:
    t = await _kayit(client, mails)
    _settings_patch(monkeypatch, rate_limit_enabled=True, rate_limit_email_per_min=2)
    ratelimit.reset_memory()
    frozen = (int(ratelimit.time.time() // 60) * 60) + 1.0
    monkeypatch.setattr(ratelimit.time, "time", lambda: frozen)
    codes = []
    for _ in range(3):
        r = await client.post(
            "/api/auth/password-reset/request", json={"tenant_slug": t["slug"], "email": t["email"]}
        )
        codes.append(r.status_code)
    assert codes == [202, 202, 429]
    assert (await client.post(
        "/api/musavir/auth/password-reset/request", json={"email": "x@example.com"}
    )).status_code == 202
    musavir_codes = []
    for _ in range(3):
        r = await client.post("/api/musavir/auth/password-reset/request", json={"email": "rl@example.com"})
        musavir_codes.append(r.status_code)
    assert musavir_codes == [202, 202, 429]
