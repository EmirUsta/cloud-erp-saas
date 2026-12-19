from __future__ import annotations

import uuid
from datetime import date

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.core.db import get_sessionmaker, set_tenant
from app.modules.denetim.models import DenetimKaydi
from app.modules.kvkk.service import maske_ham
from app.modules.pazaryeri.models import PazaryeriSiparis
from tests.test_kullanici_yetki import _kullanici_olustur

BASE = "/api/kvkk"
TCKN = "10000000146"
EMAIL = "musteri@kvkk-test.example.com"
PAROLA = "supersecret1"


async def _tenant_id(client: AsyncClient, t: dict) -> uuid.UUID:
    r = await client.get("/api/auth/me", headers=t["headers"])
    assert r.status_code == 200, r.text
    return uuid.UUID(r.json()["tenant_id"])


async def _cari(client: AsyncClient, t: dict, unvan: str = "Ayşe Yılmaz", vergi_no: str | None = TCKN) -> str:
    r = await client.post(
        "/api/cari",
        json={
            "unvan": unvan,
            "vergi_no": vergi_no,
            "tip": "musteri",
            "telefon": "05321234567",
            "email": EMAIL,
            "adres": "Kadıköy / İstanbul",
            "il": "İstanbul",
            **({"ad": unvan.rsplit(" ", 1)[0], "soyad": unvan.rsplit(" ", 1)[1]} if vergi_no and len(vergi_no) == 11 else {}),
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _urun(client: AsyncClient, t: dict) -> str:
    r = await client.post(
        "/api/stok",
        json={"kod": f"K{uuid.uuid4().hex[:6]}", "ad": "Urun", "birim": "adet", "kdv_orani": 20,
              "alis_fiyati": "5", "satis_fiyati": "10"},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    urun_id = r.json()["id"]
    r = await client.post("/api/stok/duzeltme", json={"urun_id": urun_id, "miktar": "100"}, headers=t["headers"])
    assert r.status_code == 201, r.text
    return urun_id


async def _onayli_fatura(client: AsyncClient, t: dict, cari_id: str) -> dict:
    urun = await _urun(client, t)
    r = await client.post(
        "/api/fatura",
        json={"tip": "satis", "cari_id": cari_id,
              "satirlar": [{"urun_id": urun, "miktar": "1", "birim_fiyat": "100", "kdv_orani": 20}]},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    f = r.json()
    r = await client.post(f"/api/fatura/{f['id']}/onayla", headers=t["headers"])
    assert r.status_code == 200, r.text
    return r.json()


async def _pazaryeri_siparisi(tenant_id: uuid.UUID, cari_id: str | None, ad: str, tckn: str | None) -> uuid.UUID:
    sid = uuid.uuid4()
    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, tenant_id)
            s.add(
                PazaryeriSiparis(
                    id=sid,
                    tenant_id=tenant_id,
                    pazaryeri="mock",
                    siparis_no=f"KVKK-{uuid.uuid4().hex[:8]}",
                    siparis_tarihi=date(2026, 10, 5),
                    durum="yeni",
                    musteri_ad=ad,
                    musteri_tckn_vkn=tckn,
                    musteri_adres="Kadıköy / İstanbul",
                    cari_id=uuid.UUID(cari_id) if cari_id else None,
                    satirlar=[{"ad": "Kahve 250g", "miktar": "2"}],
                    ham={
                        "siparis_no": "X",
                        "musteri": {"ad": ad, "tckn_vkn": tckn, "adres": "Kadıköy / İstanbul"},
                        "alici": {"telefon": "05321234567", "email": EMAIL},
                        "satirlar": [{"ad": "Kahve 250g"}],
                    },
                )
            )
    return sid


async def _pazaryeri_ham(sid: uuid.UUID, tenant_id: uuid.UUID) -> PazaryeriSiparis:
    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, tenant_id)
            return await s.get(PazaryeriSiparis, sid)  # type: ignore[return-value]


def test_maske_ham_kisisel_alanlari_siler_urun_adini_korur() -> None:
    ham = {
        "siparis_no": "MOCK-1",
        "musteri": {"ad": "Ayşe", "tckn_vkn": TCKN, "adres": "Adres"},
        "alici": {"telefon": "0532", "email": EMAIL, "ad": "Ayşe"},
        "satirlar": [{"ad": "Kahve 250g", "barkod": "869"}],
        "komisyon": "9.25",
    }
    degisen: list[str] = []
    sonuc = maske_ham(ham, degisen=degisen)
    assert sonuc["musteri"] == {"ad": None, "tckn_vkn": None, "adres": None}
    assert sonuc["alici"] == {"telefon": None, "email": None, "ad": None}
    assert sonuc["satirlar"][0]["ad"] == "Kahve 250g"
    assert sonuc["komisyon"] == "9.25"
    assert sonuc["siparis_no"] == "MOCK-1"
    assert "musteri.tckn_vkn" in degisen and "alici.telefon" in degisen
    assert ham["musteri"]["ad"] == "Ayşe"


async def test_sorgu_tckn_ve_email_sonucu(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("kvkk")
    tid = await _tenant_id(client, t)
    cari = await _cari(client, t)
    await _onayli_fatura(client, t, cari)
    await _pazaryeri_siparisi(tid, cari, "Ayşe Yılmaz", TCKN)

    r = await client.post(f"{BASE}/kisi/sorgu", json={"tckn": TCKN}, headers=t["headers"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["sorgu_turu"] == "tckn"
    assert body["sorgu_degeri_maske"] == "*******0146"
    assert body["ozet"] == {"cari": 1, "fatura": 1, "irsaliye": 0, "pazaryeri_siparisi": 1}
    assert body["pazaryeri_siparisleri"][0]["ham"]["musteri"]["tckn_vkn"] == TCKN

    r = await client.post(f"{BASE}/kisi/sorgu", json={"email": EMAIL}, headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.json()["ozet"]["cari"] == 1

    assert (await client.post(f"{BASE}/kisi/sorgu", json={}, headers=t["headers"])).status_code == 422
    assert (await client.get(f"{BASE}/kisi", params={"tckn": TCKN}, headers=t["headers"])).status_code in (404, 405)
    assert (await client.post(f"{BASE}/kisi/sorgu", json={"tckn": "123"}, headers=t["headers"])).status_code == 422


async def test_sorgu_baska_firma_verisini_gormez(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("kvkka")
    b = await make_tenant("kvkkb")
    cari_b = await _cari(client, b, unvan="Diger Firma Musterisi")
    await _pazaryeri_siparisi(await _tenant_id(client, b), cari_b, "Diger Firma Musterisi", TCKN)

    r = await client.post(f"{BASE}/kisi/sorgu", json={"tckn": TCKN}, headers=a["headers"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ozet"] == {"cari": 0, "fatura": 0, "irsaliye": 0, "pazaryeri_siparisi": 0}
    assert "Diger Firma" not in r.text


async def test_sorgu_xlsx_ve_json_indir_ve_denetim(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("kvkkx")
    tid = await _tenant_id(client, t)
    await _cari(client, t)

    r = await client.post(f"{BASE}/kisi/indir", json={"tckn": TCKN, "bicim": "json"}, headers=t["headers"])
    assert r.status_code == 200, r.text
    assert "attachment" in r.headers["content-disposition"]
    r = await client.post(f"{BASE}/kisi/indir", json={"tckn": TCKN, "bicim": "xlsx"}, headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.content[:2] == b"PK"

    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, tid)
            olaylar = (
                await s.scalars(select(DenetimKaydi.olay).where(DenetimKaydi.tenant_id == tid))
            ).all()
    assert olaylar.count("kvkk_sorgu") >= 2


async def test_sorgu_yalniz_yonetici(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("kvkky")
    h, _, _ = await _kullanici_olustur(client, t, "muhasebe")
    assert (await client.post(f"{BASE}/kisi/sorgu", json={"tckn": TCKN}, headers=h)).status_code == 403
    assert (await client.post(f"{BASE}/kisi/indir", json={"tckn": TCKN}, headers=h)).status_code == 403


async def test_anonimlestir_yanlis_parola_403_ve_degismez(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("kvkkp")
    cari = await _cari(client, t)
    r = await client.post(f"{BASE}/cari/{cari}/anonimlestir", json={"parola": "yanlis-parola"}, headers=t["headers"])
    assert r.status_code == 403, r.text
    kayit = (await client.get(f"/api/cari/{cari}", headers=t["headers"])).json()
    assert kayit["unvan"] == "Ayşe Yılmaz"
    assert kayit["vergi_no"] == TCKN


async def test_anonimlestir_yalniz_yonetici(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("kvkkm")
    cari = await _cari(client, t)
    h, _, _ = await _kullanici_olustur(client, t, "muhasebe")
    r = await client.post(f"{BASE}/cari/{cari}/anonimlestir", json={"parola": PAROLA}, headers=h)
    assert r.status_code == 403, r.text


async def test_anonimlestir_onayli_fatura_degismez_ve_kisisel_alanlar_silinir(
    client: AsyncClient, make_tenant
) -> None:
    t = await make_tenant("kvkkf")
    tid = await _tenant_id(client, t)
    cari = await _cari(client, t)
    fatura = await _onayli_fatura(client, t, cari)
    sid = await _pazaryeri_siparisi(tid, cari, "Ayşe Yılmaz", TCKN)

    r = await client.post(f"{BASE}/cari/{cari}/anonimlestir", json={"parola": PAROLA}, headers=t["headers"])
    assert r.status_code == 200, r.text
    cevap = r.json()
    assert cevap["etiket"].startswith("Anonim Kişi #")
    assert "cari.vergi_no" in cevap["degisen_alanlar"]
    assert "cari.ad" in cevap["degisen_alanlar"] and "cari.soyad" in cevap["degisen_alanlar"]
    assert "pazaryeri_siparisi.ham.musteri.tckn_vkn" in cevap["degisen_alanlar"]
    assert cevap["etkilenen_siparis_sayisi"] == 1
    assert {k["alan"] for k in cevap["korunan_alanlar"]} >= {"Faturalar (onaylı ve iptal dahil)", "e-Fatura XML dosyaları"}
    assert "geri alınamaz" in cevap["uyari"]

    kayit = (await client.get(f"/api/cari/{cari}", headers=t["headers"])).json()
    assert kayit["unvan"] == cevap["etiket"]
    assert kayit["vergi_no"] is None
    assert kayit["telefon"] is None
    assert kayit["email"] is None
    assert kayit["adres"] is None
    assert kayit["il"] is None

    f_sonra = (await client.get(f"/api/fatura/{fatura['id']}", headers=t["headers"])).json()
    assert f_sonra["no"] == fatura["no"]
    assert f_sonra["durum"] == "onayli"
    assert f_sonra["genel_toplam"] == fatura["genel_toplam"]
    assert f_sonra["cari_id"] == cari

    siparis = await _pazaryeri_ham(sid, tid)
    assert siparis.musteri_tckn_vkn is None
    assert siparis.musteri_adres is None
    assert siparis.musteri_ad == cevap["etiket"]
    assert siparis.ham["musteri"] == {"ad": None, "tckn_vkn": None, "adres": None}
    assert siparis.ham["alici"] == {"telefon": None, "email": None}
    assert siparis.ham["satirlar"][0]["ad"] == "Kahve 250g"

    eski = await client.post(f"{BASE}/kisi/sorgu", json={"tckn": TCKN}, headers=t["headers"])
    assert eski.json()["ozet"]["cari"] == 0


async def test_kvkk_islemleri_kaydi_ve_append_only(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("kvkki")
    tid = await _tenant_id(client, t)
    cari = await _cari(client, t)
    r = await client.post(f"{BASE}/cari/{cari}/anonimlestir", json={"parola": PAROLA}, headers=t["headers"])
    assert r.status_code == 200, r.text

    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, tid)
            olaylar = (await s.scalars(select(DenetimKaydi.olay).where(DenetimKaydi.tenant_id == tid))).all()
    assert "kvkk_anonim" in olaylar

    islemler = (await client.get(f"{BASE}/islemler", headers=t["headers"])).json()
    assert len(islemler) == 1
    assert islemler[0]["cari_id"] == cari
    assert islemler[0]["islem"] == "anonimlestir"
    assert islemler[0]["etiket"] == r.json()["etiket"]

    kayit_id = islemler[0]["id"]
    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, tid)
            with pytest.raises(DBAPIError):
                await s.execute(
                    text("UPDATE kvkk_islemleri SET etiket = 'degistirildi' WHERE id = :id"),
                    {"id": uuid.UUID(kayit_id)},
                )
    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, tid)
            with pytest.raises(DBAPIError):
                await s.execute(text("DELETE FROM kvkk_islemleri WHERE id = :id"), {"id": uuid.UUID(kayit_id)})


async def test_aydinlatma_varsayilan_kaydet_ve_yetki(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("kvkka2")
    r = await client.get(f"{BASE}/aydinlatma", headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.json()["varsayilan"] is True
    assert "hukukçu teyidi gerekir" in r.json()["metin"]

    r = await client.put(f"{BASE}/aydinlatma", json={"metin": "kisa"}, headers=t["headers"])
    assert r.status_code == 422

    yeni = "Firmamız kişisel verilerinizi satış süreçlerinde işlemektedir. Ayrıntı için bize ulaşın."
    r = await client.put(f"{BASE}/aydinlatma", json={"metin": yeni}, headers=t["headers"])
    assert r.status_code == 200, r.text
    r = await client.get(f"{BASE}/aydinlatma", headers=t["headers"])
    assert r.json()["metin"] == yeni
    assert r.json()["varsayilan"] is False

    h, _, _ = await _kullanici_olustur(client, t, "muhasebe")
    assert (await client.put(f"{BASE}/aydinlatma", json={"metin": yeni}, headers=h)).status_code == 403


async def test_envanter_listesi(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("kvkke")
    r = await client.get(f"{BASE}/envanter", headers=t["headers"])
    assert r.status_code == 200, r.text
    assert any(satir["modul"] == "pazaryeri" for satir in r.json())
