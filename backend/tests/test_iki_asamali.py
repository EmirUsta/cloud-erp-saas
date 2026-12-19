from __future__ import annotations

import re
import uuid

import pytest
from httpx import AsyncClient

from app.core import totp
from tests.conftest import musavir_eposta_dogrula, yenileme_basliklari
from tests.test_musavir import _h, musavir_giris

BASE_ZAMAN = 1_900_000_015.0
KURTARMA_DESEN = re.compile(r"^[a-z2-9]{5}-[a-z2-9]{5}$")


@pytest.fixture
def saat(monkeypatch: pytest.MonkeyPatch) -> dict[str, float]:
    durum = {"t": BASE_ZAMAN}
    monkeypatch.setattr(totp, "_simdi", lambda: durum["t"])
    return durum


def kod_at(secret: str, zaman: float) -> str:
    return totp.kod_uret(secret, zaman=zaman)


def ileri(saat: dict[str, float], saniye: int = 30) -> None:
    saat["t"] += saniye


def _yanlis(dogru: str) -> str:
    return "000000" if dogru != "000000" else "111111"


async def _firma_2fa_ac(client: AsyncClient, t: dict, saat: dict[str, float]) -> tuple[str, list[str]]:
    kur = await client.post(
        "/api/auth/2fa/kurulum", headers=t["headers"], json={"parola": t["password"]}
    )
    assert kur.status_code == 200, kur.text
    secret = kur.json()["secret"]
    et = await client.post(
        "/api/auth/2fa/etkinlestir", headers=t["headers"], json={"kod": kod_at(secret, saat["t"])}
    )
    assert et.status_code == 200, et.text
    ileri(saat)
    return secret, et.json()["kurtarma_kodlari"]


