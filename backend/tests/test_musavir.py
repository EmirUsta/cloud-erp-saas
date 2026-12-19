from __future__ import annotations

from tests.conftest import musavir_eposta_dogrula

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import jwt
import pytest
from httpx import AsyncClient
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import get_sessionmaker


def _h(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


MUSAVIR_CEREZ = "erp_m_refresh"
MUSAVIR_CSRF_CEREZ = "erp_m_csrf"


async def musavir_giris(client: AsyncClient, email: str, parola: str = "supersecret1") -> dict:
    r = await client.post("/api/musavir/auth/login", json={"email": email, "password": parola})
    assert r.status_code == 200, r.text
    giris = {
        "access_token": r.json()["access_token"],
        "refresh_token": r.cookies.get(MUSAVIR_CEREZ),
        "csrf": r.cookies.get(MUSAVIR_CSRF_CEREZ),
    }
    client.cookies.clear()
    return giris


async def musavir_yenile(client: AsyncClient, refresh: str | None, csrf: str | None):
    cerezler = {MUSAVIR_CEREZ: refresh or "", MUSAVIR_CSRF_CEREZ: csrf or ""}
    yanit = await client.post(
        "/api/musavir/auth/refresh", cookies=cerezler, headers={"X-CSRF-Token": csrf or ""}
    )
    client.cookies.clear()
    return yanit


async def verify_musavir_email(email: str) -> None:
    await musavir_eposta_dogrula(email)


async def _tenant_id(client: AsyncClient, t: dict) -> str:
    return jwt.decode(
        t["tokens"]["access_token"], get_settings().jwt_secret, algorithms=["HS256"]
    )["tenant_id"]


@pytest.fixture
def make_musavir(client: AsyncClient):
    async def _make(email: str | None = None, verified: bool = True) -> dict:
        email = email or f"m-{uuid.uuid4().hex[:10]}@example.com"
        r = await client.post(
            "/api/musavir/auth/register",
            json={"email": email, "password": "supersecret1", "ad": "Mali Musavir"},
        )
        assert r.status_code == 201, r.text
        if not verified:
            return {"email": email, "tokens": None, "headers": None}
        await verify_musavir_email(email)
        giris = await musavir_giris(client, email)
        return {
            "email": email,
            "tokens": {"access_token": giris["access_token"], "refresh_token": giris["refresh_token"], "csrf": giris["csrf"]},
            "headers": _h(giris["access_token"]),
        }

    return _make


async def _link(client: AsyncClient, t: dict, m: dict) -> tuple[str, str]:
    r = await client.post("/api/musavir-davet", json={"email": m["email"]}, headers=t["headers"])
    assert r.status_code == 201, r.text
    return r.json()["id"], r.json()["kod"]


async def _accept(client: AsyncClient, m: dict, kod: str) -> None:
    r = await client.post("/api/musavir/davetler/kabul", json={"kod": kod}, headers=m["headers"])
    assert r.status_code == 204, r.text


async def _connect(client: AsyncClient, t: dict, m: dict) -> str:
    link, kod = await _link(client, t, m)
    await _accept(client, m, kod)
    return link


async def _tenant_token(client: AsyncClient, m: dict, t: dict) -> dict:
    tid = await _tenant_id(client, t)
    r = await client.post(f"/api/musavir/firmalar/{tid}/token", headers=m["headers"])
    assert r.status_code == 200, r.text
    return _h(r.json()["access_token"])


async def test_davet_kabul_firma_listesi(client: AsyncClient, make_tenant, make_musavir) -> None:
    t = await make_tenant()
    m = await make_musavir()
    assert (await client.get("/api/musavir/firmalar", headers=m["headers"])).json() == []
    _, kod = await _link(client, t, m)
    assert (await client.get("/api/musavir/firmalar", headers=m["headers"])).json() == []
    await _accept(client, m, kod)
    firmalar = (await client.get("/api/musavir/firmalar", headers=m["headers"])).json()
    assert [f["slug"] for f in firmalar] == [t["slug"]]
    assert firmalar[0]["tenant_id"] == await _tenant_id(client, t)
    listed = (await client.get("/api/musavir-davet", headers=t["headers"])).json()
    assert [x["durum"] for x in listed] == ["aktif"]
    me = await client.get("/api/musavir/me", headers=m["headers"])
    assert me.json()["email"] == m["email"]


async def test_davet_hesap_yokken_kodla_kabul(
    client: AsyncClient, make_tenant, make_musavir
) -> None:
    t = await make_tenant()
    email = f"later-{uuid.uuid4().hex[:8]}@example.com"
    r = await client.post("/api/musavir-davet", json={"email": email}, headers=t["headers"])
    assert r.status_code == 201 and "musavir_id" not in r.json()
    kod = r.json()["kod"]
    dup = await client.post("/api/musavir-davet", json={"email": email}, headers=t["headers"])
    assert dup.status_code == 409
    m = await make_musavir(email)
    assert (await client.get("/api/musavir/firmalar", headers=m["headers"])).json() == []
    await _accept(client, m, kod)
    assert len((await client.get("/api/musavir/firmalar", headers=m["headers"])).json()) == 1


async def test_kabul_yanlis_kod_baska_musavir(client: AsyncClient, make_tenant, make_musavir) -> None:
    t = await make_tenant()
    a = await make_musavir()
    b = await make_musavir()
    _, kod = await _link(client, t, a)
    r = await client.post("/api/musavir/davetler/kabul", json={"kod": "yanlis"}, headers=b["headers"])
    assert r.status_code == 404
    assert (await client.get("/api/musavir/firmalar", headers=b["headers"])).json() == []
    tid = await _tenant_id(client, t)
    assert (await client.post(f"/api/musavir/firmalar/{tid}/token", headers=b["headers"])).status_code == 403


async def test_davet_sadece_admin(client: AsyncClient, make_tenant, make_musavir) -> None:
    t = await make_tenant()
    m = await make_musavir()
    await _connect(client, t, m)
    tt = await _tenant_token(client, m, t)
    assert (await client.get("/api/musavir-davet", headers=tt)).status_code == 403
    assert (await client.post("/api/musavir-davet", json={"email": "x@example.com"}, headers=tt)).status_code == 403
    assert (await client.get("/api/musavir-davet")).status_code == 401


async def test_baglantisiz_tenant_icin_token_verilmez(
    client: AsyncClient, make_tenant, make_musavir
) -> None:
    t = await make_tenant()
    m = await make_musavir()
    tid = await _tenant_id(client, t)
    assert (await client.post(f"/api/musavir/firmalar/{tid}/token", headers=m["headers"])).status_code == 403
    rnd = uuid.uuid4()
    assert (await client.post(f"/api/musavir/firmalar/{rnd}/token", headers=m["headers"])).status_code == 403


async def test_davet_durumunda_token_yok(client: AsyncClient, make_tenant, make_musavir) -> None:
    t = await make_tenant()
    m = await make_musavir()
    await _link(client, t, m)
    tid = await _tenant_id(client, t)
    assert (await client.post(f"/api/musavir/firmalar/{tid}/token", headers=m["headers"])).status_code == 403


async def test_iptal_sonrasi_eski_token_hemen_gecersiz(
    client: AsyncClient, make_tenant, make_musavir
) -> None:
    t = await make_tenant()
    m = await make_musavir()
    link = await _connect(client, t, m)
    tt = await _tenant_token(client, m, t)
    assert (await client.get("/api/cari", headers=tt)).status_code == 200

    r = await client.delete(f"/api/musavir-davet/{link}", headers=t["headers"])
    assert r.status_code == 204
    assert (await client.delete(f"/api/musavir-davet/{link}", headers=t["headers"])).status_code == 404
    assert (await client.get("/api/musavir/firmalar", headers=m["headers"])).json() == []
    tid = await _tenant_id(client, t)
    assert (await client.post(f"/api/musavir/firmalar/{tid}/token", headers=m["headers"])).status_code == 403

    assert (await client.get("/api/cari", headers=tt)).status_code == 403

    claims = jwt.decode(tt["Authorization"].split()[1], get_settings().jwt_secret, algorithms=["HS256"])
    ttl = claims["exp"] - claims["iat"]
    assert ttl <= 15 * 60

    expired = jwt.encode(
        {**claims, "exp": datetime.now(timezone.utc) - timedelta(seconds=1)},
        get_settings().jwt_secret,
        algorithm="HS256",
    )
    assert (await client.get("/api/cari", headers=_h(expired))).status_code == 401


async def test_yeniden_davet_iptal_sonrasi(client: AsyncClient, make_tenant, make_musavir) -> None:
    t = await make_tenant()
    m = await make_musavir()
    link = await _connect(client, t, m)
    await client.delete(f"/api/musavir-davet/{link}", headers=t["headers"])
    assert (await client.get("/api/musavir-davet", headers=t["headers"])).json() == []
    await _connect(client, t, m)
    assert len((await client.get("/api/musavir/firmalar", headers=m["headers"])).json()) == 1


async def test_tenant_token_salt_okunur(client: AsyncClient, make_tenant, make_musavir) -> None:
    t = await make_tenant()
    m = await make_musavir()
    await _connect(client, t, m)
    created = await client.post(
        "/api/cari", json={"unvan": "Acme", "vergi_no": None, "tip": "musteri"}, headers=t["headers"]
    )
    cid = created.json()["id"]
    tt = await _tenant_token(client, m, t)
    got = await client.get("/api/cari", headers=tt)
    assert got.status_code == 200 and [c["id"] for c in got.json()] == [cid]
    assert (await client.get(f"/api/cari/{cid}", headers=tt)).status_code == 200
    body = {"unvan": "X", "vergi_no": None, "tip": "musteri"}
    assert (await client.post("/api/cari", json=body, headers=tt)).status_code == 403
    assert (await client.patch(f"/api/cari/{cid}", json={"tip": "tedarikci"}, headers=tt)).status_code == 403
    assert (await client.delete(f"/api/cari/{cid}", headers=tt)).status_code == 403
    assert (await client.put(f"/api/cari/{cid}", json=body, headers=tt)).status_code in (403, 405)
    still = await client.get(f"/api/cari/{cid}", headers=t["headers"])
    assert still.json()["tip"] == "musteri"


async def test_capraz_musavir_tenant_izolasyonu(
    client: AsyncClient, make_tenant, make_musavir
) -> None:
    ta, tb = await make_tenant(), await make_tenant()
    ma, mb = await make_musavir(), await make_musavir()
    await _connect(client, ta, ma)
    await _connect(client, tb, mb)
    ca = (
        await client.post("/api/cari", json={"unvan": "A-cari", "vergi_no": None, "tip": "musteri"}, headers=ta["headers"])
    ).json()["id"]
    cb = (
        await client.post("/api/cari", json={"unvan": "B-cari", "vergi_no": None, "tip": "musteri"}, headers=tb["headers"])
    ).json()["id"]
    tta = await _tenant_token(client, ma, ta)
    ttb = await _tenant_token(client, mb, tb)
    assert [c["id"] for c in (await client.get("/api/cari", headers=tta)).json()] == [ca]
    assert [c["id"] for c in (await client.get("/api/cari", headers=ttb)).json()] == [cb]
    assert (await client.get(f"/api/cari/{cb}", headers=tta)).status_code == 404
    assert (await client.get(f"/api/cari/{ca}", headers=ttb)).status_code == 404
    tid_b = await _tenant_id(client, tb)
    assert (await client.post(f"/api/musavir/firmalar/{tid_b}/token", headers=ma["headers"])).status_code == 403
    assert [f["slug"] for f in (await client.get("/api/musavir/firmalar", headers=ma["headers"])).json()] == [ta["slug"]]


async def test_token_turleri_karismaz(client: AsyncClient, make_tenant, make_musavir) -> None:
    t = await make_tenant()
    m = await make_musavir()
    await _connect(client, t, m)
    assert (await client.get("/api/cari", headers=m["headers"])).status_code == 401
    refresh_as_access = _h(m["tokens"]["refresh_token"])
    assert (await client.get("/api/musavir/me", headers=refresh_as_access)).status_code == 401
    assert (await client.get("/api/musavir/me", headers=t["headers"])).status_code == 401
    tt = await _tenant_token(client, m, t)
    assert (await client.get("/api/musavir/me", headers=tt)).status_code == 401
    assert (await client.get("/api/musavir/firmalar", headers=tt)).status_code == 401
    r = await musavir_yenile(client, tt["Authorization"].split()[1], m["tokens"]["csrf"])
    assert r.status_code == 401
    r = await client.post("/api/auth/refresh", json={"refresh_token": m["tokens"]["refresh_token"]})
    assert r.status_code != 200


async def test_musavir_login_refresh(client: AsyncClient, make_musavir) -> None:
    m = await make_musavir()
    r = await client.post("/api/musavir/auth/login", json={"email": m["email"], "password": "supersecret1"})
    assert r.status_code == 200
    assert set(r.json()) == {"access_token", "token_type"}
    claims = jwt.decode(r.json()["access_token"], get_settings().jwt_secret, algorithms=["HS256"])
    assert claims["kind"] == "musavir" and "tenant_id" not in claims and "roles" not in claims
    bad = await client.post("/api/musavir/auth/login", json={"email": m["email"], "password": "wrongpass12"})
    assert bad.status_code == 401
    refresh, csrf = r.cookies.get(MUSAVIR_CEREZ), r.cookies.get(MUSAVIR_CSRF_CEREZ)
    client.cookies.clear()
    rf = await musavir_yenile(client, refresh, csrf)
    assert rf.status_code == 200
    assert (await client.get("/api/musavir/me", headers=_h(rf.json()["access_token"]))).status_code == 200
    dup = await client.post(
        "/api/musavir/auth/register", json={"email": m["email"].upper(), "password": "supersecret1", "ad": "x"}
    )
    assert dup.status_code == 201


async def test_tenant_token_auth_me_tanimli(client: AsyncClient, make_tenant, make_musavir) -> None:
    t = await make_tenant()
    m = await make_musavir()
    await _connect(client, t, m)
    tt = await _tenant_token(client, m, t)
    claims = jwt.decode(tt["Authorization"].split()[1], get_settings().jwt_secret, algorithms=["HS256"])
    assert claims["roles"] == ["musavir"] and claims["kind"] == "musavir_tenant"
    assert claims["musavir_id"] and claims["tenant_id"]
    assert (await client.get("/api/auth/me", headers=tt)).status_code == 404
    assert (await client.post("/api/auth/login", json={"tenant_slug": t["slug"], "email": m["email"], "password": "supersecret1"})).status_code == 401


async def test_ayni_email_tenant_kullanici_ve_musavir_ayri(
    client: AsyncClient, make_tenant, make_musavir
) -> None:
    t = await make_tenant()
    m = await make_musavir(t["email"])
    assert m["email"] == t["email"]
    r = await client.post("/api/musavir/auth/login", json={"email": t["email"], "password": t["password"]})
    assert r.status_code == 200
    claims = jwt.decode(r.json()["access_token"], get_settings().jwt_secret, algorithms=["HS256"])
    assert claims["kind"] == "musavir"
    r2 = await client.post(
        "/api/auth/login", json={"tenant_slug": t["slug"], "email": t["email"], "password": t["password"]}
    )
    assert r2.status_code == 200
    user_claims = jwt.decode(r2.json()["access_token"], get_settings().jwt_secret, algorithms=["HS256"])
    assert user_claims["sub"] != claims["sub"] and "kind" not in user_claims
    me = await client.get("/api/auth/me", headers=t["headers"])
    assert me.status_code == 200 and me.json()["roles"] == ["yonetici"]
    assert (await client.get("/api/musavir/me", headers=t["headers"])).status_code == 401
    assert (await client.get("/api/auth/me", headers=m["headers"])).status_code == 401


async def _fatura_onayli(client: AsyncClient, t: dict, cari: str, fiyat: str, onayla: bool) -> None:
    r = await client.post(
        "/api/fatura",
        json={
            "tip": "satis",
            "cari_id": cari,
            "satirlar": [{"urun_id": None, "miktar": "1", "birim_fiyat": fiyat, "kdv_orani": 20}],
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    if onayla:
        o = await client.post(f"/api/fatura/{r.json()['id']}/onayla", headers=t["headers"])
        assert o.status_code == 200, o.text


async def test_ozet_firmalari_dogru_toplar(client: AsyncClient, make_tenant, make_musavir) -> None:
    ta, tb, tc = await make_tenant(), await make_tenant(), await make_tenant()
    m = await make_musavir()
    await _connect(client, ta, m)
    await _connect(client, tb, m)
    ca = (await client.post("/api/cari", json={"unvan": "A", "vergi_no": None, "tip": "musteri"}, headers=ta["headers"])).json()["id"]
    cb = (await client.post("/api/cari", json={"unvan": "B", "vergi_no": None, "tip": "musteri"}, headers=tb["headers"])).json()["id"]
    await client.post("/api/cari", json={"unvan": "C", "vergi_no": None, "tip": "musteri"}, headers=tc["headers"])
    await _fatura_onayli(client, ta, ca, "100", True)
    await _fatura_onayli(client, ta, ca, "50", False)
    await _fatura_onayli(client, tb, cb, "200", True)
    await _fatura_onayli(client, tb, cb, "300", True)
    r = await client.get("/api/musavir/ozet", headers=m["headers"])
    assert r.status_code == 200, r.text
    by_slug = {x["slug"]: x for x in r.json()}
    assert set(by_slug) == {ta["slug"], tb["slug"]}
    a, b = by_slug[ta["slug"]], by_slug[tb["slug"]]
    assert a["hata"] is None and b["hata"] is None
    assert Decimal(a["cari_bakiye"]) == Decimal("120")
    assert a["taslak_fatura_sayisi"] == 1
    assert Decimal(a["ay_onayli_satis_matrah"]) == Decimal("100")
    assert Decimal(b["cari_bakiye"]) == Decimal("600")
    assert b["taslak_fatura_sayisi"] == 0
    assert Decimal(b["ay_onayli_satis_matrah"]) == Decimal("500")
    assert (await client.get("/api/musavir/ozet")).status_code == 401
    assert (await client.get("/api/musavir/ozet", headers=ta["headers"])).status_code == 401


async def test_ozet_bir_firma_hatasi_digerini_bozmaz(
    client: AsyncClient, make_tenant, make_musavir, monkeypatch
) -> None:
    from app.modules.musavir import service

    ta, tb = await make_tenant(), await make_tenant()
    m = await make_musavir()
    await _connect(client, ta, m)
    await _connect(client, tb, m)
    bad_id = uuid.UUID(await _tenant_id(client, ta))
    real = service.set_tenant

    async def flaky(session, tenant_id):
        if tenant_id == bad_id:
            raise RuntimeError("boom")
        await real(session, tenant_id)

    monkeypatch.setattr(service, "set_tenant", flaky)
    r = await client.get("/api/musavir/ozet", headers=m["headers"])
    assert r.status_code == 200
    by_slug = {x["slug"]: x for x in r.json()}
    assert by_slug[ta["slug"]]["hata"] is not None and by_slug[ta["slug"]]["cari_bakiye"] is None
    assert by_slug[tb["slug"]]["hata"] is None and by_slug[tb["slug"]]["cari_bakiye"] is not None


async def test_rapor_tenant_token_ile_okunur(client: AsyncClient, make_tenant, make_musavir) -> None:
    t = await make_tenant()
    m = await make_musavir()
    await _connect(client, t, m)
    tt = await _tenant_token(client, m, t)
    paths = ["/api/rapor/cari-bakiyeler", "/api/rapor/stok-durumu", "/api/rapor/satis-ozeti", "/api/rapor/kasa-ozeti"]
    for p in paths:
        resp = await client.get(p, headers=tt)
        assert resp.status_code != 403 and resp.status_code != 401, p
