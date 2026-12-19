from __future__ import annotations

import re
import uuid
from urllib.parse import quote

import pytest
from httpx import AsyncClient

import app.core.email as email_mod
from app.core import ratelimit
from app.core.config import get_settings
from tests.conftest import musavir_eposta_dogrula

TOKEN_RE = re.compile(r"token=([A-Za-z0-9_\-]+)")
VERIFY_SUBJECT = "E-posta adresinizi doğrulayın"
MESAJ = {"mesaj": "Hesap varsa ve doğrulanmamışsa doğrulama bağlantısı gönderildi."}
PASSWORD = "supersecret1"
PROFIL = {
    "unvan": "Test AS",
    "vkn": "1234567890",
    "vergi_dairesi": "Kadikoy",
    "adres": "Cadde 1",
    "il": "Istanbul",
    "ilce": "Kadikoy",
}


class RecordingSender:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str]] = []

    async def send(self, to: str, subject: str, body_text: str, ekler=()) -> None:
        self.sent.append((to, subject, body_text))

    def tokens(self, to: str, subject: str = VERIFY_SUBJECT) -> list[str]:
        return [TOKEN_RE.search(body).group(1) for rcpt, subj, body in self.sent if rcpt == to and subj == subject]

    def count(self, to: str) -> int:
        return sum(1 for rcpt, _, _ in self.sent if rcpt == to)


@pytest.fixture(autouse=True)
def mails(monkeypatch) -> RecordingSender:
    rec = RecordingSender()
    monkeypatch.setattr(email_mod, "_sender", rec)
    ratelimit.reset_memory()
    return rec


@pytest.fixture
def limitler_acik(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "rate_limit_enabled", True)
    ratelimit.reset_memory()


def _slug() -> str:
    return f"dy-{uuid.uuid4().hex[:10]}"


async def _kullanici_kaydet(client: AsyncClient) -> dict:
    slug = _slug()
    email = f"u-{uuid.uuid4().hex[:8]}@{slug}.example.com"
    r = await client.post(
        "/api/auth/register",
        json={"tenant_name": slug, "tenant_slug": slug, "email": email, "password": PASSWORD},
    )
    assert r.status_code == 201, r.text
    return {"slug": slug, "email": email}


async def _yeniden_gonder(client: AsyncClient, slug: str, email: str):
    return await client.post(
        "/api/auth/dogrulama-yeniden-gonder", json={"tenant_slug": slug, "email": email}
    )


async def _musavir_kaydet(client: AsyncClient) -> str:
    email = f"dy-{uuid.uuid4().hex[:10]}@example.com"
    r = await client.post(
        "/api/musavir/auth/register",
        json={"email": email, "password": PASSWORD, "ad": "Dy Musavir"},
    )
    assert r.status_code == 201, r.text
    return email


async def test_kullanici_yanit_varlik_bilgisi_sizdirmaz(client: AsyncClient, mails: RecordingSender) -> None:
    kayit = await _kullanici_kaydet(client)
    yok_slug, yok_email = _slug(), f"yok-{uuid.uuid4().hex[:8]}@example.com"

    yanitlar = [
        await _yeniden_gonder(client, yok_slug, yok_email),
        await _yeniden_gonder(client, kayit["slug"], yok_email),
        await _yeniden_gonder(client, yok_slug, kayit["email"]),
        await _yeniden_gonder(client, kayit["slug"], kayit["email"]),
    ]
    for r in yanitlar:
        assert r.status_code == 202, r.text
        assert r.json() == MESAJ
    assert mails.count(kayit["email"]) == 2
    assert mails.count(yok_email) == 0


async def test_kullanici_dogrulanmissa_mail_gitmez(client: AsyncClient, mails: RecordingSender) -> None:
    kayit = await _kullanici_kaydet(client)
    token = mails.tokens(kayit["email"])[0]
    assert (await client.post("/api/auth/verify-email/confirm", json={"token": token})).status_code == 204

    before = mails.count(kayit["email"])
    r = await _yeniden_gonder(client, kayit["slug"], kayit["email"])
    assert r.status_code == 202, r.text
    assert r.json() == MESAJ
    assert mails.count(kayit["email"]) == before


async def test_kullanici_yeni_baglanti_eskisini_gecersiz_kilar(client: AsyncClient, mails: RecordingSender) -> None:
    kayit = await _kullanici_kaydet(client)
    eski = mails.tokens(kayit["email"])[0]
    assert (await _yeniden_gonder(client, kayit["slug"], kayit["email"])).status_code == 202
    yeni = mails.tokens(kayit["email"])[-1]

    assert (await client.post("/api/auth/verify-email/confirm", json={"token": eski})).status_code == 400
    assert (await client.post("/api/auth/verify-email/confirm", json={"token": yeni})).status_code == 204
    giris = await client.post(
        "/api/auth/login",
        json={"tenant_slug": kayit["slug"], "email": kayit["email"], "password": PASSWORD},
    )
    assert giris.status_code == 200, giris.text


async def test_kullanici_hesap_basina_saatte_uc_istek(
    client: AsyncClient, mails: RecordingSender, limitler_acik: None
) -> None:
    kayit = await _kullanici_kaydet(client)
    onceki = mails.count(kayit["email"])
    for _ in range(2):
        assert (await _yeniden_gonder(client, kayit["slug"], kayit["email"])).status_code == 202
    r = await _yeniden_gonder(client, kayit["slug"], kayit["email"])
    assert r.status_code == 202, r.text
    assert r.json() == MESAJ
    assert mails.count(kayit["email"]) == onceki + 2


