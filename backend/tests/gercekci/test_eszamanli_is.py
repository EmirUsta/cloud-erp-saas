from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import get_sessionmaker, set_tenant
from app.core.kuyruk import ISLEYICILER, bir_tur_calistir, is_ekle
from tests.conftest import cerez_degeri, yenileme_basliklari
from tests.gercekci.degismezler import Veritabani, denetle
from tests.gercekci.surucu import Senaryo

URUN_ADLARI = (
    "Tam Buğday Ekmek 400 g",
    "Ayran 1 L",
    "Sütlü Çikolata 65 g",
    "Çamaşır Deterjanı 3 kg",
    "Çay Süzme Poşet 100'lü",
    "Zeytinyağı 1 L",
    "Kuru Fasulye 1 kg",
    "Toz Şeker 2 kg",
    "Ülker Gofret 35 g",
    "Kâğıt Havlu 6'lı",
)
BASARILI = (200, 201)
KUYRUK_TIPI = "esz_gercekci_is"
KILIT_TARIHI = "2026-06-30"
GECMIS_TARIH = date(2026, 3, 10)
YENILEME_YARISI = {"detail": "Oturum yenileniyor, tekrar deneyin", "kod": "yenileme_yarisi"}


@asynccontextmanager
async def _istemciler(client: AsyncClient, adet: int) -> AsyncIterator[list[AsyncClient]]:
    uygulama = client._transport.app
    liste = [AsyncClient(transport=ASGITransport(app=uygulama), base_url="http://test") for _ in range(adet)]
    try:
        yield liste
    finally:
        for istemci in liste:
            await istemci.aclose()


async def _urun(s: Senaryo, kod: str, kdv: int) -> dict:
    alis = s.u.kuruslu_tutar("2.00", "40.00")
    satis = alis + s.u.kuruslu_tutar("0.50", "15.00")
    return await s.urun_ekle(
        {
            "kod": kod,
            "ad": s.u.r.choice(URUN_ADLARI),
            "birim": "adet",
            "kdv_orani": kdv,
            "alis_fiyati": str(alis),
            "satis_fiyati": str(satis),
        }
    )


def _satir(urun: dict, miktar: str, fiyat_alani: str = "satis_fiyati") -> dict:
    return {
        "urun_id": urun["id"],
        "birim": "adet",
        "miktar": miktar,
        "birim_fiyat": urun[fiyat_alani],
        "kdv_orani": urun["kdv_orani"],
    }


async def _taslak(s: Senaryo, tip: str, cari: dict, satirlar: list[dict], tarih: date | None = None) -> str:
    bugun = tarih or date.today()
    govde = {
        "tip": tip,
        "cari_id": cari["id"],
        "tarih": bugun.isoformat(),
        "vade_tarihi": (bugun + timedelta(days=30)).isoformat(),
        "satirlar": satirlar,
    }
    return (await s.istek("POST", "/api/fatura", beklenen=(201,), json=govde)).json()["id"]


async def _irsaliye(s: Senaryo, cari: dict, urun: dict, miktar: str) -> str:
    govde = {
        "tip": "satis",
        "cari_id": cari["id"],
        "satirlar": [
            {"urun_id": urun["id"], "miktar": miktar, "birim": "adet", "birim_fiyat": urun["satis_fiyati"]}
        ],
    }
    return (await s.istek("POST", "/api/irsaliye", beklenen=(201,), json=govde)).json()["id"]


async def _varsayilan_depo(s: Senaryo) -> str:
    depolar = await s.get("/api/stok/depolar")
    return next(d["id"] for d in depolar if d["varsayilan"])


def _fis_govdesi(s: Senaryo, urun: dict, depo: str, nakit: str) -> dict:
    return {
        "istemci_id": str(uuid.UUID(int=s.u.r.getrandbits(128), version=4)),
        "depo_id": depo,
        "satirlar": [{"urun_id": urun["id"], "miktar": "1"}],
        "odeme": {"nakit": nakit, "kart": "0"},
    }


async def _stok(s: Senaryo, urun: dict) -> Decimal:
    return Decimal((await s.get(f"/api/stok/{urun['id']}/bakiye"))["bakiye"])


