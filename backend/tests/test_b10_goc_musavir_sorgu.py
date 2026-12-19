from __future__ import annotations

import io
import uuid
from decimal import Decimal

from httpx import AsyncClient
from openpyxl import Workbook
from sqlalchemy import event

from app.core.db import get_engine, get_sessionmaker
from app.modules.musavir import service as musavir_service
from tests.test_musavir import _connect, make_musavir


def _xlsx(rows: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


class _SorguSayaci:
    def __init__(self, tablo: str) -> None:
        self.tablo = tablo
        self.sayi = 0

    def __call__(self, conn, cursor, statement, parameters, context, executemany) -> None:
        s = statement.lstrip().upper()
        if s.startswith("SELECT") and self.tablo in statement:
            self.sayi += 1


def _dinle(tablo: str) -> _SorguSayaci:
    sayac = _SorguSayaci(tablo)
    event.listen(get_engine().sync_engine, "before_cursor_execute", sayac)
    return sayac


def _birak(sayac: _SorguSayaci) -> None:
    event.remove(get_engine().sync_engine, "before_cursor_execute", sayac)


async def _goc_acilis_sorgu_sayisi(client: AsyncClient, make_tenant, cari_adedi: int) -> int:
    t = await make_tenant()
    rows: list[list] = [["Vergi No", "Firma Adı", "Borç", "Alacak", "Bakiye"]]
    for i in range(cari_adedi):
        ad = f"Firma {uuid.uuid4().hex[:8]}"
        r = await client.post(
            "/api/cari", json={"unvan": ad, "vergi_no": None, "tip": "musteri"}, headers=t["headers"]
        )
        assert r.status_code == 201, r.text
        rows.append([None, ad, str(100 + i), None, str(100 + i)])
    sayac = _dinle("cari_hareket")
    try:
        r = await client.post(
            "/api/goc/uygula/acilis-bakiye",
            files={"dosya": ("a.xlsx", _xlsx(rows), "application/octet-stream")},
            params={"tarih": "2026-01-01"},
            headers=t["headers"],
        )
    finally:
        _birak(sayac)
    assert r.status_code == 200, r.text
    assert len(r.json()["cariler"]) == cari_adedi
    assert r.json()["mutabakat"]["uyusuyor"] is True
    return sayac.sayi


async def test_goc_mutabakat_sorgu_sayisi_cari_sayisindan_bagimsiz(client: AsyncClient, make_tenant) -> None:
    kucuk = await _goc_acilis_sorgu_sayisi(client, make_tenant, 2)
    buyuk = await _goc_acilis_sorgu_sayisi(client, make_tenant, 6)
    assert kucuk == buyuk
    assert buyuk <= 4


async def test_musavir_ozet_firma_basina_tek_sorgu_ve_sayfalama(
    client: AsyncClient, make_tenant, make_musavir
) -> None:
    ta, tb, tc = await make_tenant(), await make_tenant(), await make_tenant()
    m = await make_musavir()
    for t in (ta, tb, tc):
        await _connect(client, t, m)
        r = await client.post(
            "/api/cari", json={"unvan": "X", "vergi_no": None, "tip": "musteri"}, headers=t["headers"]
        )
        assert r.status_code == 201, r.text
    musavir_id = uuid.UUID(await _musavir_id(m))

    async with get_sessionmaker()() as s:
        async with s.begin():
            tum = await musavir_service.ozet(s, musavir_id)
    assert len(tum) == 3 and all(x.hata is None for x in tum)

    async with get_sessionmaker()() as s:
        async with s.begin():
            sayfa = await musavir_service.ozet(s, musavir_id, limit=2, offset=1)
    assert [x.tenant_id for x in sayfa] == [x.tenant_id for x in tum[1:3]]

    async with get_sessionmaker()() as s:
        async with s.begin():
            bos = await musavir_service.ozet(s, musavir_id, limit=2, offset=5)
    assert bos == []

    async with get_sessionmaker()() as s:
        async with s.begin():
            sayac = _dinle("cari_hareket")
            try:
                await musavir_service.ozet(s, musavir_id)
            finally:
                _birak(sayac)
    assert sayac.sayi == 3


async def _musavir_id(m: dict) -> str:
    import jwt

    from app.core.config import get_settings

    return jwt.decode(m["tokens"]["access_token"], get_settings().jwt_secret, algorithms=["HS256"])["musavir_id"]