async def test_kullanici_ip_basina_dakikada_bes_istek(
    client: AsyncClient, mails: RecordingSender, limitler_acik: None
) -> None:
    for _ in range(5):
        r = await _yeniden_gonder(client, _slug(), f"ip-{uuid.uuid4().hex[:8]}@example.com")
        assert r.status_code == 202, r.text
    r = await _yeniden_gonder(client, _slug(), f"ip-{uuid.uuid4().hex[:8]}@example.com")
    assert r.status_code == 429, r.text


async def test_musavir_yeniden_gonder_ve_yanit_ayni(client: AsyncClient, mails: RecordingSender) -> None:
    email = await _musavir_kaydet(client)
    yok = f"yok-{uuid.uuid4().hex[:8]}@example.com"

    r1 = await client.post("/api/musavir/auth/dogrulama-yeniden-gonder", json={"email": email})
    r2 = await client.post("/api/musavir/auth/dogrulama-yeniden-gonder", json={"email": yok})
    assert r1.status_code == 202, r1.text
    assert r2.status_code == 202, r2.text
    assert r1.json() == r2.json() == MESAJ
    assert mails.count(email) == 2
    assert mails.count(yok) == 0


async def test_musavir_dogrulanmissa_mail_gitmez(client: AsyncClient, mails: RecordingSender) -> None:
    email = await _musavir_kaydet(client)
    await musavir_eposta_dogrula(email)
    before = mails.count(email)
    r = await client.post("/api/musavir/auth/dogrulama-yeniden-gonder", json={"email": email})
    assert r.status_code == 202, r.text
    assert r.json() == MESAJ
    assert mails.count(email) == before


async def test_musavir_hesap_ve_ip_limiti(
    client: AsyncClient, mails: RecordingSender, limitler_acik: None
) -> None:
    email = await _musavir_kaydet(client)
    onceki = mails.count(email)
    for _ in range(2):
        r = await client.post("/api/musavir/auth/dogrulama-yeniden-gonder", json={"email": email})
        assert r.status_code == 202, r.text
    r = await client.post("/api/musavir/auth/dogrulama-yeniden-gonder", json={"email": email})
    assert r.status_code == 202, r.text
    assert r.json() == MESAJ
    assert mails.count(email) == onceki + 2

    ratelimit.reset_memory()
    for _ in range(5):
        r = await client.post(
            "/api/musavir/auth/dogrulama-yeniden-gonder",
            json={"email": f"ip-{uuid.uuid4().hex[:8]}@example.com"},
        )
        assert r.status_code == 202, r.text
    r = await client.post(
        "/api/musavir/auth/dogrulama-yeniden-gonder",
        json={"email": f"ip-{uuid.uuid4().hex[:8]}@example.com"},
    )
    assert r.status_code == 429, r.text


async def test_firma_profili_kismi_guncelleme_negatif_stok_korunur(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("kismi")
    h = t["headers"]
    r = await client.put("/api/efatura/firma-profili", json={**PROFIL, "negatif_stok_izni": True}, headers=h)
    assert r.status_code == 200, r.text
    r = await client.put("/api/efatura/firma-profili", json={"unvan": "Yeni Unvan AS"}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["unvan"] == "Yeni Unvan AS"
    assert r.json()["negatif_stok_izni"] is True
    assert r.json()["vkn"] == PROFIL["vkn"]
    r = await client.put("/api/efatura/firma-profili", json={}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["negatif_stok_izni"] is True
    r = await client.get("/api/efatura/firma-profili", headers=h)
    assert r.json()["unvan"] == "Yeni Unvan AS"
    assert r.json()["negatif_stok_izni"] is True


async def test_firma_profili_ilk_olusturmada_zorunlu_alanlar(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("zorunlu")
    r = await client.put("/api/efatura/firma-profili", json={"unvan": "Sadece Unvan"}, headers=t["headers"])
    assert r.status_code == 422, r.text
    r = await client.put("/api/efatura/firma-profili", json={"unvan": "", "vkn": "1234567890"}, headers=t["headers"])
    assert r.status_code == 422, r.text


async def test_firma_profili_guncellemede_gecersiz_deger_reddedilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("gecersiz")
    h = t["headers"]
    assert (await client.put("/api/efatura/firma-profili", json=PROFIL, headers=h)).status_code == 200
    r = await client.put("/api/efatura/firma-profili", json={"negatif_stok_izni": None}, headers=h)
    assert r.status_code == 422, r.text
    r = await client.put("/api/efatura/firma-profili", json={"vkn": "123"}, headers=h)
    assert r.status_code == 422, r.text
    r = await client.get("/api/efatura/firma-profili", headers=h)
    assert r.json()["vkn"] == PROFIL["vkn"]


async def test_totp_issuer_urun_adindan_okunur(client: AsyncClient, make_tenant, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "urun_adi", "Ozel Esnaf Adi")
    t = await make_tenant("totp")
    r = await client.post("/api/auth/2fa/kurulum", json={"parola": PASSWORD}, headers=t["headers"])
    assert r.status_code == 200, r.text
    uri = r.json()["otpauth_uri"]
    assert f"issuer={quote('Ozel Esnaf Adi')}" in uri
    assert quote("Ozel Esnaf Adi") in uri.split("?", 1)[0]
    assert "T%C3%BCrkiye" not in uri