async def _cari_bakiye(s: Senaryo, cari: dict) -> Decimal:
    return Decimal((await s.get(f"/api/cari-hareket/bakiye/{cari['id']}"))["bakiye"])


async def _is_ekle(tid: uuid.UUID, n: int) -> None:
    async with get_sessionmaker()() as session:
        async with session.begin():
            await set_tenant(session, tid)
            await is_ekle(session, KUYRUK_TIPI, {"n": n}, tenant_id=tid)


async def _kuyrugu_bosalt() -> None:
    while await bir_tur_calistir(limit=100):
        pass


async def _davetli_headers(s: Senaryo, rol: str) -> dict:
    email = f"ortak-{uuid.uuid4().hex[:10]}@example.com"
    davet = (await s.istek("POST", "/api/kullanicilar/davet", beklenen=(201,), json={"email": email, "rol": rol})).json()
    kabul = await s.client.post(
        "/api/auth/davet-kabul",
        json={"kod": davet["kod"], "ad": "Ortak Kullanıcı", "parola": "supersecret1"},
    )
    assert kabul.status_code == 201, kabul.text
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text("UPDATE users SET email_verified_at = now() WHERE email = :e"), {"e": email.lower()}
            )
    finally:
        await engine.dispose()
    giris = await s.client.post(
        "/api/auth/login",
        json={"tenant_slug": s.tenant["slug"], "email": email, "password": "supersecret1"},
    )
    assert giris.status_code == 200, giris.text
    return {"Authorization": f"Bearer {giris.json()['access_token']}"}


async def test_son_bir_adet_stokta_fatura_perakende_irsaliye_yalniz_biri_gecer(yeni_senaryo) -> None:
    tohum = 101
    s = await yeni_senaryo("esz-son-stok", tohum=tohum)
    cari = await s.cari_ekle("musteri", "vkn")
    await s.kasa_hesap("Ana Kasa")
    urun = await _urun(s, "SON-1", 20)
    await s.stok_giris(urun, "1")
    depo = await _varsayilan_depo(s)
    fatura = await _taslak(s, "satis", cari, [_satir(urun, "1")])
    irsaliye = await _irsaliye(s, cari, urun, "1")

    async with _istemciler(s.client, 3) as (c1, c2, c3):
        sonuc = await asyncio.gather(
            c1.post(f"/api/fatura/{fatura}/onayla", headers=s.headers),
            c2.post("/api/perakende/fis", json=_fis_govdesi(s, urun, depo, urun["satis_fiyati"]), headers=s.headers),
            c3.post(f"/api/irsaliye/{irsaliye}/onayla", headers=s.headers),
        )

    kodlar = [r.status_code for r in sonuc]
    assert sum(1 for k in kodlar if k in BASARILI) == 1 and set(kodlar) - set(BASARILI) == {409}, (
        f"tohum={tohum} kodlar={kodlar} govdeler={[r.text for r in sonuc]}"
    )
    assert await _stok(s, urun) == Decimal("0"), f"tohum={tohum}: son stok sıfır olmalı"
    hatalar = await denetle(s)
    assert hatalar == [], f"tohum={tohum}: {hatalar}"