async def _firma_giris(client: AsyncClient, t: dict) -> dict:
    resp = await client.post(
        "/api/auth/login",
        json={"tenant_slug": t["slug"], "email": t["email"], "password": t["password"]},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_rfc_vektorleri() -> None:
    key = b"12345678901234567890"
    assert totp.hotp(key, 1) == "287082"
    assert totp.hotp(key, 59 // 30, digits=8) == "94287082"
    assert totp.hotp(key, 1111111109 // 30, digits=8) == "07081804"


def test_pencere_ve_replay_siniri() -> None:
    secret = totp.yeni_gizli_anahtar()
    zaman = 1_900_000_015.0
    a = totp.adim(zaman)
    assert totp.dogrula(secret, kod_at(secret, zaman - 30), None, zaman=zaman) == a - 1
    assert totp.dogrula(secret, kod_at(secret, zaman + 60), None, zaman=zaman) is None
    assert totp.dogrula(secret, kod_at(secret, zaman), a, zaman=zaman) is None
    assert totp.dogrula(secret, "12345", None, zaman=zaman) is None


def test_secretbox_roundtrip_ve_bozulma() -> None:
    from app.core import secretbox

    sifreli = secretbox.sifrele("JBSWY3DPEHPK3PXP")
    assert secretbox.coz(sifreli) == "JBSWY3DPEHPK3PXP"
    assert "JBSWY3DPEHPK3PXP" not in sifreli
    degisik = sifreli[:10] + ("A" if sifreli[10] != "A" else "B") + sifreli[11:]
    with pytest.raises(ValueError):
        secretbox.coz(degisik)


async def test_kurulum_etkinlestirme_ve_yanlis_kod(client: AsyncClient, make_tenant, saat) -> None:
    t = await make_tenant("mfa")
    h = t["headers"]
    yanlis_parola = await client.post("/api/auth/2fa/kurulum", headers=h, json={"parola": "wrongpass1"})
    assert yanlis_parola.status_code == 400

    kur = await client.post("/api/auth/2fa/kurulum", headers=h, json={"parola": t["password"]})
    assert kur.status_code == 200
    body = kur.json()
    assert len(body["secret"]) == 32
    assert body["otpauth_uri"].startswith("otpauth://totp/")
    assert f"secret={body['secret']}" in body["otpauth_uri"]

    secret = body["secret"]
    yanlis = await client.post("/api/auth/2fa/etkinlestir", headers=h, json={"kod": _yanlis(kod_at(secret, saat["t"]))})
    assert yanlis.status_code == 400
    assert (await client.get("/api/auth/me", headers=h)).json()["iki_asamali_aktif"] is False

    et = await client.post("/api/auth/2fa/etkinlestir", headers=h, json={"kod": kod_at(secret, saat["t"])})
    assert et.status_code == 200
    kodlar = et.json()["kurtarma_kodlari"]
    assert len(kodlar) == 10 and len(set(kodlar)) == 10
    assert all(KURTARMA_DESEN.match(k) for k in kodlar)

    me = await client.get("/api/auth/me", headers=h)
    assert me.json()["iki_asamali_aktif"] is True

    tekrar = await client.post("/api/auth/2fa/kurulum", headers=h, json={"parola": t["password"]})
    assert tekrar.status_code == 409
    tekrar_et = await client.post("/api/auth/2fa/etkinlestir", headers=h, json={"kod": "123456"})
    assert tekrar_et.status_code == 409


async def test_giris_2fa_replay_ve_mfa_token_siniri(client: AsyncClient, make_tenant, saat) -> None:
    t = await make_tenant("mfa")
    secret, _ = await _firma_2fa_ac(client, t, saat)

    giris = await _firma_giris(client, t)
    assert "access_token" not in giris and giris["mfa_required"] is True
    mfa_token = giris["mfa_token"]

    as_bearer = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {mfa_token}"})
    assert as_bearer.status_code == 401
    as_refresh = await client.post(
        "/api/auth/refresh", headers=yenileme_basliklari({"refresh": mfa_token, "csrf": "sahte"})
    )
    assert as_refresh.status_code == 401

    yanlis = await client.post(
        "/api/auth/login/2fa", json={"mfa_token": mfa_token, "kod": _yanlis(kod_at(secret, saat["t"]))}
    )
    assert yanlis.status_code == 401
    assert yanlis.json()["detail"] == "Invalid verification code"

    kod = kod_at(secret, saat["t"])
    ok = await client.post("/api/auth/login/2fa", json={"mfa_token": mfa_token, "kod": kod})
    assert ok.status_code == 200, ok.text
    headers = {"Authorization": f"Bearer {ok.json()['access_token']}"}
    assert (await client.get("/api/auth/me", headers=headers)).status_code == 200

    giris2 = await _firma_giris(client, t)
    replay = await client.post(
        "/api/auth/login/2fa", json={"mfa_token": giris2["mfa_token"], "kod": kod}
    )
    assert replay.status_code == 401

    ileri(saat)
    yeni = await client.post(
        "/api/auth/login/2fa",
        json={"mfa_token": giris2["mfa_token"], "kod": kod_at(secret, saat["t"])},
    )
    assert yeni.status_code == 200


async def test_kurtarma_kodu_tek_kullanimlik(client: AsyncClient, make_tenant, saat) -> None:
    t = await make_tenant("mfa")
    _, kodlar = await _firma_2fa_ac(client, t, saat)

    giris = await _firma_giris(client, t)
    ilk = kodlar[0].replace("-", "").upper()
    ok = await client.post("/api/auth/login/2fa", json={"mfa_token": giris["mfa_token"], "kod": ilk})
    assert ok.status_code == 200, ok.text

    giris2 = await _firma_giris(client, t)
    tekrar = await client.post(
        "/api/auth/login/2fa", json={"mfa_token": giris2["mfa_token"], "kod": kodlar[0]}
    )
    assert tekrar.status_code == 401

    ikinci = await client.post(
        "/api/auth/login/2fa", json={"mfa_token": giris2["mfa_token"], "kod": kodlar[1]}
    )
    assert ikinci.status_code == 200


async def test_kapat_parola_ve_kod_ister(client: AsyncClient, make_tenant, saat) -> None:
    t = await make_tenant("mfa")
    secret, _ = await _firma_2fa_ac(client, t, saat)
    h = t["headers"]

    yanlis_parola = await client.post(
        "/api/auth/2fa/kapat", headers=h, json={"parola": "wrongpass1", "kod": kod_at(secret, saat["t"])}
    )
    assert yanlis_parola.status_code == 400
    yanlis_kod = await client.post(
        "/api/auth/2fa/kapat",
        headers=h,
        json={"parola": t["password"], "kod": _yanlis(kod_at(secret, saat["t"]))},
    )
    assert yanlis_kod.status_code == 400

    ok = await client.post(
        "/api/auth/2fa/kapat", headers=h, json={"parola": t["password"], "kod": kod_at(secret, saat["t"])}
    )
    assert ok.status_code == 204
    assert (await client.get("/api/auth/me", headers=h)).json()["iki_asamali_aktif"] is False

    giris = await _firma_giris(client, t)
    assert "mfa_required" not in giris and giris["access_token"]
    assert giris["access_token"]


async def test_kullanici_listesinde_2fa_durumu(client: AsyncClient, make_tenant, saat) -> None:
    t = await make_tenant("mfa")
    await _firma_2fa_ac(client, t, saat)
    yeni_email = f"uye.{uuid.uuid4().hex[:8]}@example.com"
    davet = await client.post(
        "/api/kullanicilar/davet", headers=t["headers"], json={"email": yeni_email, "rol": "satis"}
    )
    assert davet.status_code == 201
    kabul = await client.post(
        "/api/auth/davet-kabul",
        json={"kod": davet.json()["kod"], "ad": "Üye", "parola": "supersecret1"},
    )
    assert kabul.status_code == 201, kabul.text
    liste = await client.get("/api/kullanicilar", headers=t["headers"])
    assert liste.status_code == 200
    satirlar = {k["email"]: k for k in liste.json()}
    assert satirlar[t["email"]]["iki_asamali_aktif"] is True
    assert satirlar[yeni_email]["iki_asamali_aktif"] is False


async def test_musavir_2fa_akisi(client: AsyncClient, saat) -> None:
    email = f"mfa.{uuid.uuid4().hex[:8]}@example.com"
    pw = "supersecret1"
    reg = await client.post(
        "/api/musavir/auth/register", json={"email": email, "password": pw, "ad": "MFA Müşavir"}
    )
    assert reg.status_code == 201
    await musavir_eposta_dogrula(email)
    h = _h((await musavir_giris(client, email, pw))["access_token"])

    kur = await client.post("/api/musavir/auth/2fa/kurulum", headers=h, json={"parola": pw})
    assert kur.status_code == 200
    secret = kur.json()["secret"]
    et = await client.post(
        "/api/musavir/auth/2fa/etkinlestir", headers=h, json={"kod": kod_at(secret, saat["t"])}
    )
    assert et.status_code == 200
    kodlar = et.json()["kurtarma_kodlari"]
    assert len(kodlar) == 10
    ileri(saat)
    assert (await client.get("/api/musavir/me", headers=h)).json()["iki_asamali_aktif"] is True

    giris = await client.post("/api/musavir/auth/login", json={"email": email, "password": pw})
    assert giris.status_code == 200
    assert giris.json()["mfa_required"] is True
    mfa_token = giris.json()["mfa_token"]
    assert (
        await client.get("/api/musavir/me", headers={"Authorization": f"Bearer {mfa_token}"})
    ).status_code == 401
    assert (
        await client.post("/api/auth/login/2fa", json={"mfa_token": mfa_token, "kod": kodlar[0]})
    ).status_code == 401

    yanlis = await client.post(
        "/api/musavir/auth/login/2fa",
        json={"mfa_token": mfa_token, "kod": _yanlis(kod_at(secret, saat["t"]))},
    )
    assert yanlis.status_code == 401
    ok = await client.post(
        "/api/musavir/auth/login/2fa", json={"mfa_token": mfa_token, "kod": kodlar[2]}
    )
    assert ok.status_code == 200, ok.text
    h2 = {"Authorization": f"Bearer {ok.json()['access_token']}"}
    assert (await client.get("/api/musavir/me", headers=h2)).status_code == 200

    giris2 = await client.post("/api/musavir/auth/login", json={"email": email, "password": pw})
    tekrar = await client.post(
        "/api/musavir/auth/login/2fa", json={"mfa_token": giris2.json()["mfa_token"], "kod": kodlar[2]}
    )
    assert tekrar.status_code == 401

    ileri(saat)
    kapat = await client.post(
        "/api/musavir/auth/2fa/kapat",
        headers=h2,
        json={"parola": pw, "kod": kod_at(secret, saat["t"])},
    )
    assert kapat.status_code == 204
    giris3 = await client.post("/api/musavir/auth/login", json={"email": email, "password": pw})
    assert "mfa_required" not in giris3.json()
    assert giris3.json()["access_token"]
