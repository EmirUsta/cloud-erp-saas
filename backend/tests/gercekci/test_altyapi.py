from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.domain.kimlik_no import tckn_gecerli_mi, vkn_gecerli_mi
from tests.gercekci.degismezler import assert_tutarli, denetle
from tests.gercekci.surucu import Senaryo
from tests.gercekci.veri import Uretici, ean13_gecerli_mi


async def _owner_sql(tenant_id, sql: str, **params) -> list:
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": str(tenant_id)})
            sonuc = await conn.execute(text(sql), {"t": tenant_id, **params})
            if sonuc.returns_rows:
                return [dict(r._mapping) for r in sonuc]
            return []
    finally:
        await engine.dispose()


async def _kucuk_senaryo(yeni_senaryo) -> Senaryo:
    s = await yeni_senaryo("kucuk", tohum=7)
    bugun = date.today()
    c1 = await s.cari_ekle("musteri", "vkn")
    c2 = await s.cari_ekle("tedarikci", "tckn")
    kasa = await s.kasa_hesap("Ana Kasa")
    u1, u2, u3 = [await s.urun_ekle(u) for u in s.u.elektrik_urunleri(3)]
    await s.stok_giris(u1, "100")
    await s.stok_giris(u2, "50")
    await s.stok_giris(u3, "20")
    f1 = await s.satis_faturasi(
        c1,
        [{"urun": u1, "miktar": "10"}, {"urun": u2, "miktar": "3.5"}],
        tarih=bugun - timedelta(days=20),
    )
    f2 = await s.satis_faturasi(
        c2,
        [{"urun": u3, "miktar": "4", "birim_fiyat": "12.45"}, {"aciklama": "Keşif", "miktar": "1", "birim_fiyat": "1500.00", "kdv_orani": 20}],
        tarih=bugun - timedelta(days=10),
    )
    await s.tahsilat(c1, "100.00", kasa, tarih=bugun - timedelta(days=5))
    f3 = await s.satis_faturasi(c1, [{"urun": u1, "miktar": "1"}], tarih=bugun - timedelta(days=3))
    await s.fatura_iptal(f3)
    return s


async def test_kucuk_senaryo_denetim_bos(yeni_senaryo):
    s = await _kucuk_senaryo(yeni_senaryo)
    assert await denetle(s) == []


async def test_tutarli_senaryo_assert_gecer(yeni_senaryo):
    s = await _kucuk_senaryo(yeni_senaryo)
    await assert_tutarli(s)


async def test_uretilen_kimlik_numaralari_backend_dogrulamasindan_gecer(yeni_senaryo):
    u = Uretici(2024)
    for _ in range(200):
        assert vkn_gecerli_mi(u.vkn())
        assert tckn_gecerli_mi(u.tckn())
    for _ in range(200):
        assert ean13_gecerli_mi(u.ean13())
    s = await yeni_senaryo("kimlik", tohum=11, muhasebe=False)
    for i in range(10):
        vkn_cari = await s.cari_ekle("musteri", "vkn")
        assert vkn_gecerli_mi(vkn_cari["vergi_no"])
        tckn_cari = await s.cari_ekle("tedarikci", "tckn")
        assert tckn_gecerli_mi(tckn_cari["vergi_no"])
        assert tckn_cari["ad"] and tckn_cari["soyad"]
        yok = await s.cari_ekle("musteri", "yok")
        assert yok["vergi_no"] is None


def test_uretici_ayni_tohumda_ayni_veri():
    a, b = Uretici(42), Uretici(42)
    assert [a.cari_bilgisi("musteri", "tckn") for _ in range(5)] == [
        b.cari_bilgisi("musteri", "tckn") for _ in range(5)
    ]
    assert Uretici(1).vkn() != Uretici(2).vkn()


def test_urun_katalogu_gercekci_alanlar():
    u = Uretici(3)
    urunler = u.elektrik_urunleri(10) + u.market_urunleri()
    assert {x["kdv_orani"] for x in urunler} >= {1, 10, 20}
    for x in u.market_urunleri():
        assert ean13_gecerli_mi(x["barkod"])
    fiyatlar = [Decimal(x["satis_fiyati"]) for x in urunler]
    assert any(f % 1 != 0 for f in fiyatlar)


async def test_tek_tarafli_yevmiye_satiri_yakalanir(yeni_senaryo):
    s = await _kucuk_senaryo(yeni_senaryo)
    fis = (await _owner_sql(s.tenant_id, "SELECT id FROM yevmiye_fisleri WHERE tenant_id = :t LIMIT 1"))[0]
    hesap = (
        await _owner_sql(s.tenant_id, "SELECT id FROM muhasebe_hesaplar WHERE tenant_id = :t AND kod = '600'")
    )[0]
    await _owner_sql(
        s.tenant_id,
        "INSERT INTO yevmiye_kalemleri (id, tenant_id, fis_id, sira, hesap_id, borc, alacak, aciklama) "
        "VALUES (gen_random_uuid(), :t, :fis, 99, :hesap, 100, 0, 'bozuk')",
        fis=fis["id"],
        hesap=hesap["id"],
    )
    hatalar = await denetle(s)
    assert any("Yevmiye fişi" in h and "≠" in h for h in hatalar), hatalar
    assert any("Mizan" in h for h in hatalar), hatalar


