from __future__ import annotations

import io
import json
from decimal import Decimal
from pathlib import Path

from httpx import AsyncClient
from openpyxl import Workbook

FIX = Path(__file__).parent / "fixtures" / "goc"


def _fixture(ad: str) -> bytes:
    return (FIX / ad).read_bytes()


async def _post(client: AsyncClient, t: dict, yol: str, tur: str, data: bytes, name: str = "a.csv", **params):
    return await client.post(
        f"/api/goc/{yol}/{tur}",
        files={"dosya": (name, data, "application/octet-stream")},
        params=params,
        headers=t["headers"],
    )


async def _cari(client: AsyncClient, t: dict, vergi: str, unvan: str) -> None:
    r = await client.post(
        "/api/cari", json={"unvan": unvan, "vergi_no": vergi, "tip": "musteri"}, headers=t["headers"]
    )
    assert r.status_code == 201, r.text


async def _liste(client: AsyncClient, t: dict, yol: str) -> list[dict]:
    return (await client.get(yol, headers=t["headers"])).json()


def _xlsx_rapor(rows: list[list | None]) -> bytes:
    wb = Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r or [])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


async def test_profil_listesi(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await client.get("/api/goc/profiller", headers=t["headers"])
    assert r.status_code == 200, r.text
    profiller = r.json()
    assert [p["id"] for p in profiller] == ["genel", "parasut", "logo", "mikro", "zirve", "luca"]
    assert all(not p["ornek_dogrulandi"] for p in profiller)
    assert [p["program"] for p in profiller] == [False, True, True, True, True, True]


async def test_parasut_otomatik_tespit_ve_uygula(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    data = _fixture("parasut_cari.csv")
    j = (await _post(client, t, "onizleme", "cari", data, "parasut_cari.csv")).json()
    assert j["profil"] == "parasut" and j["profil_otomatik"] is True
    assert j["baslik_satiri"] == 4 and j["ustte_atlanan"] == 2
    assert j["gecerli_sayisi"] == 2 and j["hatali_sayisi"] == 0
    assert j["eslesmeyen_sutunlar"] == []
    assert j["eslesen_sutunlar"]["Ticari Unvan"] == "unvan"
    assert "Doğrulanamadı" in j["dogrulanamadi"]
    adaylar = {a["id"]: a["puan"] for a in j["profil_adaylari"]}
    assert adaylar["parasut"] > adaylar["genel"]

    r = await _post(client, t, "uygula", "cari", data, "parasut_cari.csv")
    assert r.status_code == 200, r.text
    assert r.json()["olusturulan"] == 2
    lst = {c["vergi_no"]: c for c in await _liste(client, t, "/api/cari")}
    assert lst["1234567890"]["unvan"] == "Çelik Ticaret A.Ş." and lst["1234567890"]["tip"] == "musteri"
    assert lst["9876543217"]["tip"] == "tedarikci"


async def test_logo_windows1254_stok(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    data = _fixture("logo_malzeme_1254.csv")
    j = (await _post(client, t, "onizleme", "stok", data, "logo.csv")).json()
    assert j["profil"] == "logo" and j["baslik_satiri"] == 2
    assert j["sutun_hatalari"] == [] and j["gecerli_sayisi"] == 2
    assert j["eslesen_sutunlar"]["Malzeme Adı"] == "ad"

    r = await _post(client, t, "uygula", "stok", data, "logo.csv")
    assert r.status_code == 200, r.text
    assert r.json()["olusturulan"] == 2
    lst = {u["kod"]: u for u in await _liste(client, t, "/api/stok")}
    assert lst["M-001"]["ad"] == "Çay Bardağı"
    assert Decimal(lst["M-001"]["alis_fiyati"]) == Decimal("1234.56")
    assert Decimal(lst["M-001"]["satis_fiyati"]) == Decimal("2000.5")
    assert lst["M-002"]["ad"] == "Şeker (Kristal)"


async def test_genel_profil_zorlama_ve_elle_esleme(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    data = _fixture("logo_malzeme_1254.csv")
    j = (await _post(client, t, "onizleme", "stok", data, "logo.csv", profil="genel")).json()
    assert j["profil"] == "genel" and j["profil_otomatik"] is False
    assert "Malzeme Adı" in j["eslesmeyen_sutunlar"]
    assert j["sutun_hatalari"] and j["gecerli_sayisi"] == 0

    esleme = {
        "0": "kod", "1": "ad", "2": "birim", "3": "kdv_orani",
        "4": "alis_fiyati", "5": "satis_fiyati", "6": "acilis_miktari",
    }
    j = (await _post(client, t, "onizleme", "stok", data, "logo.csv", profil="genel", esleme=json.dumps(esleme))).json()
    assert j["sutun_hatalari"] == [] and j["gecerli_sayisi"] == 2
    assert j["sutunlar"][1]["alan"] == "ad" and j["sutunlar"][1]["onerilen"] is None
    assert j["sutunlar"][0]["onerilen"] == "kod"

    bozuk = dict(esleme, **{"1": "olmayan"})
    j = (await _post(client, t, "onizleme", "stok", data, "logo.csv", profil="genel", esleme=json.dumps(bozuk))).json()
    assert any("Bilinmeyen alan" in m for m in j["sutun_hatalari"])
    assert j["gecerli_sayisi"] == 0

    iki_kez = dict(esleme, **{"2": "kod"})
    j = (await _post(client, t, "onizleme", "stok", data, "logo.csv", profil="genel", esleme=json.dumps(iki_kez))).json()
    assert any("birden fazla sütuna" in m for m in j["sutun_hatalari"])

    r = await _post(client, t, "uygula", "stok", data, "logo.csv", profil="genel", esleme=json.dumps(esleme))
    assert r.status_code == 200, r.text
    assert r.json()["olusturulan"] == 2


async def test_baslik_ilk_on_satirda_aranir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    ok = [f"Rapor satırı {i}" for i in range(9)] + ["Ünvan;Vergi No;Tip", "Alfa Ltd;1234567890;musteri"]
    j = (await _post(client, t, "onizleme", "cari", "\n".join(ok).encode("utf-8"), "r.csv")).json()
    assert j["baslik_satiri"] == 10 and j["ustte_atlanan"] == 9
    assert j["gecerli_sayisi"] == 1 and j["sutun_hatalari"] == []

    uzak = [f"Rapor satırı {i}" for i in range(11)] + ["Ünvan;Vergi No;Tip", "Alfa Ltd;1234567890;musteri"]
    j = (await _post(client, t, "onizleme", "cari", "\n".join(uzak).encode("utf-8"), "r.csv")).json()
    assert j["sutun_hatalari"] and j["gecerli_sayisi"] == 0


async def test_rapor_basligi_xlsx_mikro(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    data = _xlsx_rapor(
        [
            ["Mikro Kart Listesi"],
            None,
            ["Kart Ünvanı", "Kart Vergi No", "Tip"],
            ["Mikro Ltd", "5555555553", "Müşteri"],
            ["Mikro Tedarik", "6666666667", "Tedarikçi"],
        ]
    )
    j = (await _post(client, t, "onizleme", "cari", data, "mikro.xlsx")).json()
    assert j["profil"] == "mikro"
    assert j["baslik_satiri"] == 3 and j["ustte_atlanan"] == 1
    assert j["gecerli_sayisi"] == 2 and j["toplam_satir"] == 2
    r = await _post(client, t, "uygula", "cari", data, "mikro.xlsx")
    assert r.status_code == 200, r.text
    lst = {c["vergi_no"]: c for c in await _liste(client, t, "/api/cari")}
    assert lst["5555555553"]["tip"] == "musteri" and lst["6666666667"]["tip"] == "tedarikci"


async def test_acilis_borc_alacak_ve_eksik_cari(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _cari(client, t, "1111111114", "Alfa Lojistik")
    await _cari(client, t, "2222222224", "Beta Gıda")
    data = _fixture("genel_acilis.csv")
    j = (await _post(client, t, "onizleme", "acilis-bakiye", data, "genel.csv")).json()
    assert j["profil"] == "genel"
    assert j["gecerli_sayisi"] == 2 and j["hatali_sayisi"] == 1
    assert any("kayıtlı cari bulunamadı" in h["mesaj"] for h in j["hatalar"])
    assert Decimal(j["toplam_borc"]) == Decimal("1234.56")
    assert Decimal(j["toplam_alacak"]) == Decimal("500")
    assert Decimal(j["dosya_net"]) == Decimal("734.56")
    assert j["bakiye_toplami"] is None

    assert (await _post(client, t, "uygula", "acilis-bakiye", data, "genel.csv")).status_code == 422
    r = await _post(client, t, "uygula", "acilis-bakiye", data, "genel.csv", atla_hatalilari="true")
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["olusturulan"] == 2 and j["atlanan_hatali"] == 1
    assert j["mutabakat"]["uyusuyor"] is True
    bakiyeler = {c["vergi_no"]: Decimal(c["sonuc_bakiye"]) for c in j["cariler"]}
    assert bakiyeler == {"1111111114": Decimal("1234.56"), "2222222224": Decimal("-500")}


async def test_luca_parantezli_negatif_unvan_eslesmesi(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _cari(client, t, "4444444444", "Delta Otomotiv")
    data = _fixture("luca_acilis.csv")
    j = (await _post(client, t, "onizleme", "acilis-bakiye", data, "luca.csv")).json()
    assert j["profil"] == "luca" and j["gecerli_sayisi"] == 1 and j["hatali_sayisi"] == 0
    assert j["eslesmeyen_sutunlar"] == ["Cari Kodu"]
    assert Decimal(j["dosya_net"]) == Decimal("-250")
    assert Decimal(j["bakiye_toplami"]) == Decimal("-250")
    assert Decimal(j["toplam_alacak"]) == Decimal("250")

    r = await _post(client, t, "uygula", "acilis-bakiye", data, "luca.csv", beklenen_bakiye="-100")
    assert r.status_code == 422 and "uyuşmuyor" in str(r.json()["detail"])

    r = await _post(client, t, "uygula", "acilis-bakiye", data, "luca.csv", beklenen_bakiye="-250")
    assert r.status_code == 200, r.text
    m = r.json()["mutabakat"]
    assert m["uyusuyor"] is True and m["kaynak"] == "parametre"


async def test_mukerrer_satir_karari_ve_dosya_ici(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _cari(client, t, "1111111114", "Eski Alfa")
    data = "Ünvan;Vergi No;Tip\nYeni Alfa;1111111114;musteri\nYeni Beta;2222222224;musteri\nBeta Tekrar;2222222224;tedarikci\n".encode("utf-8")

    j = (await _post(client, t, "onizleme", "cari", data, "m.csv")).json()
    assert j["mukerrer_sayisi"] == 2
    kaynaklar = {m["kaynak"]: m for m in j["mukerrerler"]}
    assert kaynaklar["veritabani"]["satir"] == 2
    assert kaynaklar["dosya"]["satir"] == 4 and kaynaklar["dosya"]["ilk_satir"] == 3

    r = await _post(client, t, "uygula", "cari", data, "m.csv")
    assert r.status_code == 200, r.text
    assert r.json()["olusturulan"] == 1 and r.json()["atlanan_mukerrer"] == 2

    karar = json.dumps({"2": "guncelle"})
    r = await _post(client, t, "uygula", "cari", data, "m.csv", kararlar=karar)
    assert r.status_code == 200, r.text
    assert r.json()["guncellenen"] == 1
    lst = {c["vergi_no"]: c["unvan"] for c in await _liste(client, t, "/api/cari")}
    assert lst["1111111114"] == "Yeni Alfa"
    assert lst["2222222224"] == "Yeni Beta"


async def test_gecersiz_profil_ve_esleme_json(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    data = _fixture("parasut_cari.csv")
    r = await _post(client, t, "onizleme", "cari", data, "p.csv", profil="xyz")
    assert r.status_code == 422
    r = await _post(client, t, "onizleme", "cari", data, "p.csv", esleme="{bozuk")
    assert r.status_code == 422
    r = await _post(client, t, "onizleme", "cari", data, "p.csv", kararlar=json.dumps({"3": "belki"}))
    assert r.status_code == 422


async def test_profil_tespiti_basliklara_gore(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    durumlar = [
        ("cari", "Cari Hesap Unvanı;Vergi No;Tip\nZ Ltd;1234567890;musteri\n", "zirve"),
        ("acilis-bakiye", "Hesap Adı;Hesap Bakiyesi\nZ Ltd;(10,00)\n", "zirve"),
        ("stok", "Malzeme Kodu;Malzeme Adı;Birim\nS-1;Kalem;adet\n", "logo"),
        ("cari", "Ünvan;Vergi No;Tip\nGenel Ltd;1234567890;musteri\n", "genel"),
    ]
    for tur, metin, beklenen in durumlar:
        j = (await _post(client, t, "onizleme", tur, metin.encode("utf-8"), "d.csv")).json()
        assert j["profil"] == beklenen, (tur, j["profil_adaylari"])
        assert j["profil_otomatik"] is True
