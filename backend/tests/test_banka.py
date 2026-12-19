from __future__ import annotations

import io
import uuid
from datetime import date
from decimal import Decimal

from httpx import AsyncClient
from openpyxl import Workbook

from app.modules.banka.matcher import CariAday, FaturaAday, eslestir
from app.modules.banka.normalize import normalize
from app.modules.banka.parser import parse_csv, parse_date, parse_decimal, parse_xlsx

CSV_AYRI = (
    "Tarih;Açıklama;Borç;Alacak;Bakiye;Dekont No\n"
    "01.10.2026;ÖZKAN İNŞAAT A.Ş. havale;;1.234,56;10.000,00;D1\n"
    "02/10/2026;Kira ödemesi;500,00;;9.500,00;D2\n"
).encode("cp1254")

CSV_TEK = (
    "Tarih,Açıklama,Tutar,Bakiye\n"
    '2026-10-03,"Müşteri, tahsilat","1.000,50","5.000,00"\n'
    "2026-10-04,Gider,-250.00,4750\n"
).encode("utf-8")


async def _hesap(client: AsyncClient, t: dict) -> str:
    r = await client.post("/api/kasa/hesaplar", json={"ad": "Banka", "tip": "banka"}, headers=t["headers"])
    assert r.status_code == 201
    return r.json()["id"]


