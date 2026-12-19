from __future__ import annotations

import io
import re
import uuid
import zipfile
from decimal import Decimal
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import event, text
from sqlalchemy.engine import Engine

from app.core.db import get_sessionmaker, set_tenant
from app.modules.gelen_fatura.arsiv import MAX_DOSYA_BAYT
from app.modules.gelen_fatura.arsiv import ayikla
from app.modules.gelen_fatura.errors import GelenFaturaHata
from app.modules.gelen_fatura.parser import parse_ubl

FIX = Path(__file__).parent / "fixtures" / "gelen"
TEDARIKCI_VKN = "3456789014"


def _xml(ad: str) -> bytes:
    return (FIX / ad).read_bytes()


def _satirli(satir_sayisi: int) -> bytes:
    desen = r"<cac:InvoiceLine>.*?</cac:InvoiceLine>"
    metin = _xml("tedarikci_temel.xml").decode("utf-8")
    bloklar = re.findall(desen, metin, re.S)
    assert bloklar
    govde = metin.replace(bloklar[0], "\x00", 1)
    for blok in bloklar[1:]:
        govde = govde.replace(blok, "", 1)
    return govde.replace("\x00", bloklar[0] * satir_sayisi).encode("utf-8")


async def _yukle(client: AsyncClient, headers: dict, ad: str, icerik: bytes | None = None, dosya_adi: str | None = None):
    dosya = icerik if icerik is not None else _xml(ad)
    return await client.post(
        "/api/gelen-fatura/onizle",
        files={"dosya": (dosya_adi or ad, dosya, "application/xml")},
        headers=headers,
    )