async def test_ayni_teklif_iki_kullanicidan_ayni_anda_faturalanir_tek_fatura(yeni_senaryo) -> None:
    tohum = 202
    s = await yeni_senaryo("esz-teklif", tohum=tohum)
    await s.istek(
        "PUT",
        "/api/efatura/firma-profili",
        json={
            "unvan": "Güneş Market Ltd. Şti.",
            "vkn": s.u.vkn(),
            "vergi_dairesi": "Kadıköy",
            "adres": "Bağdat Caddesi No: 12",
            "il": "İstanbul",
            "ilce": "Kadıköy",
            "posta_kodu": "34700",
            "email": "muhasebe@gunesmarket.example.com",
        },
    )
    cari = await s.cari_ekle("musteri", "vkn")
    ortak_headers = await _davetli_headers(s, "satis")
    teklif = (
        await s.istek(
            "POST",
            "/api/teklif",
            beklenen=(201,),
            json={
                "cari_id": cari["id"],
                "satirlar": [
                    {"aciklama": "Kurulum hizmeti", "miktar": "2", "birim_fiyat": "750.50", "kdv_orani": 20},
                    {"aciklama": "Malzeme", "miktar": "3", "birim_fiyat": "49.90", "kdv_orani": 10},
                ],
            },
        )
    ).json()
    for adim in ("gonder", "kabul"):
        await s.istek("POST", f"/api/teklif/{teklif['id']}/{adim}")

    async with _istemciler(s.client, 2) as (c1, c2):
        sonuc = await asyncio.gather(
            c1.post(f"/api/teklif/{teklif['id']}/faturala", headers=s.headers),
            c2.post(f"/api/teklif/{teklif['id']}/faturala", headers=ortak_headers),
        )

    kodlar = sorted(r.status_code for r in sonuc)
    assert kodlar == [200, 409], f"tohum={tohum} kodlar={kodlar} govdeler={[r.text for r in sonuc]}"
    faturalar = await s.get("/api/fatura", cari_id=cari["id"])
    assert len(faturalar) == 1, f"tohum={tohum}: {len(faturalar)} fatura oluştu"
    son = await s.get(f"/api/teklif/{teklif['id']}")
    assert son["fatura_id"] == faturalar[0]["id"], f"tohum={tohum}"
    hatalar = await denetle(s)
    assert hatalar == [], f"tohum={tohum}: {hatalar}"


async def test_tahsilat_formu_cift_gonderim_istemci_id_ile_tek_kayit_uretir(yeni_senaryo) -> None:
    tohum = 303
    s = await yeni_senaryo("esz-cift-tahsilat", tohum=tohum)
    cari = await s.cari_ekle("musteri", "vkn")
    kasa = await s.kasa_hesap("Ana Kasa")
    urun = await _urun(s, "TH-1", 20)
    await s.stok_giris(urun, "50")
    fatura = await s.satis_faturasi(cari, [{"urun": urun, "miktar": "5"}])
    toplam = Decimal(str(fatura["genel_toplam_tl"]))

    govde = {
        "hesap_id": kasa["id"],
        "cari_id": cari["id"],
        "tutar": "100.00",
        "aciklama": "Kasa tahsilatı",
        "istemci_id": str(uuid.UUID(int=s.u.r.getrandbits(128), version=4)),
    }
    async with _istemciler(s.client, 2) as (c1, c2):
        sonuc = await asyncio.gather(
            c1.post("/api/kasa/tahsilat", json=govde, headers=s.headers),
            c2.post("/api/kasa/tahsilat", json=govde, headers=s.headers),
        )

    kodlar = sorted(r.status_code for r in sonuc)
    assert kodlar == [200, 201], f"tohum={tohum} kodlar={kodlar} govdeler={[r.text for r in sonuc]}"
    hareketler = await s.get("/api/kasa/hareketler", hesap_id=kasa["id"])
    assert len(hareketler) == 1, f"tohum={tohum}: {len(hareketler)} tahsilat hareketi"
    assert await _cari_bakiye(s, cari) == toplam - Decimal("100.00"), f"tohum={tohum}"
    hatalar = await denetle(s)
    assert hatalar == [], f"tohum={tohum}: {hatalar}"


