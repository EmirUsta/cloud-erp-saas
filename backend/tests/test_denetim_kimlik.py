from __future__ import annotations

import logging
import re
import uuid

import jwt
import pytest
from httpx import AsyncClient
from sqlalchemy import text

import app.core.email as email_mod
from app.core import ratelimit
from app.core.config import get_settings
from app.core.db import get_sessionmaker, set_tenant
from app.modules.denetim import service as denetim_service
from app.modules.identity import baglam
from tests.conftest import musavir_eposta_dogrula
from tests.test_iki_asamali import ileri, kod_at, saat  # noqa: F401
from tests.test_musavir import MUSAVIR_CEREZ, musavir_giris

TOKEN_RE = re.compile(r"token=([A-Za-z0-9_\-]+)")
VERIFY_SUBJECT = "E-posta adresinizi doğrulayın"
RESET_SUBJECT = "Parola sıfırlama"
PAROLA = "supersecret1"
MUSAVIR_GLOBAL_OLAYLAR = {
    "giris_basarili",
    "giris_basarisiz",
    "giris_2fa_istendi",
    "giris_2fa_basarili",
    "giris_2fa_basarisiz",
    "kurtarma_kodu_giris",
    "2fa_kurulum",
    "2fa_etkinlestir",
    "2fa_kapat",
    "parola_degisimi",
    "parola_sifirlama_talebi",
    "parola_sifirlama_onay",
    "eposta_dogrulama_onay",
    "oturum_kapatma",
}


class RecordingSender:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str]] = []

    async def send(self, to: str, subject: str, body_text: str) -> None:
        self.sent.append((to, subject, body_text))

    def token(self, to: str, subject: str) -> str:
        for rcpt, subj, body in reversed(self.sent):
            if rcpt == to and subj == subject:
                return TOKEN_RE.search(body).group(1)
        raise AssertionError(f"no mail {subject!r} for {to}")


@pytest.fixture(autouse=True)
def mails(monkeypatch: pytest.MonkeyPatch) -> RecordingSender:
    rec = RecordingSender()
    monkeypatch.setattr(email_mod, "_sender", rec)
    ratelimit.reset_memory()
    return rec


@pytest.fixture
def izler(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, object]]:
    kayitlar: list[tuple[str, object]] = []
    firma_orijinal = denetim_service.kaydet
    musavir_orijinal = denetim_service.kaydet_musavir

    async def firma(girdi: object) -> None:
        kayitlar.append(("firma", girdi))
        await firma_orijinal(girdi)

    async def musavir(girdi: object) -> None:
        kayitlar.append(("musavir", girdi))
        await musavir_orijinal(girdi)

    monkeypatch.setattr(denetim_service, "kaydet", firma)
    monkeypatch.setattr(denetim_service, "kaydet_musavir", musavir)
    return kayitlar


def _h(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _email(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"


def _jwt_claim(token: str, anahtar: str) -> str:
    return jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])[anahtar]


