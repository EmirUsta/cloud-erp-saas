from __future__ import annotations

import json
import uuid
from decimal import Decimal
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import text

from app.core import secretbox
from app.core.db import get_sessionmaker, set_tenant
from app.modules.pazaryeri import providers
from tests.test_kullanici_yetki import _kullanici_olustur

BASE = "/api/pazaryeri"
FIXTURE = Path(__file__).resolve().parents[1] / "app" / "modules" / "pazaryeri" / "mock_siparisler.json"
BASLANGIC = "2026-10-01"
BITIS = "2026-10-08"


async def _mock_baglanti(client: AsyncClient, t: dict) -> str:
    r = await client.post(f"{BASE}/baglantilar", json={"pazaryeri": "mock", "ad": "Mock Mağaza"}, headers=t["headers"])
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _senkron(client: AsyncClient, t: dict, bid: str) -> dict:
    r = await client.post(
        f"{BASE}/{bid}/senkron", json={"baslangic": BASLANGIC, "bitis": BITIS}, headers=t["headers"]
    )
    assert r.status_code == 200, r.text
    return r.json()


async def _siparisler(client: AsyncClient, t: dict) -> dict[str, dict]:
    r = await client.get(f"{BASE}/siparisler", params={"limit": 500}, headers=t["headers"])
    assert r.status_code == 200, r.text
    return {s["siparis_no"]: s for s in r.json()}


