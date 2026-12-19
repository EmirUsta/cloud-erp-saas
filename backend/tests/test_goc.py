from __future__ import annotations

import io
from decimal import Decimal

from httpx import AsyncClient
from openpyxl import Workbook, load_workbook
from sqlalchemy import func, select

from app.core.db import get_sessionmaker, set_tenant
from app.modules.cari.models import Cari
from app.modules.cari_hareket.models import CariHareket
from app.modules.stok.models import StokHareket, Urun

XLSX = ("a.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def _xlsx(rows: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _f(data: bytes, name: str = "a.xlsx") -> dict:
    return {"dosya": (name, data, "application/octet-stream")}


async def _post(client: AsyncClient, t: dict, yol: str, tur: str, data: bytes, name: str = "a.xlsx", **params):
    return await client.post(f"/api/goc/{yol}/{tur}", files=_f(data, name), params=params, headers=t["headers"])


async def _count(t: dict, model) -> int:
    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, t["tokens"].get("tenant_id") or await _tid(s, t))
            return await s.scalar(select(func.count()).select_from(model))


async def _tid(s, t):
    from app.modules.identity.models import Tenant

    return await s.scalar(select(Tenant.id).where(Tenant.slug == t["slug"]))


async def _cari(client, t, vergi="1234567890", unvan="Alfa"):
    r = await client.post(
        "/api/cari", json={"unvan": unvan, "vergi_no": vergi, "tip": "musteri"}, headers=t["headers"]
    )
    assert r.status_code == 201, r.text
    return r.json()