async def test_yirmi_eszamanli_onay_iki_seri_numarasi_bosluksuz_ardisik(yeni_senaryo) -> None:
    tohum = 404
    s = await yeni_senaryo("esz-numara", tohum=tohum)
    musteri = await s.cari_ekle("musteri", "vkn")
    tedarikci = await s.cari_ekle("tedarikci", "tckn")
    stoklu = await _urun(s, "NO-1", 10)
    bos = await _urun(s, "NO-2", 1)
    await s.stok_giris(stoklu, "500")

    satis_ids = [await _taslak(s, "satis", musteri, [_satir(stoklu, "1")]) for _ in range(14)]
    satis_ids.append(await _taslak(s, "satis", musteri, [_satir(bos, "1")]))
    alis_ids = [await _taslak(s, "alis", tedarikci, [_satir(stoklu, "2", "alis_fiyati")]) for _ in range(5)]
    hedefler = satis_ids + alis_ids

    async with _istemciler(s.client, len(hedefler)) as istemciler:
        sonuc = await asyncio.gather(
            *(
                istemci.post(f"/api/fatura/{fid}/onayla", headers=s.headers)
                for istemci, fid in zip(istemciler, hedefler, strict=True)
            )
        )

    satis_sonuc, alis_sonuc = sonuc[:15], sonuc[15:]
    assert [r.status_code for r in satis_sonuc[:14]] == [200] * 14, f"tohum={tohum}: {[r.text for r in satis_sonuc]}"
    assert satis_sonuc[14].status_code == 409, f"tohum={tohum}: {satis_sonuc[14].text}"
    assert [r.status_code for r in alis_sonuc] == [200] * 5, f"tohum={tohum}: {[r.text for r in alis_sonuc]}"

    satis_nolar = [r.json()["no"] for r in satis_sonuc[:14]]
    assert all(no.startswith("SAT") for no in satis_nolar), f"tohum={tohum}: {satis_nolar}"
    assert sorted(int(no[-9:]) for no in satis_nolar) == list(range(1, 15)), f"tohum={tohum}: {satis_nolar}"
    alis_nolar = [r.json()["no"] for r in alis_sonuc]
    assert sorted(int(no[-9:]) for no in alis_nolar) == list(range(1, 6)), f"tohum={tohum}: {alis_nolar}"

    hatalar = await denetle(s)
    assert hatalar == [], f"tohum={tohum}: {hatalar}"


async def test_fatura_iptali_ve_tahsilat_ayni_anda_cari_bakiyesi_tutarli(yeni_senaryo) -> None:
    tohum = 505
    s = await yeni_senaryo("esz-iptal-tahsilat", tohum=tohum)
    cari = await s.cari_ekle("musteri", "vkn")
    kasa = await s.kasa_hesap("Ana Kasa")
    urun = await _urun(s, "IP-1", 10)
    await s.stok_giris(urun, "100")
    fatura = await s.satis_faturasi(cari, [{"urun": urun, "miktar": "12"}])

    async with _istemciler(s.client, 2) as (c1, c2):
        iptal, tahsilat = await asyncio.gather(
            c1.post(f"/api/fatura/{fatura['id']}/iptal", headers=s.headers),
            c2.post(
                "/api/kasa/tahsilat",
                json={"hesap_id": kasa["id"], "cari_id": cari["id"], "tutar": "300.00"},
                headers=s.headers,
            ),
        )

    assert iptal.status_code == 200, f"tohum={tohum}: iptal {iptal.status_code} {iptal.text}"
    assert tahsilat.status_code == 201, f"tohum={tohum}: tahsilat {tahsilat.status_code} {tahsilat.text}"
    assert await _cari_bakiye(s, cari) == Decimal("-300.00"), f"tohum={tohum}: cari bakiyesi"
    hatalar = await denetle(s)
    assert hatalar == [], f"tohum={tohum}: {hatalar}"


async def test_iki_worker_turu_ve_yeni_is_ekleme_her_isi_tam_bir_kez_isler(yeni_senaryo, monkeypatch) -> None:
    tohum = 606
    s = await yeni_senaryo("esz-kuyruk", tohum=tohum)
    await _kuyrugu_bosalt()
    islenen: list[int] = []

    async def isleyici(veri: dict[str, Any], session: Any) -> None:
        await asyncio.sleep(0.01)
        islenen.append(veri["n"])

    monkeypatch.setitem(ISLEYICILER, KUYRUK_TIPI, isleyici)
    for n in range(10):
        await _is_ekle(s.tenant_id, n)

    await asyncio.gather(
        bir_tur_calistir(limit=3),
        bir_tur_calistir(limit=3),
        *(_is_ekle(s.tenant_id, n) for n in range(10, 20)),
    )
    while await bir_tur_calistir(limit=5):
        pass

    assert sorted(islenen) == list(range(20)), f"tohum={tohum}: işlenen {sorted(islenen)}"
    async with Veritabani(s.tenant_id) as db:
        durumlar = await db.sorgu(
            "SELECT durum, COUNT(*) AS adet FROM isler WHERE tenant_id = :t AND tip = :tip GROUP BY durum",
            tip=KUYRUK_TIPI,
        )
    assert durumlar == [{"durum": "tamam", "adet": 20}], f"tohum={tohum}: {durumlar}"
    hatalar = await denetle(s)
    assert hatalar == [], f"tohum={tohum}: {hatalar}"