async def _cari(client: AsyncClient, t: dict, unvan: str, vergi_no: str | None = None) -> str:
    r = await client.post(
        "/api/cari", json={"unvan": unvan, "vergi_no": vergi_no, "tip": "musteri"}, headers=t["headers"]
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _yukle(client: AsyncClient, t: dict, hesap: str, data: bytes, name: str = "e.csv"):
    return await client.post(
        f"/api/banka/ekstre/{hesap}", files={"dosya": (name, data)}, headers=t["headers"]
    )


async def _satirlar(client: AsyncClient, t: dict, hesap: str, durum: str | None = None) -> list[dict]:
    params = {"hesap_id": hesap}
    if durum:
        params["durum"] = durum
    r = await client.get("/api/banka/satirlar", params=params, headers=t["headers"])
    assert r.status_code == 200
    return r.json()


async def _bakiyeler(client: AsyncClient, t: dict, cari: str, hesap: str) -> tuple[Decimal, Decimal]:
    h = await client.get(f"/api/kasa/hesaplar/{hesap}/bakiye", headers=t["headers"])
    c = await client.get(f"/api/cari-hareket/bakiye/{cari}", headers=t["headers"])
    return Decimal(h.json()["bakiye"]), Decimal(c.json()["bakiye"])


def test_normalize_turkish() -> None:
    assert normalize("İSTANBUL ŞİŞLİ ığüöç") == "istanbul sisli iguoc"
    assert normalize("IŞIK  Ltd.Şti.") == "isik ltd sti"
    assert normalize(None) == ""


def test_parse_decimal_and_date() -> None:
    assert parse_decimal("1.234,56") == Decimal("1234.56")
    assert parse_decimal("1,234.56") == Decimal("1234.56")
    assert parse_decimal("-1.000") == Decimal("-1000")
    assert parse_decimal("12,5 TL") == Decimal("12.5")
    assert parse_decimal("(100,00)") == Decimal("-100.00")
    assert parse_decimal("") is None
    assert parse_date("31.12.2026") == date(2026, 12, 31)
    assert parse_date("31/12/2026") == date(2026, 12, 31)
    assert parse_date("2026-12-31 10:00") == date(2026, 12, 31)
    assert parse_date("32.13.2026") is None


def test_parse_formats() -> None:
    rows = parse_csv(CSV_AYRI)
    assert [(r.tarih, r.tutar, r.referans) for r in rows] == [
        (date(2026, 10, 1), Decimal("1234.56"), "D1"),
        (date(2026, 10, 2), Decimal("-500.00"), "D2"),
    ]
    assert "ÖZKAN İNŞAAT" in rows[0].aciklama
    assert rows[0].bakiye == Decimal("10000.00")
    rows = parse_csv(CSV_TEK)
    assert [r.tutar for r in rows] == [Decimal("1000.50"), Decimal("-250.00")]
    assert rows[0].aciklama == "Müşteri, tahsilat"
    pre = b"Hesap Ekstresi\n\nTarih;Aciklama;Tutar\n05.10.2026;x;1,00\n"
    assert parse_csv(pre)[0].tutar == Decimal("1.00")


def test_parse_xlsx() -> None:
    wb = Workbook()
    ws = wb.active
    ws.append(["Tarih", "Açıklama", "Borç", "Alacak"])
    ws.append([date(2026, 10, 1), "Havale", None, 75.5])
    ws.append(["02.10.2026", "Ödeme", "10,25", None])
    buf = io.BytesIO()
    wb.save(buf)
    rows = parse_xlsx(buf.getvalue())
    assert [r.tutar for r in rows] == [Decimal("75.5"), Decimal("-10.25")]


C1, C2 = uuid.uuid4(), uuid.uuid4()
CARILER = [
    CariAday(C1, "Özkan İnşaat A.Ş.", "1234567890"),
    CariAday(C2, "Yıldız Gıda Ltd. Şti.", "9876543217"),
]
F1, F2 = uuid.uuid4(), uuid.uuid4()
FATURALAR = [
    FaturaAday(F1, "SAT2026000000001", C1, "satis", Decimal("1200")),
    FaturaAday(F2, "ALS2026000000002", C2, "alis", Decimal("300")),
]


def test_match_unvan_turkish_case() -> None:
    o = eslestir("OZKAN INSAAT HAVALE", None, Decimal("50"), CARILER, FATURALAR)
    assert o.cari_id == C1 and o.fatura_id is None and o.guven == Decimal(65)


def test_match_vergi_no() -> None:
    o = eslestir("EFT 9876543217 odeme", None, Decimal("-1"), CARILER, FATURALAR)
    assert o.cari_id == C2 and o.guven == Decimal(80)


def test_match_fatura_no_and_amount() -> None:
    o = eslestir("SAT2026000000001 nolu fatura", None, Decimal("1200"), CARILER, FATURALAR)
    assert (o.cari_id, o.fatura_id, o.guven) == (C1, F1, Decimal(100))
    o = eslestir("sat 2026 000000001", None, Decimal("5"), CARILER, FATURALAR)
    assert (o.cari_id, o.fatura_id, o.guven) == (C1, F1, Decimal(90))


def test_match_amount_boosts_confidence() -> None:
    base = eslestir("Ozkan Insaat", None, Decimal("5"), CARILER, FATURALAR)
    boosted = eslestir("Ozkan Insaat", None, Decimal("1200"), CARILER, FATURALAR)
    assert boosted.guven > base.guven and boosted.fatura_id == F1


def test_match_ambiguous_or_unknown_is_empty() -> None:
    assert eslestir("havale", None, Decimal("1200"), CARILER, FATURALAR).cari_id is None
    assert eslestir("ozkan insaat yildiz gida", None, Decimal("5"), CARILER, FATURALAR).cari_id is None
    assert eslestir("", None, Decimal("5"), CARILER, FATURALAR).cari_id is None


async def test_upload_formats_and_duplicates(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    hesap = await _hesap(client, t)
    r = await _yukle(client, t, hesap, CSV_AYRI)
    assert r.status_code == 201, r.text
    assert (r.json()["eklenen"], r.json()["mukerrer_atlanan"]) == (2, 0)
    assert (await _yukle(client, t, hesap, CSV_AYRI)).status_code == 409

    r = await _yukle(client, t, hesap, CSV_TEK, "t.csv")
    assert r.status_code == 201 and r.json()["eklenen"] == 2

    ayni_satir = (
        "Tarih;Açıklama;Borç;Alacak;Bakiye;Dekont No\n"
        "01.10.2026;ÖZKAN İNŞAAT A.Ş. havale;;1.234,56;10.000,00;D1\n"
        "09.10.2026;Yeni;;5,00;;D9\n"
    ).encode("cp1254")
    r = await _yukle(client, t, hesap, ayni_satir, "baska.csv")
    assert r.status_code == 201
    assert (r.json()["eklenen"], r.json()["mukerrer_atlanan"]) == (1, 1)
    assert len(await _satirlar(client, t, hesap)) == 5

    ic = await client.get("/api/banka/ekstre", headers=t["headers"])
    assert len(ic.json()) == 3

    bad = await _yukle(client, t, hesap, b"foo;bar\n1;2\n", "bad.csv")
    assert bad.status_code == 422
    assert (await _yukle(client, t, hesap, b"x", "a.pdf")).status_code == 422
    assert (await _yukle(client, t, str(uuid.uuid4()), CSV_TEK)).status_code == 404


async def test_same_line_twice_in_one_file_kept(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    hesap = await _hesap(client, t)
    data = b"Tarih;Aciklama;Tutar\n01.10.2026;ayni;10,00\n01.10.2026;ayni;10,00\n"
    r = await _yukle(client, t, hesap, data)
    assert r.json()["eklenen"] == 2


async def test_suggestion_and_onayla(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    hesap = await _hesap(client, t)
    cari = await _cari(client, t, "Özkan İnşaat A.Ş.", "1234567890")
    f = await client.post(
        "/api/fatura",
        json={"tip": "satis", "cari_id": cari, "satirlar": [{"miktar": "1", "birim_fiyat": "1000", "kdv_orani": 20}]},
        headers=t["headers"],
    )
    fid = f.json()["id"]
    ok = await client.post(f"/api/fatura/{fid}/onayla", headers=t["headers"])
    assert ok.status_code == 200
    no = ok.json()["no"]
    csv = (
        "Tarih;Aciklama;Tutar\n"
        f"01.10.2026;OZKAN INSAAT {no};1.200,00\n"
        "02.10.2026;belirsiz havale;77,00\n"
    ).encode()
    assert (await _yukle(client, t, hesap, csv)).status_code == 201
    satirlar = await _satirlar(client, t, hesap)
    eslesen = next(s for s in satirlar if s["tutar"].startswith("1200"))
    belirsiz = next(s for s in satirlar if s["tutar"].startswith("77"))
    assert eslesen["onerilen_cari_id"] == cari and eslesen["onerilen_fatura_id"] == fid
    assert Decimal(eslesen["guven"]) == Decimal(100)
    assert belirsiz["onerilen_cari_id"] is None and Decimal(belirsiz["guven"]) == 0
    assert eslesen["durum"] == "bekliyor"

    before = await _bakiyeler(client, t, cari, hesap)
    assert before == (Decimal(0), Decimal(1200))
    r = await client.post(
        f"/api/banka/satirlar/{eslesen['id']}/onayla",
        json={"cari_id": cari, "fatura_id": fid},
        headers=t["headers"],
    )
    assert r.status_code == 200, r.text
    assert r.json()["durum"] == "eslesti" and r.json()["kasa_hareket_id"]
    assert await _bakiyeler(client, t, cari, hesap) == (Decimal("1200"), Decimal("0"))
    again = await client.post(
        f"/api/banka/satirlar/{eslesen['id']}/onayla", json={"cari_id": cari}, headers=t["headers"]
    )
    assert again.status_code == 409
    assert await _bakiyeler(client, t, cari, hesap) == (Decimal("1200"), Decimal("0"))

    y = await client.post(f"/api/banka/satirlar/{belirsiz['id']}/yoksay", headers=t["headers"])
    assert y.status_code == 200 and y.json()["durum"] == "yok_sayildi"
    assert (await client.post(f"/api/banka/satirlar/{belirsiz['id']}/yoksay", headers=t["headers"])).status_code == 409
    assert (
        await client.post(
            f"/api/banka/satirlar/{belirsiz['id']}/onayla", json={"cari_id": cari}, headers=t["headers"]
        )
    ).status_code == 409
    assert len(await _satirlar(client, t, hesap, "yok_sayildi")) == 1


async def test_onayla_cikis_is_odeme(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    hesap = await _hesap(client, t)
    cari = await _cari(client, t, "Tedarikci")
    await _yukle(client, t, hesap, b"Tarih;Aciklama;Tutar\n01.10.2026;odeme;-300,00\n")
    s = (await _satirlar(client, t, hesap))[0]
    r = await client.post(f"/api/banka/satirlar/{s['id']}/onayla", json={"cari_id": cari}, headers=t["headers"])
    assert r.status_code == 200
    assert await _bakiyeler(client, t, cari, hesap) == (Decimal("-300"), Decimal("300"))
    bad = await client.post(
        f"/api/banka/satirlar/{s['id']}/onayla", json={"cari_id": str(uuid.uuid4())}, headers=t["headers"]
    )
    assert bad.status_code == 409


async def test_onayla_unknown_cari_and_wrong_fatura(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    hesap = await _hesap(client, t)
    c1 = await _cari(client, t, "Bir")
    c2 = await _cari(client, t, "Iki")
    await _yukle(client, t, hesap, b"Tarih;Aciklama;Tutar\n01.10.2026;x;10,00\n")
    s = (await _satirlar(client, t, hesap))[0]
    r = await client.post(
        f"/api/banka/satirlar/{s['id']}/onayla", json={"cari_id": str(uuid.uuid4())}, headers=t["headers"]
    )
    assert r.status_code == 404
    f = await client.post(
        "/api/fatura",
        json={"tip": "satis", "cari_id": c2, "satirlar": [{"miktar": "1", "birim_fiyat": "10", "kdv_orani": 20}]},
        headers=t["headers"],
    )
    r = await client.post(
        f"/api/banka/satirlar/{s['id']}/onayla",
        json={"cari_id": c1, "fatura_id": f.json()["id"]},
        headers=t["headers"],
    )
    assert r.status_code == 422
    assert (await _satirlar(client, t, hesap))[0]["durum"] == "bekliyor"


async def test_toplu_onayla_threshold(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    hesap = await _hesap(client, t)
    cari = await _cari(client, t, "Özkan İnşaat A.Ş.", "1234567890")
    csv = (
        "Tarih;Aciklama;Tutar\n"
        "01.10.2026;vergi no 1234567890 havale;100,00\n"
        "02.10.2026;OZKAN INSAAT;200,00\n"
        "03.10.2026;bilinmeyen;300,00\n"
    ).encode()
    await _yukle(client, t, hesap, csv)
    assert len(await _satirlar(client, t, hesap, "eslesti")) == 0

    r = await client.post("/api/banka/satirlar/toplu-onayla", json={"esik": "70"}, headers=t["headers"])
    assert r.status_code == 200
    assert r.json()["onaylanan"] == 1 and len(r.json()["sonuclar"]) == 1
    assert await _bakiyeler(client, t, cari, hesap) == (Decimal("100"), Decimal("-100"))

    r = await client.post("/api/banka/satirlar/toplu-onayla", json={"esik": "60"}, headers=t["headers"])
    assert r.json()["onaylanan"] == 1
    assert await _bakiyeler(client, t, cari, hesap) == (Decimal("300"), Decimal("-300"))
    r = await client.post("/api/banka/satirlar/toplu-onayla", json={"esik": "0"}, headers=t["headers"])
    assert r.json()["sonuclar"] == []
    assert len(await _satirlar(client, t, hesap, "bekliyor")) == 1


async def test_upload_does_not_auto_approve(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    hesap = await _hesap(client, t)
    await _cari(client, t, "Özkan İnşaat A.Ş.", "1234567890")
    await _yukle(client, t, hesap, b"Tarih;Aciklama;Tutar\n01.10.2026;OZKAN INSAAT;10,00\n")
    h = await client.get(f"/api/kasa/hesaplar/{hesap}/bakiye", headers=t["headers"])
    assert Decimal(h.json()["bakiye"]) == 0


async def test_tenant_isolation(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant()
    b = await make_tenant()
    hesap_a = await _hesap(client, a)
    cari_b = await _cari(client, b, "B Firma")
    await _yukle(client, a, hesap_a, b"Tarih;Aciklama;Tutar\n01.10.2026;x;10,00\n")
    sa = (await _satirlar(client, a, hesap_a))[0]
    assert (await client.get("/api/banka/satirlar", headers=b["headers"])).json() == []
    assert (await client.get("/api/banka/ekstre", headers=b["headers"])).json() == []
    assert (await _yukle(client, b, hesap_a, CSV_TEK)).status_code == 404
    r = await client.post(f"/api/banka/satirlar/{sa['id']}/onayla", json={"cari_id": cari_b}, headers=b["headers"])
    assert r.status_code == 404
    r = await client.post(f"/api/banka/satirlar/{sa['id']}/yoksay", headers=b["headers"])
    assert r.status_code == 404
    tb = await client.post("/api/banka/satirlar/toplu-onayla", json={"esik": "0"}, headers=b["headers"])
    assert tb.json()["sonuclar"] == []