async def _me_id(client: AsyncClient, headers: dict) -> str:
    r = await client.get("/api/auth/me", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["id"]


async def _firma_denetim(client: AsyncClient, headers: dict, **params: object) -> list[dict]:
    r = await client.get("/api/denetim", params=params, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["items"]


async def _musavir_denetim(client: AsyncClient, headers: dict, **params: object) -> list[dict]:
    r = await client.get("/api/musavir/denetim", params=params, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["items"]


async def _ham_firma(tenant_id: str) -> str:
    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, uuid.UUID(tenant_id))
            rows = await s.execute(text("SELECT row_to_json(d)::text FROM denetim_kayitlari d"))
            return "\n".join(rows.scalars().all())


async def _ham_musavir(musavir_id: str) -> str:
    async with get_sessionmaker()() as s:
        async with s.begin():
            await baglam.musavir_baglami(s, uuid.UUID(musavir_id))
            rows = await s.execute(
                text("SELECT row_to_json(d)::text FROM musavir_denetim_kayitlari d")
            )
            return "\n".join(rows.scalars().all())


async def _musavir_olustur(client: AsyncClient) -> dict:
    email = _email("m")
    r = await client.post(
        "/api/musavir/auth/register", json={"email": email, "password": PAROLA, "ad": "Test Musavir"}
    )
    assert r.status_code == 201, r.text
    await musavir_eposta_dogrula(email)
    giris = await musavir_giris(client, email)
    return {
        "email": email,
        "headers": _h(giris["access_token"]),
        "id": _jwt_claim(giris["access_token"], "musavir_id"),
    }


async def _musavir_firmaya_bagla(client: AsyncClient, t: dict, m: dict) -> None:
    link = await client.post("/api/musavir-davet", json={"email": m["email"]}, headers=t["headers"])
    assert link.status_code == 201, link.text
    kabul = await client.post(
        "/api/musavir/davetler/kabul", json={"kod": link.json()["kod"]}, headers=m["headers"]
    )
    assert kabul.status_code == 204, kabul.text


async def test_davet_kabul_firma_denetimine_yazilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dvt")
    email = _email("davetli")
    kod = (
        await client.post(
            "/api/kullanicilar/davet", json={"email": email, "rol": "muhasebe"}, headers=t["headers"]
        )
    ).json()["kod"]
    r = await client.post(
        "/api/auth/davet-kabul", json={"kod": kod, "ad": "Davetli", "parola": PAROLA}
    )
    assert r.status_code == 201, r.text
    assert (await client.post("/api/dev/eposta-dogrula", json={"email": email})).status_code == 204
    login = await client.post(
        "/api/auth/login", json={"tenant_slug": t["slug"], "email": email, "password": PAROLA}
    )
    uid = await _me_id(client, _h(login.json()["access_token"]))
    satirlar = await _firma_denetim(client, t["headers"], olay="kullanici_davet_kabul")
    assert len(satirlar) == 1
    assert satirlar[0]["kullanici_id"] == uid
    assert satirlar[0]["kimlik_turu"] == "kullanici"
    assert satirlar[0]["durum_kodu"] == 201
    ham = await _ham_firma(_tenant(t))
    assert PAROLA not in ham and kod not in ham


def _tenant(t: dict) -> str:
    return _jwt_claim(t["tokens"]["access_token"], "tenant_id")


async def test_parola_sifirlama_onayi_kaydedilir(client: AsyncClient, make_tenant, mails) -> None:
    t = await make_tenant("psf")
    uid = await _me_id(client, t["headers"])
    r = await client.post(
        "/api/auth/password-reset/request", json={"tenant_slug": t["slug"], "email": t["email"]}
    )
    assert r.status_code == 202, r.text
    token = mails.token(t["email"], RESET_SUBJECT)
    yeni = "yeniParola-789"
    onay = await client.post(
        "/api/auth/password-reset/confirm", json={"token": token, "new_password": yeni}
    )
    assert onay.status_code == 204, onay.text
    yeni_giris = await client.post(
        "/api/auth/login", json={"tenant_slug": t["slug"], "email": t["email"], "password": yeni}
    )
    assert yeni_giris.status_code == 200, yeni_giris.text
    satirlar = await _firma_denetim(client, _h(yeni_giris.json()["access_token"]), olay="parola_sifirlama_onay")
    assert len(satirlar) == 1
    assert satirlar[0]["kullanici_id"] == uid
    assert satirlar[0]["durum_kodu"] == 204
    ham = await _ham_firma(_tenant(t))
    assert token not in ham and yeni not in ham


async def test_eposta_dogrulama_onayi_kaydedilir(client: AsyncClient, make_tenant, mails) -> None:
    t = await make_tenant("edo")
    uid = await _me_id(client, t["headers"])
    token = mails.token(t["email"], VERIFY_SUBJECT)
    r = await client.post("/api/auth/verify-email/confirm", json={"token": token})
    assert r.status_code == 204, r.text
    satirlar = await _firma_denetim(client, t["headers"], olay="eposta_dogrulama_onay")
    assert len(satirlar) == 1
    assert satirlar[0]["kullanici_id"] == uid
    assert token not in await _ham_firma(_tenant(t))


async def test_firma_2fa_olaylari_kaydedilir(client: AsyncClient, make_tenant, saat) -> None:
    t = await make_tenant("f2a")
    h = t["headers"]
    kur = await client.post("/api/auth/2fa/kurulum", headers=h, json={"parola": PAROLA})
    secret = kur.json()["secret"]
    yanlis = await client.post("/api/auth/2fa/etkinlestir", headers=h, json={"kod": "000000"})
    assert yanlis.status_code == 400
    et = await client.post(
        "/api/auth/2fa/etkinlestir", headers=h, json={"kod": kod_at(secret, saat["t"])}
    )
    assert et.status_code == 200
    kodlar = et.json()["kurtarma_kodlari"]
    ileri(saat)
    kapat = await client.post(
        "/api/auth/2fa/kapat", headers=h, json={"parola": PAROLA, "kod": kod_at(secret, saat["t"])}
    )
    assert kapat.status_code == 204, kapat.text

    kurulum = await _firma_denetim(client, h, olay="2fa_kurulum")
    etkin = await _firma_denetim(client, h, olay="2fa_etkinlestir")
    kapanis = await _firma_denetim(client, h, olay="2fa_kapat")
    assert [s["durum_kodu"] for s in kurulum] == [200]
    assert sorted(s["durum_kodu"] for s in etkin) == [200, 400]
    assert [s["durum_kodu"] for s in kapanis] == [204]
    uid = await _me_id(client, h)
    assert all(s["kullanici_id"] == uid for s in kurulum + etkin + kapanis)
    ham = await _ham_firma(_tenant(t))
    assert secret not in ham and PAROLA not in ham and "000000" not in ham
    assert all(k not in ham for k in kodlar)


async def test_kurtarma_kodu_girisi_ayri_olay(client: AsyncClient, make_tenant, saat) -> None:
    t = await make_tenant("kurt")
    h = t["headers"]
    kur = await client.post("/api/auth/2fa/kurulum", headers=h, json={"parola": PAROLA})
    et = await client.post(
        "/api/auth/2fa/etkinlestir", headers=h, json={"kod": kod_at(kur.json()["secret"], saat["t"])}
    )
    kodlar = et.json()["kurtarma_kodlari"]
    ileri(saat)
    giris = await client.post(
        "/api/auth/login", json={"tenant_slug": t["slug"], "email": t["email"], "password": PAROLA}
    )
    assert giris.json()["mfa_required"] is True
    ok = await client.post(
        "/api/auth/login/2fa", json={"mfa_token": giris.json()["mfa_token"], "kod": kodlar[0]}
    )
    assert ok.status_code == 200, ok.text
    uid = await _me_id(client, _h(ok.json()["access_token"]))
    kurtarma = await _firma_denetim(client, h, olay="kurtarma_kodu_giris")
    assert len(kurtarma) == 1
    assert kurtarma[0]["kullanici_id"] == uid and kurtarma[0]["durum_kodu"] == 200
    assert await _firma_denetim(client, h, olay="giris_2fa") == []
    assert kodlar[0] not in await _ham_firma(_tenant(t))


async def test_yanlis_slug_kaydedilmez_uyari_loglanir(
    client: AsyncClient, izler: list, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.WARNING, logger="app.denetim")
    istek_ids = []
    for _ in range(3):
        istek = str(uuid.uuid4())
        istek_ids.append(istek)
        r = await client.post(
            "/api/auth/login",
            json={"tenant_slug": f"yok-{uuid.uuid4().hex[:8]}", "email": "x@example.com", "password": PAROLA},
            headers={"x-request-id": istek},
        )
        assert r.status_code == 401
    kaydedilen = {getattr(girdi, "istek_id", None) for _, girdi in izler}
    assert not set(map(uuid.UUID, istek_ids)) & kaydedilen
    assert any("ardisik bilinmeyen firma" in m.getMessage() for m in caplog.records)


async def test_musavir_giris_global_kayitlar(client: AsyncClient, make_tenant, izler) -> None:
    m = await _musavir_olustur(client)
    ok = await client.post("/api/musavir/auth/login", json={"email": m["email"], "password": PAROLA})
    assert ok.status_code == 200, ok.text
    bad = await client.post("/api/musavir/auth/login", json={"email": m["email"], "password": "yanlis-123456"})
    assert bad.status_code == 401
    satirlar = await _musavir_denetim(client, m["headers"])
    olaylar = {(s["olay"], s["durum_kodu"]) for s in satirlar}
    assert ("giris_basarili", 200) in olaylar
    assert ("giris_basarisiz", 401) in olaylar
    assert all(s["olay"] in MUSAVIR_GLOBAL_OLAYLAR for s in satirlar)
    assert not any(kayit[0] == "firma" for kayit in izler), "musavir girisi firmaya yazilmamali"
    ham = await _ham_musavir(m["id"])
    assert PAROLA not in ham and "yanlis-123456" not in ham
    assert ok.json()["access_token"] not in ham and ok.cookies.get(MUSAVIR_CEREZ) not in ham


async def test_musavir_2fa_ve_kurtarma_kodu_kayitlari(client: AsyncClient, saat) -> None:
    m = await _musavir_olustur(client)
    kur = await client.post("/api/musavir/auth/2fa/kurulum", headers=m["headers"], json={"parola": PAROLA})
    secret = kur.json()["secret"]
    et = await client.post(
        "/api/musavir/auth/2fa/etkinlestir", headers=m["headers"], json={"kod": kod_at(secret, saat["t"])}
    )
    kodlar = et.json()["kurtarma_kodlari"]
    ileri(saat)
    giris = await client.post("/api/musavir/auth/login", json={"email": m["email"], "password": PAROLA})
    mfa_token = giris.json()["mfa_token"]
    yanlis = await client.post(
        "/api/musavir/auth/login/2fa", json={"mfa_token": mfa_token, "kod": "000000"}
    )
    assert yanlis.status_code == 401
    ok = await client.post(
        "/api/musavir/auth/login/2fa", json={"mfa_token": mfa_token, "kod": kodlar[0]}
    )
    assert ok.status_code == 200, ok.text
    satirlar = await _musavir_denetim(client, m["headers"])
    olaylar = [s["olay"] for s in satirlar]
    for beklenen in ("2fa_kurulum", "2fa_etkinlestir", "giris_2fa_istendi", "giris_2fa_basarisiz", "kurtarma_kodu_giris"):
        assert beklenen in olaylar, beklenen
    ham = await _ham_musavir(m["id"])
    assert secret not in ham and PAROLA not in ham and kodlar[0] not in ham


async def test_musavir_parola_logout_ve_sifirlama_kayitlari(
    client: AsyncClient, mails, izler
) -> None:
    m = await _musavir_olustur(client)
    bad = await client.post(
        "/api/musavir/auth/change-password",
        json={"old_password": "yanlis-123456", "new_password": "yeniParola-789"},
        headers=m["headers"],
    )
    assert bad.status_code == 400
    ok = await client.post(
        "/api/musavir/auth/change-password",
        json={"old_password": PAROLA, "new_password": "yeniParola-789"},
        headers=m["headers"],
    )
    assert ok.status_code == 200, ok.text
    req = await client.post("/api/musavir/auth/password-reset/request", json={"email": m["email"]})
    assert req.status_code == 202
    token = mails.token(m["email"], RESET_SUBJECT)
    conf = await client.post(
        "/api/musavir/auth/password-reset/confirm", json={"token": token, "new_password": "sifirlama-456"}
    )
    assert conf.status_code == 204, conf.text

    giris = await musavir_giris(client, m["email"], "sifirlama-456")
    yeni = _h(giris["access_token"])
    assert (await client.post("/api/musavir/auth/logout-all", headers=yeni)).status_code == 204

    yeniden = await musavir_giris(client, m["email"], "sifirlama-456")
    satirlar = await _musavir_denetim(client, _h(yeniden["access_token"]))
    olaylar = {s["olay"]: s["durum_kodu"] for s in satirlar}
    assert {s["durum_kodu"] for s in satirlar if s["olay"] == "parola_degisimi"} == {200, 400}
    assert olaylar["oturum_kapatma"] == 204
    assert olaylar["parola_sifirlama_talebi"] == 202
    assert olaylar["parola_sifirlama_onay"] == 204
    ham = await _ham_musavir(m["id"])
    for gizli in ("yeniParola-789", "sifirlama-456", PAROLA, token, giris["refresh_token"]):
        assert gizli not in ham
    assert not any(kayit[0] == "firma" for kayit in izler)


async def test_musavir_firma_davet_kabulu_firma_denetiminde(
    client: AsyncClient, make_tenant, izler
) -> None:
    t = await make_tenant("mdk")
    m = await _musavir_olustur(client)
    await _musavir_firmaya_bagla(client, t, m)
    satirlar = await _firma_denetim(client, t["headers"], olay="musavir_davet_kabul")
    assert len(satirlar) == 1
    assert satirlar[0]["musavir_id"] == m["id"]
    assert satirlar[0]["kimlik_turu"] == "musavir"
    assert satirlar[0]["durum_kodu"] == 204
    assert satirlar[0]["kullanici_id"] is None


async def test_firma_yoneticisi_musavir_olaylarini_gormez(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("gor")
    m = await _musavir_olustur(client)
    await _musavir_firmaya_bagla(client, t, m)
    await client.post("/api/musavir/auth/login", json={"email": m["email"], "password": PAROLA})
    await client.post("/api/musavir/auth/login", json={"email": m["email"], "password": "yanlis-123456"})
    firma_satirlari = await _firma_denetim(client, t["headers"])
    musavir_satirlari = [s for s in firma_satirlari if s["musavir_id"] == m["id"]]
    assert {s["olay"] for s in musavir_satirlari} <= {"musavir_davet_kabul", "firma_token"}
    assert not any(s["olay"] in MUSAVIR_GLOBAL_OLAYLAR for s in firma_satirlari)


async def test_musavir_yalniz_kendi_kayitlarini_gorur(client: AsyncClient) -> None:
    a = await _musavir_olustur(client)
    b = await _musavir_olustur(client)
    await client.post("/api/musavir/auth/login", json={"email": a["email"], "password": PAROLA})
    await client.post("/api/musavir/auth/login", json={"email": b["email"], "password": "yanlis-123456"})
    a_satirlari = await _musavir_denetim(client, a["headers"])
    b_satirlari = await _musavir_denetim(client, b["headers"])
    assert a_satirlari and b_satirlari
    a_ids = {s["id"] for s in a_satirlari}
    assert a_ids.isdisjoint({s["id"] for s in b_satirlari})
    assert all(s["olay"] == "giris_basarili" for s in a_satirlari)

    async with get_sessionmaker()() as s:
        async with s.begin():
            await baglam.musavir_baglami(s, uuid.UUID(b["id"]))
            gorunen = await s.scalar(
                text("SELECT count(*) FROM musavir_denetim_kayitlari WHERE musavir_id = :m"),
                {"m": uuid.UUID(a["id"])},
            )
    assert gorunen == 0


async def test_musavir_denetim_kimliksiz_erisilemez(client: AsyncClient) -> None:
    r = await client.get("/api/musavir/denetim")
    assert r.status_code == 401


async def test_musavir_denetim_firma_tokeni_ile_erisilemez(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("ftk")
    r = await client.get("/api/musavir/denetim", headers=t["headers"])
    assert r.status_code in (401, 403)


async def test_denetim_yazimi_hatasi_akisi_bozmaz(
    client: AsyncClient, make_tenant, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def patlar(_: object) -> None:
        raise RuntimeError("denetim yok")

    monkeypatch.setattr(denetim_service, "kaydet", patlar)
    monkeypatch.setattr(denetim_service, "kaydet_musavir", patlar)
    t = await make_tenant("hta")
    email = _email("hata")
    kod = (
        await client.post(
            "/api/kullanicilar/davet", json={"email": email, "rol": "muhasebe"}, headers=t["headers"]
        )
    ).json()["kod"]
    r = await client.post("/api/auth/davet-kabul", json={"kod": kod, "ad": "H", "parola": PAROLA})
    assert r.status_code == 201, r.text
    m = await _musavir_olustur(client)
    giris = await client.post("/api/musavir/auth/login", json={"email": m["email"], "password": PAROLA})
    assert giris.status_code == 200, giris.text