async def _cari_ekle(client: AsyncClient, headers: dict, vkn: str = TEDARIKCI_VKN) -> str:
    r = await client.post(
        "/api/cari",
        json={"unvan": "Tedarikci Ticaret AS", "vergi_no": vkn, "tip": "tedarikci"},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _urun_ekle(client: AsyncClient, headers: dict, kod: str, ad: str) -> str:
    r = await client.post(
        "/api/stok",
        json={"kod": kod, "ad": ad, "birim": "adet", "kdv_orani": 20, "alis_fiyati": "10", "satis_fiyati": "20"},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _aktar(client: AsyncClient, headers: dict, gelen_id: str, body: dict | None = None):
    return await client.post(f"/api/gelen-fatura/{gelen_id}/aktar", json=body or {"yeni_tedarikci_onay": True}, headers=headers)


def _zip(uyeler: dict[str, bytes], sikistir: int = zipfile.ZIP_DEFLATED) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", sikistir) as zf:
        for ad, icerik in uyeler.items():
            zf.writestr(ad, icerik)
    return buf.getvalue()


async def test_onizle_tedarikci_faturasi(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await _yukle(client, t["headers"], "tedarikci_temel.xml")
    assert r.status_code == 200, r.text
    sonuc = r.json()["sonuclar"]
    assert len(sonuc) == 1 and sonuc[0]["durum"] == "onizleme"
    icerik = sonuc[0]["onizleme"]
    assert icerik["ettn"] == "a1b2c3d4-0001-4000-8000-000000000001"
    assert icerik["fatura_no"] == "TDR2026000000001"
    assert icerik["tarih"] == "2026-10-05"
    assert icerik["para_birimi"] == "TRY" and icerik["kur"] is None
    assert icerik["satici"]["vkn"] == TEDARIKCI_VKN and icerik["satici"]["unvan"] == "Tedarikci Ticaret AS"
    assert icerik["satici"]["il"] == "Istanbul" and icerik["satici"]["ilce"] == "Kadikoy"
    assert icerik["tedarikci"]["yeni"] is True and icerik["tedarikci"]["id"] is None
    assert len(icerik["satirlar"]) == 3
    satir = icerik["satirlar"][0]
    assert satir["satici_kodu"] == "KGT-A4" and satir["miktar"] == "10" and satir["birim_kodu"] == "C62"
    assert satir["kdv_orani"] == 20 and satir["oneri"] is None
    assert icerik["satirlar"][1]["iskonto_tutar"] == "100.00"
    assert icerik["toplam"]["odenecek"] == "4456.00"
    assert icerik["mutabakat"]["fark"] == "0.00" and icerik["mutabakat"]["uyari"] is False


async def test_kurus_farki_mutabakat_uyarisi(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await _yukle(client, t["headers"], "kurus_farki.xml")
    assert r.status_code == 200, r.text
    mut = r.json()["sonuclar"][0]["onizleme"]["mutabakat"]
    assert mut["uyari"] is True
    assert mut["odenecek_tutar"] == "4456.01" and mut["taslak_genel_toplam"] == "4456.00"
    assert mut["fark"] == "0.01"
    assert "0.01" in mut["mesaj"]


async def test_dovizli_fatura_kur_ve_para_birimi(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await _yukle(client, t["headers"], "dovizli_usd.xml")
    icerik = r.json()["sonuclar"][0]["onizleme"]
    assert icerik["para_birimi"] == "USD"
    assert icerik["kur"] == "38.250000"
    assert icerik["toplam"]["odenecek"] == "181.20"
    assert icerik["mutabakat"]["uyari"] is False

    cari = await _cari_ekle(client, t["headers"])
    gelen_id = r.json()["sonuclar"][0]["gelen_fatura_id"]
    a = await _aktar(client, t["headers"], gelen_id)
    assert a.status_code == 201, a.text
    fatura = (await client.get(f"/api/fatura/{a.json()['fatura_id']}", headers=t["headers"])).json()
    assert fatura["tip"] == "alis" and fatura["durum"] == "taslak"
    assert fatura["para_birimi"] == "USD"
    assert fatura["kur"] == "38.250000" and fatura["kur_kaynak"] == "elle"
    assert Decimal(fatura["genel_toplam"]) == Decimal("181.20")
    assert fatura["cari_id"] == cari


async def test_tevkifatli_fatura(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await _yukle(client, t["headers"], "tevkifatli.xml")
    satir = r.json()["sonuclar"][0]["onizleme"]["satirlar"][0]
    assert satir["tevkifat_kodu"] == "604" and satir["tevkifat_pay"] == 1 and satir["tevkifat_payda"] == 2
    gelen_id = r.json()["sonuclar"][0]["gelen_fatura_id"]
    a = await _aktar(client, t["headers"], gelen_id)
    assert a.status_code == 201, a.text
    fatura = (await client.get(f"/api/fatura/{a.json()['fatura_id']}", headers=t["headers"])).json()
    assert Decimal(fatura["tevkifat_toplam"]) == Decimal("100.00")
    assert Decimal(fatura["genel_toplam"]) == Decimal("1340.00")


async def test_istisnali_fatura_aktarimi(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await _yukle(client, t["headers"], "istisnali.xml")
    satir = r.json()["sonuclar"][0]["onizleme"]["satirlar"][0]
    assert satir["kdv_orani"] == 0 and satir["istisna_kodu"] == "301"
    a = await _aktar(client, t["headers"], r.json()["sonuclar"][0]["gelen_fatura_id"])
    assert a.status_code == 201, a.text
    fatura = (await client.get(f"/api/fatura/{a.json()['fatura_id']}", headers=t["headers"])).json()
    assert fatura["satirlar"][0]["istisna_kodu"] == "301"
    assert Decimal(fatura["genel_toplam"]) == Decimal("600.00")


async def test_yeni_tedarikci_onay_ile_olusur(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await _yukle(client, t["headers"], "tedarikci_temel.xml")
    gelen_id = r.json()["sonuclar"][0]["gelen_fatura_id"]

    reddet = await client.post(f"/api/gelen-fatura/{gelen_id}/aktar", json={}, headers=t["headers"])
    assert reddet.status_code == 422
    assert (await client.get("/api/cari", headers=t["headers"])).json() == []

    a = await _aktar(client, t["headers"], gelen_id)
    assert a.status_code == 201, a.text
    yanit = a.json()
    assert yanit["yeni_tedarikci"] is True
    assert Decimal(yanit["taslak_genel_toplam"]) == Decimal("4456.00")
    assert yanit["mutabakat"]["uyari"] is False
    cari = (await client.get(f"/api/cari/{yanit['cari_id']}", headers=t["headers"])).json()
    assert cari["vergi_no"] == TEDARIKCI_VKN and cari["tip"] == "tedarikci" and cari["il"] == "Istanbul"
    fatura = (await client.get(f"/api/fatura/{yanit['fatura_id']}", headers=t["headers"])).json()
    assert fatura["tip"] == "alis" and fatura["durum"] == "taslak" and fatura["no"] is None


async def test_mevcut_tedarikci_eslesir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari_id = await _cari_ekle(client, t["headers"])
    r = await _yukle(client, t["headers"], "tedarikci_temel.xml")
    tedarikci = r.json()["sonuclar"][0]["onizleme"]["tedarikci"]
    assert tedarikci["yeni"] is False and tedarikci["id"] == cari_id
    a = await _aktar(client, t["headers"], r.json()["sonuclar"][0]["gelen_fatura_id"], {})
    assert a.status_code == 201, a.text
    assert a.json()["yeni_tedarikci"] is False and a.json()["cari_id"] == cari_id


async def test_mukerrer_ettn_409(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    ilk = await _yukle(client, t["headers"], "tedarikci_temel.xml")
    gelen_id = ilk.json()["sonuclar"][0]["gelen_fatura_id"]
    ikinci = await _yukle(client, t["headers"], "tedarikci_temel.xml")
    assert ikinci.status_code == 409
    assert ikinci.json()["detail"]["gelen_fatura_id"] == gelen_id

    a = await _aktar(client, t["headers"], gelen_id)
    assert a.status_code == 201, a.text
    ucuncu = await _yukle(client, t["headers"], "tedarikci_temel.xml")
    assert ucuncu.status_code == 409
    assert "aktarılmış" in ucuncu.json()["detail"]["mesaj"]


async def test_ayni_gelen_fatura_iki_kez_aktarilamaz(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await _yukle(client, t["headers"], "tedarikci_temel.xml")
    gelen_id = r.json()["sonuclar"][0]["gelen_fatura_id"]
    assert (await _aktar(client, t["headers"], gelen_id)).status_code == 201
    ikinci = await _aktar(client, t["headers"], gelen_id)
    assert ikinci.status_code == 409


async def test_xxe_entity_cozulmez(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await _yukle(client, t["headers"], "xxe.xml")
    assert r.status_code == 422
    assert "root:" not in r.text
    assert "/etc/passwd" not in r.text


async def test_bozuk_xml_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await _yukle(client, t["headers"], "bozuk.xml")
    assert r.status_code == 422


async def test_ubl_olmayan_xml_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await _yukle(client, t["headers"], "x.xml", b"<root><a>1</a></root>")
    assert r.status_code == 422
    assert "UBL-TR" in r.json()["detail"]


async def test_parser_xxe_dogrudan() -> None:
    with pytest.raises(GelenFaturaHata) as exc:
        parse_ubl((FIX / "xxe.xml").read_bytes())
    assert exc.value.status == 422


async def test_dosya_boyutu_413(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await _yukle(client, t["headers"], "buyuk.xml", b"<" + b"a" * (MAX_DOSYA_BAYT + 10))
    assert r.status_code == 413


async def test_zip_uc_fatura(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await _yukle(client, t["headers"], "uc_fatura.zip")
    assert r.status_code == 200, r.text
    sonuclar = r.json()["sonuclar"]
    assert [s["durum"] for s in sonuclar] == ["onizleme", "onizleme", "onizleme"]
    assert {s["onizleme"]["para_birimi"] for s in sonuclar} == {"TRY", "USD"}


async def test_zip_karisik_sonuc_ve_mukerrer(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _yukle(client, t["headers"], "tedarikci_temel.xml")
    zip_icerik = _zip({
        "a.xml": _xml("tedarikci_temel.xml"),
        "b.xml": _xml("bozuk.xml"),
        "c.xml": _xml("tedarikci_temel_2.xml"),
        "not.txt": b"merhaba",
    })
    r = await _yukle(client, t["headers"], "karisik.zip", zip_icerik)
    assert r.status_code == 200, r.text
    durumlar = {s["dosya"]: s["durum"] for s in r.json()["sonuclar"]}
    assert durumlar == {"a.xml": "mukerrer", "b.xml": "hata", "c.xml": "onizleme"}


async def test_zip_uye_sayisi_siniri(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    uyeler = {f"f{i}.xml": b"<x/>" for i in range(51)}
    r = await _yukle(client, t["headers"], "cok.zip", _zip(uyeler))
    assert r.status_code == 422


async def test_zip_bombasi_oran_siniri(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    bomba = _zip({"bomba.xml": b"0" * (4 * 1024 * 1024)})
    assert len(bomba) < MAX_DOSYA_BAYT
    r = await _yukle(client, t["headers"], "bomba.zip", bomba)
    assert r.status_code == 422
    assert "oranı" in r.json()["detail"]


async def test_zip_acilmis_toplam_siniri(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    uyeler = {f"b{i}.xml": b"\x00" * (4 * 1024 * 1024) for i in range(7)}
    r = await _yukle(client, t["headers"], "toplam.zip", _zip(uyeler))
    assert r.status_code == 422
    assert "açılmış" in r.json()["detail"]


async def test_zip_bozuk_ve_xml_yok(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await _yukle(client, t["headers"], "yalniz.zip", _zip({"a.txt": b"x"}))
    assert r.status_code == 422
    assert "XML" in r.json()["detail"]
    sahte = b"PK\x03\x04" + b"bozuk" * 10
    assert (await _yukle(client, t["headers"], "sahte.zip", sahte)).status_code == 422


def test_ayikla_tek_xml_zip_degil() -> None:
    sonuc = ayikla("tek.xml", b"<Invoice/>")
    assert sonuc.zip_mi is False and sonuc.dosyalar == [("tek.xml", b"<Invoice/>")]


async def test_urun_kod_ve_ad_onerisi(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    kod_urun = await _urun_ekle(client, t["headers"], "TNR-01", "Lazer toner")
    ad_urun = await _urun_ekle(client, t["headers"], "STK-9", "Kagit A4 500 yaprak")
    r = await _yukle(client, t["headers"], "tedarikci_temel.xml")
    satirlar = r.json()["sonuclar"][0]["onizleme"]["satirlar"]
    assert satirlar[0]["oneri"]["urun_id"] == ad_urun and satirlar[0]["oneri"]["kaynak"] == "ad"
    assert satirlar[1]["oneri"]["urun_id"] == kod_urun and satirlar[1]["oneri"]["kaynak"] == "kod"
    assert satirlar[2]["oneri"] is None


async def test_urun_eslemesi_hafizada_kalir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    urun = await _urun_ekle(client, t["headers"], "KGT-A4", "A4 kagit paketi")
    cari_id = await _cari_ekle(client, t["headers"])

    ilk = await _yukle(client, t["headers"], "tedarikci_temel.xml")
    gelen_id = ilk.json()["sonuclar"][0]["gelen_fatura_id"]
    a = await _aktar(client, t["headers"], gelen_id, {"satirlar": [{"sira": 1, "urun_id": urun}]})
    assert a.status_code == 201, a.text

    ikinci = await _yukle(client, t["headers"], "tedarikci_temel_2.xml")
    assert ikinci.status_code == 200, ikinci.text
    satir = ikinci.json()["sonuclar"][0]["onizleme"]["satirlar"][0]
    assert satir["oneri"]["urun_id"] == urun and satir["oneri"]["kaynak"] == "hafiza"

    a2 = await _aktar(client, t["headers"], ikinci.json()["sonuclar"][0]["gelen_fatura_id"], {})
    assert a2.status_code == 201, a2.text
    fatura = (await client.get(f"/api/fatura/{a2.json()['fatura_id']}", headers=t["headers"])).json()
    assert fatura["satirlar"][0]["urun_id"] == urun
    assert fatura["satirlar"][0]["aciklama"] == "Kagit A4 500 yaprak"
    assert a2.json()["cari_id"] == cari_id


async def test_urun_secimi_gecersiz_urun(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await _yukle(client, t["headers"], "tedarikci_temel.xml")
    a = await _aktar(
        client,
        t["headers"],
        r.json()["sonuclar"][0]["gelen_fatura_id"],
        {"yeni_tedarikci_onay": True, "satirlar": [{"sira": 1, "urun_id": str(uuid.uuid4())}]},
    )
    assert a.status_code == 422


async def test_listele_ve_goster(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await _yukle(client, t["headers"], "tedarikci_temel.xml")
    gelen_id = r.json()["sonuclar"][0]["gelen_fatura_id"]
    liste = (await client.get("/api/gelen-fatura", params={"durum": "onizleme"}, headers=t["headers"])).json()
    assert [k["id"] for k in liste] == [gelen_id]
    goster = await client.get(f"/api/gelen-fatura/{gelen_id}", headers=t["headers"])
    assert goster.status_code == 200 and goster.json()["durum"] == "onizleme"
    assert (await client.get(f"/api/gelen-fatura/{uuid.uuid4()}", headers=t["headers"])).status_code == 404


async def test_rls_kiracilar_arasi_izolasyon(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("gfa")
    b = await make_tenant("gfb")
    r = await _yukle(client, a["headers"], "tedarikci_temel.xml")
    gelen_id = r.json()["sonuclar"][0]["gelen_fatura_id"]

    assert (await client.get("/api/gelen-fatura", headers=b["headers"])).json() == []
    assert (await client.get(f"/api/gelen-fatura/{gelen_id}", headers=b["headers"])).status_code == 404
    assert (await _aktar(client, b["headers"], gelen_id)).status_code == 404

    ayni = await _yukle(client, b["headers"], "tedarikci_temel.xml")
    assert ayni.status_code == 200 and ayni.json()["sonuclar"][0]["durum"] == "onizleme"

    sm = get_sessionmaker()
    async with sm() as session:
        async with session.begin():
            await set_tenant(session, uuid.UUID(_tenant_id(b)))
            satirlar = (await session.execute(text("SELECT id FROM gelen_faturalar"))).all()
            assert [str(s[0]) for s in satirlar] == [ayni.json()["sonuclar"][0]["gelen_fatura_id"]]


def _tenant_id(t: dict) -> str:
    import jwt

    return jwt.decode(t["tokens"]["access_token"], options={"verify_signature": False})["tenant_id"]


async def test_salt_okunur_onizleme_yapamaz(client: AsyncClient, make_tenant) -> None:
    from tests.test_kullanici_yetki import _kullanici_olustur

    t = await make_tenant("gfy")
    headers, _, _ = await _kullanici_olustur(client, t, "salt_okunur")
    r = await _yukle(client, headers, "tedarikci_temel.xml")
    assert r.status_code == 403
    assert (await client.get("/api/gelen-fatura", headers=headers)).status_code == 200


async def test_satir_siniri_500_kabul_501_reddedilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    kabul = await _yukle(client, t["headers"], "sinir500.xml", _satirli(500), "sinir500.xml")
    assert kabul.status_code == 200, kabul.text
    assert len(kabul.json()["sonuclar"][0]["onizleme"]["satirlar"]) == 500
    red = await _yukle(client, t["headers"], "sinir501.xml", _satirli(501), "sinir501.xml")
    assert red.status_code == 422
    assert "en fazla 500 satır" in red.text


async def _select_sayisi(client: AsyncClient, headers: dict, icerik: bytes, dosya_adi: str) -> int:
    sayac = {"n": 0}

    def say(conn, cursor, statement, parameters, context, executemany) -> None:
        if statement.lstrip().upper().startswith("SELECT"):
            sayac["n"] += 1

    event.listen(Engine, "before_cursor_execute", say)
    try:
        r = await _yukle(client, headers, dosya_adi, icerik, dosya_adi)
        assert r.status_code == 200, r.text
    finally:
        event.remove(Engine, "before_cursor_execute", say)
    return sayac["n"]


async def test_oneri_sorgu_sayisi_satir_sayisindan_bagimsiz(client: AsyncClient, make_tenant) -> None:
    kucuk = await make_tenant()
    buyuk = await make_tenant()
    for t in (kucuk, buyuk):
        await _urun_ekle(client, t["headers"], "NPL-01", "Kagit A4 500 yaprak")
        await _urun_ekle(client, t["headers"], "NPL-02", "Lazer toner")
    az = await _select_sayisi(client, kucuk["headers"], _satirli(2), "az.xml")
    cok = await _select_sayisi(client, buyuk["headers"], _satirli(300), "cok.xml")
    assert az > 0
    assert cok == az, f"satir sayisina bagli sorgu artisi: 2 satir={az}, 300 satir={cok}"