async def test_sablon_roundtrip(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    for tur in ("cari", "stok", "acilis-bakiye"):
        r = await client.get(f"/api/goc/sablon/{tur}", params={"format": "xlsx"}, headers=t["headers"])
        assert r.status_code == 200
        ws = load_workbook(io.BytesIO(r.content)).active
        assert str(ws.cell(2, 1).value).startswith("ÖRNEK") or ws.cell(2, 2).value
    r = await client.get("/api/goc/sablon/cari", headers=t["headers"])
    wb = load_workbook(io.BytesIO(r.content))
    ws = wb.active
    assert [c.value for c in ws[1]][:2] == ["Ünvan", "Vergi No"]
    ws.delete_rows(2)
    ws.append(["Beta Ltd", "9876543217", "tedarikci", "555", "b@x.com", "Adres", "Ankara", "Çankaya", "VD"])
    buf = io.BytesIO()
    wb.save(buf)
    r = await _post(client, t, "uygula", "cari", buf.getvalue())
    assert r.status_code == 200, r.text
    assert r.json()["olusturulan"] == 1
    lst = (await client.get("/api/cari", headers=t["headers"])).json()
    assert lst[0]["unvan"] == "Beta Ltd" and lst[0]["tip"] == "tedarikci" and lst[0]["ilce"] == "Çankaya"

    r = await client.get("/api/goc/sablon/stok", headers=t["headers"])
    wb = load_workbook(io.BytesIO(r.content))
    wb.active.delete_rows(2)
    wb.active.append(["S1", "Urun", "adet", 20, "10,5", "15,25", 5])
    buf = io.BytesIO()
    wb.save(buf)
    r = await _post(client, t, "uygula", "stok", buf.getvalue())
    assert r.status_code == 200, r.text
    assert (await client.get("/api/stok", headers=t["headers"])).json()[0]["kod"] == "S1"


async def test_ornek_satir_yok_sayilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await client.get("/api/goc/sablon/cari", headers=t["headers"])
    p = await _post(client, t, "onizleme", "cari", r.content)
    assert p.json()["toplam_satir"] == 0


async def test_csv_windows1254_turkce_sayi(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    csv_text = "Kod;Ürün Adı;Birim;KDV;Alış Fiyatı;Satış Fiyatı;Miktar\nA1;Çiğ Köfte;adet;%10;1.234,56;2.000,5;1.500\nA2;Şeker;kg;20;1234.56;10;0,5\n"
    data = csv_text.encode("cp1254")
    r = await _post(client, t, "uygula", "stok", data, "x.csv")
    assert r.status_code == 422
    assert "belirsiz" in str(r.json()["detail"]["hatalar"])
    csv_text = csv_text.replace("1.500", "1.500,00")
    r = await _post(client, t, "uygula", "stok", csv_text.encode("cp1254"), "x.csv")
    assert r.status_code == 200, r.text
    lst = {u["kod"]: u for u in (await client.get("/api/stok", headers=t["headers"])).json()}
    assert lst["A1"]["ad"] == "Çiğ Köfte"
    assert Decimal(lst["A1"]["alis_fiyati"]) == Decimal("1234.56")
    assert Decimal(lst["A1"]["satis_fiyati"]) == Decimal("2000.5")
    assert Decimal(lst["A2"]["alis_fiyati"]) == Decimal("1234.56")
    assert lst["A1"]["kdv_orani"] == 10


async def test_csv_utf8_bom_virgul(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    data = "﻿Firma Adı,VKN,Tür\nÇelik A.Ş.,1234567890,tedarikçi\n".encode("utf-8")
    r = await _post(client, t, "onizleme", "cari", data, "c.csv")
    j = r.json()
    assert j["gecerli_sayisi"] == 1 and j["eslesmeyen_sutunlar"] == []
    r = await _post(client, t, "uygula", "cari", data, "c.csv")
    assert r.status_code == 200
    assert (await client.get("/api/cari", headers=t["headers"])).json()[0]["unvan"] == "Çelik A.Ş."


async def test_hata_mesajlari_ve_eslesmeyen(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    data = _xlsx(
        [
            ["Unvan", "Vergi No", "Tip", "E-posta", "Bilinmeyen"],
            ["", "123", "x", "bozuk", "q"],
            ["Ok", "1234567890", "musteri", None, None],
        ]
    )
    j = (await _post(client, t, "onizleme", "cari", data)).json()
    assert j["toplam_satir"] == 2 and j["hatali_sayisi"] == 1 and j["gecerli_sayisi"] == 1
    alanlar = {(h["satir"], h["alan"]) for h in j["hatalar"]}
    assert {(2, "unvan"), (2, "vergi_no"), (2, "tip"), (2, "email")} <= alanlar
    assert any("10 haneli" in h["mesaj"] for h in j["hatalar"])
    assert j["eslesmeyen_sutunlar"] == ["Bilinmeyen"]
    assert "Doğrulanamadı" in j["dogrulanamadi"]
    assert (await client.get("/api/cari", headers=t["headers"])).json() == []


async def test_eksik_zorunlu_sutun(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    j = (await _post(client, t, "onizleme", "cari", _xlsx([["Telefon"], ["1"]]))).json()
    assert j["sutun_hatalari"] and j["gecerli_sayisi"] == 0
    r = await _post(client, t, "uygula", "cari", _xlsx([["Telefon"], ["1"]]))
    assert r.status_code == 422


async def test_mukerrer_stratejileri(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _cari(client, t, "1234567890", "Eski")
    data = _xlsx(
        [
            ["Ünvan", "Vergi No", "Tip"],
            ["Yeni1", "1234567890", "musteri"],
            ["Yeni2", "1111111114", "musteri"],
            ["Yeni2b", "1111111114", "tedarikci"],
        ]
    )
    j = (await _post(client, t, "onizleme", "cari", data)).json()
    kaynaklar = {(m["satir"], m["kaynak"]) for m in j["mukerrerler"]}
    assert kaynaklar == {(2, "veritabani"), (4, "dosya")}
    assert j["mukerrerler"][1]["ilk_satir"] == 3

    r = await _post(client, t, "uygula", "cari", data, strateji="hata")
    assert r.status_code == 422
    assert len((await client.get("/api/cari", headers=t["headers"])).json()) == 1

    r = await _post(client, t, "uygula", "cari", data, strateji="atla")
    assert r.status_code == 200 and r.json()["olusturulan"] == 1 and r.json()["atlanan_mukerrer"] == 2
    unv = {c["vergi_no"]: c["unvan"] for c in (await client.get("/api/cari", headers=t["headers"])).json()}
    assert unv == {"1234567890": "Eski", "1111111114": "Yeni2"}

    t2 = await make_tenant()
    await _cari(client, t2, "1234567890", "Eski")
    r = await _post(client, t2, "uygula", "cari", data, strateji="guncelle")
    assert r.status_code == 200, r.text
    assert r.json()["olusturulan"] == 1 and r.json()["guncellenen"] == 2
    cs = {c["vergi_no"]: c for c in (await client.get("/api/cari", headers=t2["headers"])).json()}
    assert cs["1234567890"]["unvan"] == "Yeni1"
    assert cs["1111111114"]["unvan"] == "Yeni2b" and cs["1111111114"]["tip"] == "tedarikci"


async def test_tek_transaction_geri_alma_ve_atla_hatalilari(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    data = _xlsx([["Ünvan", "Vergi No"], ["A", "1234567890"], ["B", "abc"], ["C", "2222222224"]])
    r = await _post(client, t, "uygula", "cari", data)
    assert r.status_code == 422
    assert r.json()["detail"]["hatalar"][0]["satir"] == 3
    assert (await client.get("/api/cari", headers=t["headers"])).json() == []
    r = await _post(client, t, "uygula", "cari", data, atla_hatalilari="true")
    assert r.status_code == 200
    j = r.json()
    assert j["olusturulan"] == 2 and j["atlanan_hatali"] == 1
    assert len((await client.get("/api/cari", headers=t["headers"])).json()) == 2


async def test_stok_acilis_miktari_hareket(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    data = _xlsx([["Kod", "Ad", "Açılış Miktarı"], ["K1", "Urun", "12,5"], ["K2", "Urun2", None]])
    r = await _post(client, t, "uygula", "stok", data)
    assert r.status_code == 200, r.text
    u = next(x for x in (await client.get("/api/stok", headers=t["headers"])).json() if x["kod"] == "K1")
    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, await _tid(s, t))
            h = (await s.scalars(select(StokHareket))).all()
    assert len(h) == 1 and h[0].kaynak_tip == "acilis" and h[0].miktar == Decimal("12.5") and str(h[0].urun_id) == u["id"]


async def test_acilis_bakiye_mutabakat(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    c1 = await _cari(client, t, "1234567890", "Alfa")
    c2 = await _cari(client, t, "9876543217", "Beta")
    data = _xlsx(
        [
            ["VKN", "Firma Adı", "Borç", "Alacak", "Bakiye"],
            ["1234567890", None, "1.000,50", None, "1.000,50"],
            [None, "beta", None, "250,25", "-250,25"],
        ]
    )
    r = await _post(client, t, "uygula", "acilis-bakiye", data, tarih="2026-01-01")
    assert r.status_code == 200, r.text
    j = r.json()
    assert Decimal(j["toplam_borc"]) == Decimal("1000.50") and Decimal(j["toplam_alacak"]) == Decimal("250.25")
    assert j["mutabakat"]["uyusuyor"] is True and Decimal(j["mutabakat"]["yazilan_net"]) == Decimal("750.25")
    sonuc = {x["unvan"]: Decimal(x["sonuc_bakiye"]) for x in j["cariler"]}
    assert sonuc == {"Alfa": Decimal("1000.50"), "Beta": Decimal("-250.25")}
    assert c1["id"] and c2["id"]
    r = await _post(client, t, "uygula", "acilis-bakiye", data)
    assert r.status_code == 200 and r.json()["atlanan_mukerrer"] == 2 and r.json()["cariler"] == []
    r = await _post(client, t, "uygula", "acilis-bakiye", data, strateji="guncelle")
    assert r.status_code == 200
    assert {x["unvan"]: Decimal(x["sonuc_bakiye"]) for x in r.json()["cariler"]} == sonuc


async def test_acilis_uyusmazlik_geri_alir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _cari(client, t)
    data = _xlsx([["Vergi No", "Borç"], ["1234567890", "100"]])
    r = await _post(client, t, "uygula", "acilis-bakiye", data, beklenen_bakiye="99")
    assert r.status_code == 422 and "Mutabakat" in r.json()["detail"]["mesaj"]
    assert await _count(t, CariHareket) == 0
    r = await _post(client, t, "uygula", "acilis-bakiye", data, beklenen_bakiye="100")
    assert r.status_code == 200
    assert await _count(t, CariHareket) == 1


async def test_acilis_satir_bakiye_tutarsiz_ve_bilinmeyen_cari(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _cari(client, t)
    data = _xlsx([["Vergi No", "Borç", "Bakiye"], ["1234567890", "100", "90"], ["5555555553", "1", "1"]])
    j = (await _post(client, t, "onizleme", "acilis-bakiye", data)).json()
    msgs = " ".join(h["mesaj"] for h in j["hatalar"])
    assert "tutmuyor" in msgs and "bulunamadı" in msgs
    assert (await _post(client, t, "uygula", "acilis-bakiye", data)).status_code == 422
    assert await _count(t, CariHareket) == 0


async def test_tenant_izolasyonu(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant()
    b = await make_tenant()
    data = _xlsx([["Ünvan", "Vergi No"], ["X", "1234567890"]])
    assert (await _post(client, a, "uygula", "cari", data)).status_code == 200
    j = (await _post(client, b, "onizleme", "cari", data)).json()
    assert j["mukerrer_sayisi"] == 0
    assert (await _post(client, b, "uygula", "cari", data)).status_code == 200
    r = await _post(client, b, "uygula", "acilis-bakiye", _xlsx([["Vergi No", "Borç"], ["1234567890", "5"]]))
    assert r.status_code == 200
    assert await _count(a, CariHareket) == 0
    assert await _count(b, CariHareket) == 1


async def test_buyuk_dosya_siniri(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await _post(client, t, "onizleme", "cari", b"a;b\n" + b"x" * (5 * 1024 * 1024 + 10), "b.csv")
    assert r.status_code == 413
    satirlar = "Ünvan\n" + "\n".join(f"F{i}" for i in range(20001))
    r = await _post(client, t, "onizleme", "cari", satirlar.encode(), "b.csv")
    assert r.status_code == 413
    assert "20000" in r.json()["detail"]


async def test_gecersiz_dosya(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await _post(client, t, "onizleme", "cari", b"", "e.csv")
    assert r.status_code == 422
    r = await _post(client, t, "onizleme", "cari", b"PK\x03\x04bozuk", "e.xlsx")
    assert r.status_code == 422
    assert (await client.get("/api/goc/sablon/xyz", headers=t["headers"])).status_code == 422
