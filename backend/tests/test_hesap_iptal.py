from __future__ import annotations

import uuid
from datetime import datetime, timedelta

import jwt
import pytest
from fastapi import HTTPException
from httpx import AsyncClient
from sqlalchemy import text
from starlette.requests import Request

from app.core.config import get_settings
from app.core.db import get_sessionmaker
from app.modules.hesap.iptal import IPTAL_MESAJI, iptal_yazma_kontrolu


def _istek(metod: str, yol: str) -> Request:
    return Request({"type": "http", "method": metod, "path": yol, "headers": []})


async def _sure_gecir(tenant_id: str) -> None:
    async with get_sessionmaker()() as s:
        async with s.begin():
            await s.execute(
                text("UPDATE tenants SET silinme_planlanan = now() - interval '1 day' WHERE id = :id"),
                {"id": uuid.UUID(tenant_id)},
            )


async def test_durum_varsayilan_aktif(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("hesapd")
    r = await client.get("/api/hesap/durum", headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.json() == {"iptal": False, "iptal_tarihi": None, "silinme_planlanan": None}


async def test_yanlis_parola_iptal_etmez(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("hesapy")
    r = await client.post("/api/hesap/iptal", json={"parola": "yanlis-parola"}, headers=t["headers"])
    assert r.status_code == 403, r.text
    assert r.json()["detail"] == "Parola hatalı"
    assert (await client.get("/api/hesap/durum", headers=t["headers"])).json()["iptal"] is False


async def test_iptal_yetkisiz_401(client: AsyncClient) -> None:
    r = await client.post("/api/hesap/iptal", json={"parola": "supersecret1"})
    assert r.status_code == 401


async def test_iptal_geri_al_akisi(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("hesapi")
    h = t["headers"]
    r = await client.post("/api/hesap/iptal", json={"parola": t["password"], "gerekce": "Test"}, headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["iptal"] is True
    iptal = datetime.fromisoformat(body["iptal_tarihi"])
    silinme = datetime.fromisoformat(body["silinme_planlanan"])
    assert timedelta(days=29, hours=23) < silinme - iptal < timedelta(days=30, hours=1)

    assert (await client.post("/api/hesap/iptal", json={"parola": t["password"]}, headers=h)).status_code == 409

    login = await client.post(
        "/api/auth/login", json={"tenant_slug": t["slug"], "email": t["email"], "password": t["password"]}
    )
    assert login.status_code == 200, login.text

    export = await client.get("/api/disa-aktar/tam", headers=h)
    assert export.status_code == 200 and export.content[:4] == b"PK\x03\x04"

    r = await client.post("/api/hesap/iptal-geri-al", headers=h)
    assert r.status_code == 200, r.text
    assert r.json() == {"iptal": False, "iptal_tarihi": None, "silinme_planlanan": None}
    assert (await client.post("/api/hesap/iptal-geri-al", headers=h)).status_code == 409


async def test_geri_al_sure_dolunca_reddedilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("hesapg")
    h = t["headers"]
    assert (await client.post("/api/hesap/iptal", json={"parola": t["password"]}, headers=h)).status_code == 200
    await _sure_gecir(_tenant_id(t))
    r = await client.post("/api/hesap/iptal-geri-al", headers=h)
    assert r.status_code == 409
    assert r.json()["detail"] == "Geri alma süresi doldu"


def _tenant_id(t: dict) -> str:
    return jwt.decode(t["tokens"]["access_token"], get_settings().jwt_secret, algorithms=["HS256"])["tenant_id"]


async def test_iptal_yazma_kontrolu_engeller(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("hesapyz")
    tid = uuid.UUID(_tenant_id(t))
    await iptal_yazma_kontrolu(_istek("POST", "/api/cari"), tid)
    assert (await client.post("/api/hesap/iptal", json={"parola": t["password"]}, headers=t["headers"])).status_code == 200
    with pytest.raises(HTTPException) as hata:
        await iptal_yazma_kontrolu(_istek("POST", "/api/cari"), tid)
    assert hata.value.status_code == 403
    assert hata.value.detail == IPTAL_MESAJI
    await iptal_yazma_kontrolu(_istek("GET", "/api/cari"), tid)
    await iptal_yazma_kontrolu(_istek("POST", "/api/hesap/iptal-geri-al"), tid)