async def test_donem_kilidi_eszamanli_onayda_kilit_sonrasi_fis_dusmez(yeni_senaryo) -> None:
    tohum = 707
    s = await yeni_senaryo("esz-kilit", tohum=tohum)
    tedarikci = await s.cari_ekle("tedarikci", "vkn")
    urun = await _urun(s, "KLT-1", 20)

    for tur in range(1, 6):
        await s.istek("PUT", "/api/muhasebe/kilit", json={"tarih": None})
        hedef = await _taslak(s, "alis", tedarikci, [_satir(urun, "1", "alis_fiyati")], GECMIS_TARIH)

        async with _istemciler(s.client, 2) as (c1, c2):
            kilit_yaniti, onay_yaniti = await asyncio.gather(
                c1.put("/api/muhasebe/kilit", json={"tarih": KILIT_TARIHI}, headers=s.headers),
                c2.post(f"/api/fatura/{hedef}/onayla", headers=s.headers),
            )

        assert kilit_yaniti.status_code == 200, f"tohum={tohum} tur={tur}: {kilit_yaniti.text}"
        assert onay_yaniti.status_code in (200, 409), f"tohum={tohum} tur={tur}: {onay_yaniti.text}"

        sonra = await _taslak(s, "alis", tedarikci, [_satir(urun, "1", "alis_fiyati")], GECMIS_TARIH)
        kilitli_onay = await s.client.post(f"/api/fatura/{sonra}/onayla", headers=s.headers)
        assert kilitli_onay.status_code == 409, f"tohum={tohum} tur={tur}: kilit sonrası onay {kilitli_onay.status_code}"
        taslak = await s.get(f"/api/fatura/{sonra}")
        assert taslak["durum"] == "taslak" and taslak["no"] is None, f"tohum={tohum} tur={tur}: {taslak}"

        if onay_yaniti.status_code == 409:
            kaydedilen = await s.get(f"/api/fatura/{hedef}")
            assert kaydedilen["durum"] == "taslak" and kaydedilen["no"] is None, f"tohum={tohum} tur={tur}"

    hatalar = await denetle(s)
    assert hatalar == [], f"tohum={tohum}: {hatalar}"


async def test_iki_sekme_ayni_anda_yenileme_biri_200_biri_409_oturum_korunur(yeni_senaryo) -> None:
    s = await yeni_senaryo("esz-sekme", tohum=808)
    t = s.tenant
    client = s.client

    async with _istemciler(client, 2) as (c1, c2):
        sonuc = await asyncio.gather(
            c1.post("/api/auth/refresh", headers=yenileme_basliklari(t)),
            c2.post("/api/auth/refresh", headers=yenileme_basliklari(t)),
        )

    kodlar = sorted(r.status_code for r in sonuc)
    assert kodlar == [200, 409], f"kodlar={kodlar} govdeler={[r.text for r in sonuc]}"
    yaris = next(r for r in sonuc if r.status_code == 409)
    assert yaris.json() == YENILEME_YARISI, yaris.text
    kazanan = next(r for r in sonuc if r.status_code == 200)

    me = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {kazanan.json()['access_token']}"})
    assert me.status_code == 200, me.text
    assert me.json()["email"] == t["email"], me.text

    yeni_refresh = cerez_degeri(kazanan, "erp_refresh")
    yeni_csrf = cerez_degeri(kazanan, "erp_csrf")
    devam = await client.post("/api/auth/refresh", headers=yenileme_basliklari(t, refresh=yeni_refresh, csrf=yeni_csrf))
    assert devam.status_code == 200, f"oturum ailesi bozuldu: {devam.text}"
    hatalar = await denetle(s)
    assert hatalar == [], f"tohum=808: {hatalar}"