async def test_cari_hareketi_bozulursa_cari_denetimi_yakalar(yeni_senaryo):
    s = await _kucuk_senaryo(yeni_senaryo)
    await _owner_sql(
        s.tenant_id,
        "UPDATE cari_hareketler SET tutar = tutar + 1 WHERE tenant_id = :t AND kaynak_tip = 'fatura' "
        "AND id = (SELECT id FROM cari_hareketler WHERE tenant_id = :t AND kaynak_tip = 'fatura' LIMIT 1)",
    )
    hatalar = await denetle(s)
    assert any("fatura hareketleri toplamı" in h for h in hatalar), hatalar


async def test_kdv_fatura_sapmasi_beyanda_yakalanir(yeni_senaryo):
    s = await _kucuk_senaryo(yeni_senaryo)
    await _owner_sql(
        s.tenant_id,
        "UPDATE faturalar SET kdv_toplam_tl = kdv_toplam_tl + 5 WHERE tenant_id = :t AND tip = 'satis' "
        "AND durum = 'onayli' AND id = (SELECT id FROM faturalar WHERE tenant_id = :t AND tip = 'satis' "
        "AND durum = 'onayli' LIMIT 1)",
    )
    hatalar = await denetle(s)
    assert any(h.startswith("KDV ") and "satış KDV" in h for h in hatalar), hatalar


async def test_negatif_stok_denetimde_yakalanir(yeni_senaryo):
    s = await _kucuk_senaryo(yeni_senaryo)
    urun = s.urunler[0]
    await _owner_sql(
        s.tenant_id,
        "INSERT INTO stok_hareketleri (id, tenant_id, urun_id, depo_id, miktar, tip, kaynak_tip, aciklama) "
        "SELECT gen_random_uuid(), :t, :urun, d.id, -1000, 'cikis', 'manuel', 'bozuk' "
        "FROM depolar d WHERE d.tenant_id = :t LIMIT 1",
        urun=urun["id"],
    )
    hatalar = await denetle(s)
    assert any("negatif stok" in h and urun["kod"] in h for h in hatalar), hatalar


async def test_manuel_fis_120_hesabinda_yakalanir(yeni_senaryo):
    s = await _kucuk_senaryo(yeni_senaryo)
    r = await s.istek(
        "POST",
        "/api/muhasebe/fisler",
        beklenen=(201,),
        json={
            "tarih": date.today().isoformat(),
            "aciklama": "Manuel düzeltme",
            "kalemler": [
                {"hesap_kod": "120", "borc": "50.00", "alacak": "0"},
                {"hesap_kod": "600", "borc": "0", "alacak": "50.00"},
            ],
        },
    )
    assert r.status_code == 201
    hatalar = await denetle(s)
    assert any(h.startswith("120 hesabı bakiyesi") for h in hatalar), hatalar
    assert not any("Yevmiye fişi" in h for h in hatalar), hatalar


async def test_tevkifat_doviz_stopaj_senaryosu_tutarli(yeni_senaryo):
    s = await yeni_senaryo("tdst", tohum=21)
    bugun = date.today()
    c = await s.cari_ekle("musteri", "vkn")
    t = await s.cari_ekle("tedarikci", "tckn")
    kasa = await s.kasa_hesap("Ana Kasa")
    banka = await s.kasa_hesap("Garanti", tip="banka", iban="TR330006100519786457841326")
    usd = await s.kasa_hesap("USD Kasa", para_birimi="USD")
    u1 = await s.urun_ekle(s.u.elektrik_urunleri(1)[0])
    await s.stok_giris(u1, "200")
    await s.satis_faturasi(
        c,
        [{"urun": u1, "miktar": "10"}, {"aciklama": "Hizmet", "miktar": "2", "birim_fiyat": "100", "kdv_orani": 20}],
        tevkifat={"kodu": "601", "pay": 3, "payda": 10},
        tarih=bugun - timedelta(days=40),
    )
    await s.satis_faturasi(
        c,
        [{"aciklama": "USD hizmet", "miktar": "1", "birim_fiyat": "100", "kdv_orani": 20}],
        doviz={"para_birimi": "USD", "kur": "32.15"},
        tarih=bugun - timedelta(days=35),
    )
    await s.alis_faturasi(t, [{"aciklama": "Kira", "miktar": "1", "birim_fiyat": "1000", "kdv_orani": 20, "stopaj_turu": "kira"}], tarih=bugun - timedelta(days=30))
    await s.alis_faturasi(t, [{"urun": u1, "miktar": "5"}], tarih=bugun - timedelta(days=28))
    await s.tahsilat(c, "250.00", banka, tarih=bugun - timedelta(days=20))
    await s.odeme(t, "300.00", kasa, tarih=bugun - timedelta(days=15))
    await s.tahsilat(c, "10.50", kasa, tarih=bugun - timedelta(days=2))
    await s.cek_al(c, "1500.00", bugun + timedelta(days=60), "CK-1001")
    await assert_tutarli(s)


async def test_satis_stoktan_fazla_reddedilmeli_regresyon(yeni_senaryo):
    s = await yeni_senaryo("stokregr", tohum=31)
    c = await s.cari_ekle("musteri", "vkn")
    u = await s.urun_ekle(s.u.elektrik_urunleri(1)[0])
    taslak = (
        await s.istek(
            "POST",
            "/api/fatura",
            beklenen=(201,),
            json={
                "tip": "satis",
                "cari_id": c["id"],
                "satirlar": [{"urun_id": u["id"], "miktar": "5", "birim_fiyat": "10"}],
            },
        )
    ).json()
    r = await s.client.post(f"/api/fatura/{taslak['id']}/onayla", headers=s.headers)
    assert r.status_code in (409, 422), r.text
