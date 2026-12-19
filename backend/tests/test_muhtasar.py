from __future__ import annotations

import io
import uuid
from decimal import Decimal

from httpx import AsyncClient
from openpyxl import load_workbook
from sqlalchemy import text

from app.core.db import get_sessionmaker, set_tenant
from tests.test_muhasebe_oto import _fisler, _kalemler_by_kod, _kur


async def _cari(client: AsyncClient, t: dict, vergi_no: str | None = "1234567890", unvan: str = "Serbest Meslek Ltd") -> str:
    r = await client.post(
        "/api/cari",
        json={"unvan": unvan, "vergi_no": vergi_no, "tip": "tedarikci", **({"ad": unvan.rsplit(" ", 1)[0], "soyad": unvan.rsplit(" ", 1)[1]} if vergi_no and len(vergi_no) == 11 else {})},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _s(birim_fiyat: str, kdv: int = 20, **kw) -> dict:
    base = {"miktar": "1", "birim_fiyat": birim_fiyat, "kdv_orani": kdv}
    base.update(kw)
    return base


async def _fatura(
    client: AsyncClient,
    t: dict,
    cari: str,
    satirlar: list[dict],
    tip: str = "alis",
    tarih: str | None = None,
    onayla: bool = True,
    iptal: bool = False,
) -> dict:
    body: dict = {"tip": tip, "cari_id": cari, "satirlar": satirlar}
    if tarih:
        body["tarih"] = tarih
    r = await client.post("/api/fatura", json=body, headers=t["headers"])
    assert r.status_code == 201, r.text
    f = r.json()
    if onayla:
        r = await client.post(f"/api/fatura/{f['id']}/onayla", headers=t["headers"])
        assert r.status_code == 200, r.text
        f = r.json()
    if iptal:
        r = await client.post(f"/api/fatura/{f['id']}/iptal", headers=t["headers"])
        assert r.status_code == 200, r.text
        f = r.json()
    return f


async def _muhtasar(client: AsyncClient, t: dict, **params) -> dict:
    q = {"yil": 2026, "ay": 9, **params}
    r = await client.get("/api/beyan/muhtasar", params=q, headers=t["headers"])
    assert r.status_code == 200, r.text
    return r.json()


async def test_stopaj_tutari_ve_net_odeme(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    f = await _fatura(
        client, t, cari,
        [_s("1000", 20, stopaj_turu="serbest_meslek")],
        tarih="2026-09-10",
    )
    satir = f["satirlar"][0]
    assert satir["stopaj_turu"] == "serbest_meslek"
    assert Decimal(satir["stopaj_orani"]) == Decimal("20")
    assert Decimal(satir["stopaj_tutar"]) == Decimal("200")
    assert Decimal(f["stopaj_toplam"]) == Decimal("200")
    assert Decimal(f["genel_toplam"]) == Decimal("1000")
    assert Decimal(f["stopaj_toplam_tl"]) == Decimal("200")
    assert Decimal(f["genel_toplam_tl"]) == Decimal("1000")
    r = await client.get(f"/api/cari-hareket/bakiye/{cari}", headers=t["headers"])
    assert r.status_code == 200, r.text
    assert Decimal(r.json()["bakiye"]) == Decimal("-1000")


async def test_stopaj_oranlari_sabit_tablo(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    beklenen = {
        "kira": Decimal("20"),
        "ciftci_alim_2": Decimal("2"),
        "ciftci_alim_4": Decimal("4"),
    }
    for tur, oran in beklenen.items():
        f = await _fatura(client, t, cari, [_s("500", 0, stopaj_turu=tur)], tarih="2026-09-11", onayla=False)
        assert Decimal(f["satirlar"][0]["stopaj_orani"]) == oran
        assert Decimal(f["satirlar"][0]["stopaj_tutar"]) == oran * Decimal("5")


async def test_stopaj_yuvarlama_half_up(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    f = await _fatura(
        client, t, cari,
        [_s("33.33", 0, stopaj_turu="ciftci_alim_2")],
        tarih="2026-09-12",
        onayla=False,
    )
    assert Decimal(f["satirlar"][0]["stopaj_tutar"]) == Decimal("0.67")


async def test_kdv_tevkifati_ve_stopaj_birlikte(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    f = await _fatura(
        client, t, cari,
        [_s("1000", 20, tevkifat_kodu="624", tevkifat_pay=2, tevkifat_payda=10, stopaj_turu="serbest_meslek")],
        tarih="2026-09-13",
    )
    assert Decimal(f["tevkifat_toplam"]) == Decimal("40")
    assert Decimal(f["stopaj_toplam"]) == Decimal("200")
    assert Decimal(f["genel_toplam"]) == Decimal("960")
    assert Decimal(f["genel_toplam_tl"]) == Decimal("960")
    r = await client.get(f"/api/cari-hareket/bakiye/{cari}", headers=t["headers"])
    assert Decimal(r.json()["bakiye"]) == Decimal("-960")


async def test_stopaj_yalniz_alista(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    r = await client.post(
        "/api/fatura",
        json={"tip": "satis", "cari_id": cari, "satirlar": [_s("100", 20, stopaj_turu="kira")]},
        headers=t["headers"],
    )
    assert r.status_code == 422, r.text


async def test_bilinmeyen_stopaj_turu_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    r = await client.post(
        "/api/fatura",
        json={"tip": "alis", "cari_id": cari, "satirlar": [_s("100", 20, stopaj_turu="yok")]},
        headers=t["headers"],
    )
    assert r.status_code == 422, r.text


async def test_taslakta_stopaj_guncellenir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    f = await _fatura(client, t, cari, [_s("1000", 20, stopaj_turu="kira")], tarih="2026-09-14", onayla=False)
    assert Decimal(f["stopaj_toplam"]) == Decimal("200")
    r = await client.patch(
        f"/api/fatura/{f['id']}",
        json={"satirlar": [_s("1000", 20, stopaj_turu="serbest_meslek")]},
        headers=t["headers"],
    )
    assert r.status_code == 200, r.text
    assert Decimal(r.json()["stopaj_toplam"]) == Decimal("200")
    assert r.json()["satirlar"][0]["stopaj_turu"] == "serbest_meslek"
    r = await client.patch(
        f"/api/fatura/{f['id']}",
        json={"satirlar": [_s("1000", 20)]},
        headers=t["headers"],
    )
    assert Decimal(r.json()["stopaj_toplam"]) == Decimal("0")
    assert Decimal(r.json()["genel_toplam"]) == Decimal("1200")


async def test_muhtasar_ozeti_iptal_ve_taslak_haric(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    cari2 = await _cari(client, t, vergi_no="10000000146", unvan="Ayşe Kira")
    await _fatura(client, t, cari, [_s("1000", 20, stopaj_turu="serbest_meslek")], tarih="2026-09-01")
    await _fatura(client, t, cari, [_s("500", 20, stopaj_turu="serbest_meslek")], tarih="2026-09-30")
    await _fatura(client, t, cari2, [_s("2000", 0, stopaj_turu="kira")], tarih="2026-09-15")
    await _fatura(client, t, cari, [_s("9000", 20, stopaj_turu="serbest_meslek")], tarih="2026-09-16", iptal=True)
    await _fatura(client, t, cari, [_s("7000", 20, stopaj_turu="serbest_meslek")], tarih="2026-09-17", onayla=False)
    await _fatura(client, t, cari, [_s("8000", 20, stopaj_turu="serbest_meslek")], tarih="2026-08-31")
    await _fatura(client, t, cari, [_s("8000", 20, stopaj_turu="serbest_meslek")], tarih="2026-10-01")
    await _fatura(client, t, cari, [_s("100", 20)], tarih="2026-09-18")
    d = await _muhtasar(client, t)
    ozet = {o["stopaj_turu"]: o for o in d["ozet"]}
    assert set(ozet) == {"kira", "serbest_meslek"}
    sm = ozet["serbest_meslek"]
    assert sm["satir_adedi"] == 2
    assert Decimal(sm["matrah"]) == Decimal("1500")
    assert Decimal(sm["kesilen_vergi"]) == Decimal("300")
    assert sm["dayanak"] == "GVK 94/2-b"
    kr = ozet["kira"]
    assert Decimal(kr["matrah"]) == Decimal("2000")
    assert Decimal(kr["kesilen_vergi"]) == Decimal("400")
    assert Decimal(d["toplam_matrah"]) == Decimal("3500")
    assert Decimal(d["toplam_kesilen_vergi"]) == Decimal("700")
    assert len(d["belgeler"]) == 3
    assert d["donem_bitis"] == "2026-09-30"
    assert d["uyarilar"] == []


async def test_muhtasar_vergi_no_eksik_uyari(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t, vergi_no=None, unvan="Vergisiz Kişi")
    await _fatura(client, t, cari, [_s("100", 20, stopaj_turu="kira")], tarih="2026-09-20")
    d = await _muhtasar(client, t)
    uy = {u["kod"]: u for u in d["uyarilar"]}
    assert uy["cari_vergi_no_eksik"]["adet"] == 1


async def test_muhtasar_bos_donem(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    await _fatura(client, t, cari, [_s("100", 20)], tip="alis", tarih="2026-09-21")
    d = await _muhtasar(client, t, ay=11)
    assert d["ozet"] == [] and d["belgeler"] == []
    assert Decimal(d["toplam_kesilen_vergi"]) == 0


async def test_stopajli_fatura_fis_uretmez_ve_listeye_duser(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await client.post("/api/muhasebe/baslat", headers=t["headers"])
    assert r.status_code == 200, r.text
    cari = await _cari(client, t)
    f = await _fatura(client, t, cari, [_s("1000", 20, stopaj_turu="serbest_meslek")], tarih="2026-09-22")
    r = await client.get("/api/muhasebe/fisler", params={"limit": 500}, headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.json() == []
    r = await client.get("/api/muhasebe/muhasebelestirilmemis", headers=t["headers"])
    assert r.status_code == 200, r.text
    assert f["id"] in [x["fatura_id"] for x in r.json()]


async def test_muhtasar_xlsx_ve_pdf(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    await _fatura(client, t, cari, [_s("1000", 20, stopaj_turu="serbest_meslek")], tarih="2026-09-23")
    r = await client.get("/api/beyan/muhtasar", params={"yil": 2026, "ay": 9, "format": "xlsx"}, headers=t["headers"])
    assert r.status_code == 200, r.text
    assert "spreadsheetml" in r.headers["content-type"]
    ws = load_workbook(io.BytesIO(r.content)).active
    rows = [[c.value for c in row] for row in ws.iter_rows()]
    toplam = next(row for row in rows if row[0] == "Toplam")
    assert Decimal(str(toplam[2])) == Decimal("1000") and Decimal(str(toplam[3])) == Decimal("200")
    r = await client.get("/api/beyan/muhtasar", params={"yil": 2026, "ay": 9, "format": "pdf"}, headers=t["headers"])
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/pdf")
    assert r.content.startswith(b"%PDF")


async def test_muhtasar_tenant_izolasyonu_ve_rls(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("a")
    b = await make_tenant("b")
    cari = await _cari(client, a)
    await _fatura(client, a, cari, [_s("1000", 20, stopaj_turu="kira")], tarih="2026-09-24")
    d = await _muhtasar(client, b)
    assert d["ozet"] == [] and d["belgeler"] == []
    tid_b = uuid.UUID((await client.get("/api/auth/me", headers=b["headers"])).json()["tenant_id"])
    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, tid_b)
            n = await s.scalar(text("SELECT count(*) FROM fatura_satirlari WHERE stopaj_turu IS NOT NULL"))
            assert n == 0


async def _muhasebelestirilmemis(client: AsyncClient, t: dict) -> list[dict]:
    r = await client.get("/api/muhasebe/muhasebelestirilmemis", headers=t["headers"])
    assert r.status_code == 200, r.text
    return r.json()


async def test_stopajli_alis_listede_stopaj_nedeni(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant, "stp-liste")
    cari = await _cari(client, t)
    f = await _fatura(client, t, cari, [_s("1000", 20, stopaj_turu="serbest_meslek")], tarih="2026-09-10")
    satir = next(x for x in await _muhasebelestirilmemis(client, t) if x["fatura_id"] == f["id"])
    assert satir["neden"] == "stopaj"


async def test_stopajli_alis_manuel_fis_net_ve_360(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant, "stp-fis")
    cari = await _cari(client, t)
    f = await _fatura(client, t, cari, [_s("1000", 20, stopaj_turu="serbest_meslek")], tarih="2026-09-10")
    r = await client.post(f"/api/muhasebe/fatura/{f['id']}/muhasebelestir", headers=t["headers"])
    assert r.status_code == 200, r.text
    kalem = _kalemler_by_kod(r.json())
    assert kalem["153"] == (Decimal("1000"), Decimal("0"))
    assert kalem["191"] == (Decimal("200"), Decimal("0"))
    assert kalem["320"] == (Decimal("0"), Decimal("1000"))
    assert kalem["360"] == (Decimal("0"), Decimal("200"))
    assert sum(b for b, _ in kalem.values()) == sum(a for _, a in kalem.values())
    assert all(x["fatura_id"] != f["id"] for x in await _muhasebelestirilmemis(client, t))


async def test_stopajli_fatura_ikinci_kez_muhasebelestirilemez(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant, "stp-ikinci")
    cari = await _cari(client, t)
    f = await _fatura(client, t, cari, [_s("500", 20, stopaj_turu="kira")], tarih="2026-09-10")
    r = await client.post(f"/api/muhasebe/fatura/{f['id']}/muhasebelestir", headers=t["headers"])
    assert r.status_code == 200, r.text
    r = await client.post(f"/api/muhasebe/fatura/{f['id']}/muhasebelestir", headers=t["headers"])
    assert r.status_code == 409, r.text


async def test_stopajli_fisler_dengeli_ve_kaynak_fatura(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant, "stp-denge")
    cari = await _cari(client, t)
    f = await _fatura(client, t, cari, [_s("1000", 20, stopaj_turu="ciftci_alim_2")], tarih="2026-09-10")
    await client.post(f"/api/muhasebe/fatura/{f['id']}/muhasebelestir", headers=t["headers"])
    fis = next(x for x in await _fisler(client, t) if x["kaynak_id"] == f["id"])
    borc = sum(Decimal(k["borc"]) for k in fis["kalemler"])
    alacak = sum(Decimal(k["alacak"]) for k in fis["kalemler"])
    assert borc == alacak == Decimal("1200")
    assert _kalemler_by_kod(fis)["360"] == (Decimal("0"), Decimal("20"))


async def test_stopaj_ve_tevkifat_birlikte_manuel_422(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant, "stp-tev")
    cari = await _cari(client, t)
    f = await _fatura(
        client, t, cari,
        [_s("1000", 20, tevkifat_kodu="624", tevkifat_pay=2, tevkifat_payda=10, stopaj_turu="serbest_meslek")],
        tarih="2026-09-13",
    )
    satir = next(x for x in await _muhasebelestirilmemis(client, t) if x["fatura_id"] == f["id"])
    assert satir["neden"] == "tevkifat"
    r = await client.post(f"/api/muhasebe/fatura/{f['id']}/muhasebelestir", headers=t["headers"])
    assert r.status_code == 422, r.text
    assert "Manuel muhasebeleştirme gerekli" in r.text