async def _urun(client: AsyncClient, t: dict, kod: str) -> str:
    r = await client.post(
        "/api/stok",
        json={
            "kod": kod,
            "ad": f"Ürün {kod}",
            "birim": "adet",
            "kdv_orani": 20,
            "alis_fiyati": "5",
            "satis_fiyati": "10",
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _faturala(client: AsyncClient, t: dict, siparis_id: str):
    return await client.post(f"{BASE}/siparis/{siparis_id}/faturala", headers=t["headers"])


async def _senkronlu_tenant(client: AsyncClient, make_tenant) -> tuple[dict, str, dict[str, dict]]:
    t = await make_tenant("pz")
    bid = await _mock_baglanti(client, t)
    await _senkron(client, t, bid)
    return t, bid, await _siparisler(client, t)


async def test_mock_senkron_yeni_ve_mukerrer_koruma(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("pz")
    bid = await _mock_baglanti(client, t)
    ilk = await _senkron(client, t, bid)
    assert ilk["toplam"] == 6
    assert ilk["yeni"] == 6
    assert ilk["guncellenen"] == 0

    ikinci = await _senkron(client, t, bid)
    assert ikinci["yeni"] == 0
    assert ikinci["toplam"] == 6

    siparisler = await _siparisler(client, t)
    assert len(siparisler) == 6
    assert "MOCK-1006" not in siparisler
    assert siparisler["MOCK-1003"]["durum"] == "iptal"
    assert siparisler["MOCK-1004"]["durum"] == "iptal"
    assert siparisler["MOCK-1001"]["durum"] == "yeni"


async def test_senkron_araligi_90_gunden_uzun_reddedilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("pz")
    bid = await _mock_baglanti(client, t)
    r = await client.post(
        f"{BASE}/{bid}/senkron", json={"baslangic": "2026-01-01", "bitis": "2026-10-08"}, headers=t["headers"]
    )
    assert r.status_code == 422


async def test_iptal_ve_iade_siparisi_faturalanamaz(client: AsyncClient, make_tenant) -> None:
    t, _, siparisler = await _senkronlu_tenant(client, make_tenant)
    for no in ("MOCK-1003", "MOCK-1004"):
        r = await _faturala(client, t, siparisler[no]["id"])
        assert r.status_code == 409, r.text


async def test_eslenmemis_satir_422_ve_liste(client: AsyncClient, make_tenant) -> None:
    t, _, siparisler = await _senkronlu_tenant(client, make_tenant)
    r = await _faturala(client, t, siparisler["MOCK-1005"]["id"])
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert detail["eslemesiz_satirlar"] == [
        {"sira": 0, "barkod": "8690000000999", "stok_kodu": "YOK-1", "ad": "Bilinmeyen Ürün"}
    ]
    assert (await _siparisler(client, t))["MOCK-1005"]["durum"] == "yeni"


async def test_kdv_dahil_fiyattan_matrah_kurus_dogrulugu(client: AsyncClient, make_tenant) -> None:
    t, _, siparisler = await _senkronlu_tenant(client, make_tenant)
    await _urun(client, t, "KOD-A")
    await _urun(client, t, "KOD-B")
    kalem_id = await _urun(client, t, "KALEM-1")
    r = await client.post(
        f"{BASE}/eslemeler",
        json={"pazaryeri": "mock", "barkod": "8690000000033", "urun_id": kalem_id},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text

    r1 = await _faturala(client, t, siparisler["MOCK-1001"]["id"])
    assert r1.status_code == 200, r1.text
    out1 = r1.json()
    assert Decimal(out1["matrah"]) == Decimal("199.83")
    assert Decimal(out1["kdv"]) == Decimal("39.97")
    assert Decimal(out1["genel_toplam"]) == Decimal("239.80")
    assert Decimal(out1["yuvarlama_farki"]) == Decimal("0")

    r2 = await _faturala(client, t, siparisler["MOCK-1002"]["id"])
    assert r2.status_code == 200, r2.text
    out2 = r2.json()
    assert Decimal(out2["matrah"]) == Decimal("322.39")
    assert Decimal(out2["kdv"]) == Decimal("62.21")
    assert Decimal(out2["genel_toplam"]) == Decimal("384.60")
    assert Decimal(out2["komisyon_tutari"]) == Decimal("21.40")

    fatura = (await client.get(f"/api/fatura/{out2['fatura_id']}", headers=t["headers"])).json()
    assert fatura["durum"] == "taslak"
    assert fatura["tip"] == "satis"
    assert Decimal(fatura["matrah"]) == Decimal("322.39")
    assert Decimal(fatura["genel_toplam"]) == Decimal("384.60")


async def test_sipariş_tekrar_faturalanamaz(client: AsyncClient, make_tenant) -> None:
    t, _, siparisler = await _senkronlu_tenant(client, make_tenant)
    await _urun(client, t, "KOD-A")
    sid = siparisler["MOCK-1001"]["id"]
    assert (await _faturala(client, t, sid)).status_code == 200
    assert (await _faturala(client, t, sid)).status_code == 409


async def test_esleme_hafizasi_ve_cari_eslestirme(client: AsyncClient, make_tenant) -> None:
    t, _, siparisler = await _senkronlu_tenant(client, make_tenant)
    await _urun(client, t, "KOD-A")

    out1 = (await _faturala(client, t, siparisler["MOCK-1001"]["id"])).json()
    esl = await client.get(f"{BASE}/eslemeler", params={"pazaryeri": "mock"}, headers=t["headers"])
    assert any(e["barkod"] == "8690000000011" for e in esl.json())

    out7 = (await _faturala(client, t, siparisler["MOCK-1007"]["id"])).json()
    assert out7["cari_id"] == out1["cari_id"]

    cariler = (await client.get("/api/cari", headers=t["headers"])).json()
    tckn_cariler = [c for c in cariler if c["vergi_no"] == "10000000146"]
    assert len(tckn_cariler) == 1


async def test_eslemeyi_urun_ile_kaydet_ve_guncelle(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("pz")
    a = await _urun(client, t, "URUN-A")
    b = await _urun(client, t, "URUN-B")
    body = {"pazaryeri": "mock", "barkod": "9990000000001", "urun_id": a}
    r1 = await client.post(f"{BASE}/eslemeler", json=body, headers=t["headers"])
    assert r1.status_code == 201
    r2 = await client.post(f"{BASE}/eslemeler", json={**body, "urun_id": b}, headers=t["headers"])
    assert r2.status_code == 201
    liste = (await client.get(f"{BASE}/eslemeler", headers=t["headers"])).json()
    assert [(e["barkod"], e["urun_id"]) for e in liste] == [("9990000000001", b)]
    assert (await client.delete(f"{BASE}/eslemeler/{r1.json()['id']}", headers=t["headers"])).status_code == 204


async def test_toplu_faturala_kismi_basari(client: AsyncClient, make_tenant) -> None:
    t, _, siparisler = await _senkronlu_tenant(client, make_tenant)
    await _urun(client, t, "KOD-A")
    ok_id = siparisler["MOCK-1007"]["id"]
    bad_id = siparisler["MOCK-1005"]["id"]
    r = await client.post(
        f"{BASE}/siparis/toplu-faturala", json={"siparis_ids": [ok_id, bad_id]}, headers=t["headers"]
    )
    assert r.status_code == 200, r.text
    sonuc = {s["siparis_id"]: s for s in r.json()}
    assert sonuc[ok_id]["basarili"] is True and sonuc[ok_id]["fatura_id"]
    assert sonuc[bad_id]["basarili"] is False and sonuc[bad_id]["hata"]
    after = await _siparisler(client, t)
    assert after["MOCK-1007"]["durum"] == "faturalandi"
    assert after["MOCK-1005"]["durum"] == "yeni"


async def test_iptal_edilen_faturalanmis_siparis_uyari_verir(
    client: AsyncClient, make_tenant, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    t, bid, siparisler = await _senkronlu_tenant(client, make_tenant)
    await _urun(client, t, "KOD-A")
    assert (await _faturala(client, t, siparisler["MOCK-1001"]["id"])).status_code == 200

    veri = json.loads(FIXTURE.read_text(encoding="utf-8"))
    for kayit in veri["siparisler"]:
        if kayit["siparis_no"] == "MOCK-1001":
            kayit["durum"] = "iptal"
            kayit["pazaryeri_durumu"] = "Cancelled"
    yeni_kaynak = tmp_path / "iptal.json"
    yeni_kaynak.write_text(json.dumps(veri), encoding="utf-8")
    monkeypatch.setattr(providers, "MOCK_FIXTURE", yeni_kaynak)

    sonuc = await _senkron(client, t, bid)
    assert sonuc["iptal_uyari"] == 1
    kayit = (await _siparisler(client, t))["MOCK-1001"]
    assert kayit["durum"] == "faturalandi"
    assert kayit["iptal_uyari"] is True


async def test_api_anahtari_yanit_ve_db_de_duz_metin_degil(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("pz")
    anahtar = "GIZLI-ANAHTAR-9876"
    r = await client.post(
        f"{BASE}/baglantilar",
        json={"pazaryeri": "trendyol", "ad": "Trendyol Mağaza", "api_anahtar": anahtar, "api_gizli": "sir-gizli"},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["api_anahtar_maske"] == "****9876"
    assert anahtar not in r.text and "sir-gizli" not in r.text
    assert "api_bilgileri_sifreli" not in body

    lst = await client.get(f"{BASE}/baglantilar", headers=t["headers"])
    assert anahtar not in lst.text

    async with get_sessionmaker()() as s:
        async with s.begin():
            tid = uuid.UUID(
                (await client.get("/api/auth/me", headers=t["headers"])).json()["tenant_id"]
            )
            await set_tenant(s, tid)
            raw = (
                await s.execute(
                    text("SELECT api_bilgileri_sifreli FROM pazaryeri_baglantilari WHERE id = :i"),
                    {"i": uuid.UUID(body["id"])},
                )
            ).scalar_one()
    assert anahtar not in raw and "sir-gizli" not in raw
    assert json.loads(secretbox.coz(raw))["api_anahtar"] == anahtar
    assert json.loads(secretbox.coz(raw))["api_gizli"] == "sir-gizli"

    senkron = await client.post(f"{BASE}/{body['id']}/senkron", json={}, headers=t["headers"])
    assert senkron.status_code == 422


async def test_baglanti_ekleme_yalniz_yonetici(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("pz")
    satis, _, _ = await _kullanici_olustur(client, t, "satis")
    r = await client.post(f"{BASE}/baglantilar", json={"pazaryeri": "mock", "ad": "X"}, headers=satis)
    assert r.status_code == 403
    bid = await _mock_baglanti(client, t)
    r = await client.delete(f"{BASE}/baglantilar/{bid}", headers=satis)
    assert r.status_code == 403
    assert (await client.get(f"{BASE}/baglantilar", headers=satis)).status_code == 200


async def test_salt_okunur_faturalayamaz(client: AsyncClient, make_tenant) -> None:
    t, _, siparisler = await _senkronlu_tenant(client, make_tenant)
    salt, _, _ = await _kullanici_olustur(client, t, "salt_okunur")
    r = await client.post(f"{BASE}/siparis/{siparisler['MOCK-1007']['id']}/faturala", headers=salt)
    assert r.status_code == 403
    assert (await client.get(f"{BASE}/siparisler", headers=salt)).status_code == 200


async def test_rls_kiracilar_arasi_izolasyon(client: AsyncClient, make_tenant) -> None:
    a, _, siparisler_a = await _senkronlu_tenant(client, make_tenant)
    b = await make_tenant("pz-b")
    assert (await _siparisler(client, b)) == {}
    r = await client.get(f"{BASE}/siparisler/{siparisler_a['MOCK-1001']['id']}", headers=b["headers"])
    assert r.status_code == 404
    assert (await _faturala(client, b, siparisler_a["MOCK-1007"]["id"])).status_code == 404
    assert (await client.get(f"{BASE}/baglantilar", headers=b["headers"])).json() == []

    tid_b = uuid.UUID((await client.get("/api/auth/me", headers=b["headers"])).json()["tenant_id"])
    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, tid_b)
            kalan = (await s.execute(text("SELECT count(*) FROM pazaryeri_siparisleri"))).scalar_one()
    assert kalan == 0


async def test_saglayicilar_adapter_durumu(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("pz")
    r = await client.get(f"{BASE}/saglayicilar", headers=t["headers"])
    assert r.status_code == 200
    hazir = {s["ad"]: s["adapter_hazir"] for s in r.json()}
    assert hazir["mock"] is True
    assert hazir["trendyol"] is False


async def test_api_anahtarsiz_baglanti_sabit_422_mesaji(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("pz")
    r = await client.post(
        f"{BASE}/baglantilar",
        json={"pazaryeri": "trendyol", "ad": "TY", "api_gizli": "GIZLI-ICERIK-77"},
        headers=t["headers"],
    )
    assert r.status_code == 422
    assert r.json()["detail"] == "api_anahtar gerekli"
    assert "GIZLI-ICERIK-77" not in r.text


async def test_gecersiz_api_gizli_422_yanitinda_yansimaz(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("pz")
    r = await client.post(
        f"{BASE}/baglantilar",
        json={"pazaryeri": "mock", "ad": "M", "api_gizli": "SIRRR" + "x" * 600},
        headers=t["headers"],
    )
    assert r.status_code == 422
    assert "SIRRR" not in r.text
    assert all("input" not in hata for hata in r.json()["detail"])
