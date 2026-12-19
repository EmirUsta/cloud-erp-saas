from __future__ import annotations

import asyncio
import csv
import io
import json
import time
import uuid
import zipfile
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import httpx
import pytest
from openpyxl import Workbook
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.db import get_sessionmaker, set_tenant
from app.modules.abonelik import service as abonelik_service
from app.modules.hesap.iptal import IPTAL_MESAJI
from app.modules.kvkk.service import ANONIM_CARI_ALANLARI
from tests.gercekci.degismezler import assert_tutarli
from tests.gercekci.surucu import Senaryo
from tests.gercekci.veri import Uretici, vkn_gecerli_mi

TZ = timezone(timedelta(hours=3))
EYLUL_KILIDI = "2026-09-30"

SAYIM_SQL = """
SELECT
  (SELECT COUNT(*) FROM faturalar WHERE tenant_id = :t) AS faturalar,
  (SELECT COUNT(*) FROM faturalar WHERE tenant_id = :t AND durum = 'onayli') AS onayli,
  (SELECT COUNT(*) FROM faturalar WHERE tenant_id = :t AND durum = 'iptal') AS iptal,
  (SELECT COALESCE(SUM(genel_toplam_tl), 0) FROM faturalar WHERE tenant_id = :t AND durum = 'onayli') AS onayli_toplam,
  (SELECT COUNT(*) FROM cariler WHERE tenant_id = :t) AS cariler,
  (SELECT COUNT(*) FROM cari_hareketler WHERE tenant_id = :t) AS cari_hareketler,
  (SELECT COUNT(*) FROM kasa_hareketler WHERE tenant_id = :t) AS kasa_hareketler,
  (SELECT COUNT(*) FROM stok_hareketleri WHERE tenant_id = :t) AS stok_hareketleri,
  (SELECT COUNT(*) FROM yevmiye_fisleri WHERE tenant_id = :t) AS yevmiye_fisleri,
  (SELECT COUNT(*) FROM perakende_fisler WHERE tenant_id = :t) AS perakende_fisler,
  (SELECT COUNT(*) FROM teklifler WHERE tenant_id = :t) AS teklifler,
  (SELECT COUNT(*) FROM efatura_gonderimleri WHERE tenant_id = :t) AS efatura_gonderimleri
"""

ABONELIK_UCRETSIZ = (
    "UPDATE abonelikler SET plan = 'ucretsiz', durum = 'aktif', donem_bitis = now() + interval '30 days', "
    "deneme_bitis = NULL, bekleyen_plan = NULL, odeme_gecikme_baslangic = NULL WHERE tenant_id = :t"
)
ABONELIK_GECIKMELI = (
    "UPDATE abonelikler SET plan = :plan, durum = 'odeme_bekliyor', "
    "donem_bitis = now() - make_interval(days => :g), odeme_gecikme_baslangic = now() - make_interval(days => :g), "
    "bekleyen_plan = NULL, deneme_bitis = NULL WHERE tenant_id = :t"
)


async def _sql(tenant_id: uuid.UUID, sql: str, **params) -> list[dict]:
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


async def _sayim(tenant_id: uuid.UUID) -> dict:
    return (await _sql(tenant_id, SAYIM_SQL))[0]


async def _tutarli(s: Senaryo, tohum: int) -> None:
    try:
        await assert_tutarli(s)
    except AssertionError as hata:
        raise AssertionError(f"[tohum={tohum}] {hata}") from None


def _durum(r: httpx.Response, kodlar: tuple[int, ...], tohum: int, adim: str) -> None:
    assert r.status_code in kodlar, f"[tohum={tohum}] {adim}: beklenen {kodlar}, gelen {r.status_code}: {r.text[:300]}"


def _detay(r: httpx.Response) -> str:
    try:
        return str(r.json().get("detail", ""))
    except ValueError:
        return r.text


async def _ham(s: Senaryo, metod: str, url: str, **kw) -> httpx.Response:
    return await s.client.request(metod, url, headers=s.headers, **kw)


async def _kilit(s: Senaryo, tarih: str | None) -> httpx.Response:
    return await _ham(s, "PUT", "/api/muhasebe/kilit", json={"tarih": tarih})


async def _taslak(s: Senaryo, cari: dict, satirlar: list[dict], tarih: date, tevkifat: dict | None = None) -> dict:
    govde = {
        "tip": "satis",
        "cari_id": cari["id"],
        "tarih": tarih.isoformat(),
        "vade_tarihi": (tarih + timedelta(days=30)).isoformat(),
        "satirlar": [s._satir(sat, "satis", tevkifat) for sat in satirlar],
    }
    return (await s.istek("POST", "/api/fatura", beklenen=(201,), json=govde)).json()


def _manuel_fis(tarih: str, tutar: str = "1500.00") -> dict:
    return {
        "tarih": tarih,
        "aciklama": "Kira tahakkuku",
        "kalemler": [
            {"hesap_kod": "770", "borc": tutar, "alacak": "0"},
            {"hesap_kod": "100", "borc": "0", "alacak": tutar},
        ],
    }


def _tahsilat_govdesi(hesap: dict, cari: dict, tutar: str, tarih: str) -> dict:
    return {"hesap_id": hesap["id"], "cari_id": cari["id"], "tutar": tutar, "tarih": tarih}


async def _kapanis_kurulum(yeni_senaryo, tohum: int):
    s = await yeni_senaryo("kapanis", tohum=tohum)
    musteri = await s.cari_ekle("musteri", "vkn")
    kasa = await s.kasa_hesap("Ana Kasa")
    urunler = [await s.urun_ekle(u) for u in s.u.elektrik_urunleri(2)]
    for urun in urunler:
        await s.stok_giris(urun, "300")
    await s.satis_faturasi(
        musteri,
        [
            {"urun": urunler[0], "miktar": "7"},
            {"aciklama": "Tesisat işçiliği", "miktar": "3", "birim_fiyat": "450.00", "kdv_orani": 20},
            {"aciklama": "Gıda kalemi", "miktar": "12", "birim_fiyat": "8.25", "kdv_orani": 1},
            {"aciklama": "Yapı malzemesi", "miktar": "4", "birim_fiyat": "129.00", "kdv_orani": 10},
            s.u.yuvarlama_siniri_satiri(),
        ],
        tarih=date(2026, 9, 14),
    )
    await s.tahsilat(musteri, "250.00", kasa, tarih=date(2026, 9, 20))
    manuel = (await s.istek("POST", "/api/muhasebe/fisler", json=_manuel_fis("2026-09-10"))).json()
    return s, musteri, kasa, urunler, manuel


async def test_kilitli_eylulde_fatura_tahsilat_fis_ve_ters_fis_reddedilir(yeni_senaryo):
    tohum = 1101
    s, musteri, kasa, urunler, manuel = await _kapanis_kurulum(yeni_senaryo, tohum)
    _durum(await _kilit(s, EYLUL_KILIDI), (200,), tohum, "kilit ayarla")
    taslak = await _taslak(s, musteri, [{"urun": urunler[1], "miktar": "2"}], date(2026, 9, 25))
    onceki = await _sayim(s.tenant_id)

    r = await _ham(s, "POST", f"/api/fatura/{taslak['id']}/onayla")
    _durum(r, (409,), tohum, "Eylül faturası onayı")
    assert "Dönem kilitli" in _detay(r), f"[tohum={tohum}] onay mesajı: {_detay(r)}"

    r = await _ham(s, "POST", "/api/kasa/tahsilat", json=_tahsilat_govdesi(kasa, musteri, "100.00", "2026-09-25T12:00:00+03:00"))
    _durum(r, (409,), tohum, "Eylül tahsilatı")
    assert "Dönem kilitli" in _detay(r), f"[tohum={tohum}] tahsilat mesajı: {_detay(r)}"

    r = await _ham(s, "POST", "/api/muhasebe/fisler", json=_manuel_fis("2026-09-25"))
    _durum(r, (409,), tohum, "Eylül manuel fişi")
    assert "Dönem kilitli" in _detay(r), f"[tohum={tohum}] fiş mesajı: {_detay(r)}"

    r = await _ham(s, "POST", f"/api/muhasebe/fisler/{manuel['id']}/ters", json={"tarih": "2026-09-25"})
    _durum(r, (409,), tohum, "Eylül tarihli ters fiş")

    sonra = await _sayim(s.tenant_id)
    assert sonra == onceki, f"[tohum={tohum}] reddedilen işlemler veriyi değiştirdi: önce {onceki}, sonra {sonra}"
    fatura = await s.get(f"/api/fatura/{taslak['id']}")
    assert fatura["durum"] == "taslak", f"[tohum={tohum}] taslak durumu değişti: {fatura['durum']}"
    await _tutarli(s, tohum)


async def test_kilit_tarihi_sinirinda_30_eylul_reddedilir_1_ekim_acik(yeni_senaryo):
    tohum = 1102
    s, musteri, kasa, urunler, _ = await _kapanis_kurulum(yeni_senaryo, tohum)
    _durum(await _kilit(s, EYLUL_KILIDI), (200,), tohum, "kilit ayarla")
    sinir = await _taslak(s, musteri, [{"urun": urunler[0], "miktar": "1"}], date(2026, 9, 30))
    r = await _ham(s, "POST", f"/api/fatura/{sinir['id']}/onayla")
    _durum(r, (409,), tohum, "30 Eylül (kilit tarihi dahil) onayı")
    ilk_ekim = await _taslak(s, musteri, [{"urun": urunler[0], "miktar": "1"}], date(2026, 10, 1))
    r = await _ham(s, "POST", f"/api/fatura/{ilk_ekim['id']}/onayla")
    _durum(r, (200,), tohum, "1 Ekim onayı")
    await _tutarli(s, tohum)


async def test_kilit_varken_ekim_islemleri_calisir(yeni_senaryo):
    tohum = 1103
    s, musteri, kasa, urunler, _ = await _kapanis_kurulum(yeni_senaryo, tohum)
    _durum(await _kilit(s, EYLUL_KILIDI), (200,), tohum, "kilit ayarla")
    f = await s.satis_faturasi(
        musteri,
        [{"urun": urunler[0], "miktar": "2"}, {"aciklama": "Keşif", "miktar": "1", "birim_fiyat": "1500.00", "kdv_orani": 20}],
        tarih=date(2026, 10, 5),
    )
    assert f["durum"] == "onayli", f"[tohum={tohum}] Ekim faturası durumu: {f['durum']}"
    await s.tahsilat(musteri, "100.00", kasa, tarih=date(2026, 10, 6))
    r = await _ham(s, "POST", "/api/muhasebe/fisler", json=_manuel_fis("2026-10-07", "320.00"))
    _durum(r, (201,), tohum, "Ekim manuel fişi")
    await _tutarli(s, tohum)


async def test_kilit_acilinca_eylul_yeniden_islenir(yeni_senaryo):
    tohum = 1104
    s, musteri, kasa, urunler, _ = await _kapanis_kurulum(yeni_senaryo, tohum)
    _durum(await _kilit(s, EYLUL_KILIDI), (200,), tohum, "kilit ayarla")
    taslak = await _taslak(s, musteri, [{"urun": urunler[1], "miktar": "2"}], date(2026, 9, 27))
    _durum(await _ham(s, "POST", f"/api/fatura/{taslak['id']}/onayla"), (409,), tohum, "kilitli Eylül onayı")
    _durum(await _kilit(s, None), (200,), tohum, "kilidi kaldır")
    _durum(await _ham(s, "POST", f"/api/fatura/{taslak['id']}/onayla"), (200,), tohum, "kilit açıldıktan sonra Eylül onayı")
    _durum(
        await _ham(s, "POST", "/api/kasa/tahsilat", json=_tahsilat_govdesi(kasa, musteri, "75.00", "2026-09-27T12:00:00+03:00")),
        (201,),
        tohum,
        "kilit açıldıktan sonra Eylül tahsilatı",
    )
    _durum(await _ham(s, "POST", "/api/muhasebe/fisler", json=_manuel_fis("2026-09-28")), (201,), tohum, "kilit açıldıktan sonra Eylül fişi")
    await _tutarli(s, tohum)


async def test_perakende_iade_kilit_gununde_reddedilir_kilit_acilinca_calisir(yeni_senaryo):
    tohum = 1105
    s = await yeni_senaryo("perakende", tohum=tohum)
    await s.kasa_hesap("Ana Kasa")
    urun = await s.urun_ekle(s.u.market_urunleri()[0])
    await s.stok_giris(urun, "50")
    depo = (await _sql(s.tenant_id, "SELECT id FROM depolar WHERE tenant_id = :t ORDER BY id LIMIT 1"))[0]["id"]
    bugun = datetime.now(TZ).date()
    fis = await _ham(
        s,
        "POST",
        "/api/perakende/fis",
        json={
            "istemci_id": str(uuid.uuid4()),
            "depo_id": str(depo),
            "satirlar": [{"urun_id": str(urun["id"]), "miktar": "2"}],
            "odeme": {"nakit": "1000.00"},
        },
    )
    _durum(fis, (201,), tohum, "perakende satış fişi")
    fis_id = fis.json()["id"]
    _durum(await _kilit(s, bugun.isoformat()), (200,), tohum, "bugünü kilitle")
    _durum(await _ham(s, "POST", f"/api/perakende/fis/{fis_id}/iade"), (409,), tohum, "kilitli günde iade")
    _durum(await _kilit(s, (bugun - timedelta(days=1)).isoformat()), (200,), tohum, "kilidi düşür")
    _durum(await _ham(s, "POST", f"/api/perakende/fis/{fis_id}/iade"), (201,), tohum, "kilit açıldıktan sonra iade")
    await _tutarli(s, tohum)


async def test_kilitli_eylul_faturasi_iptali_reddedilir(yeni_senaryo):
    tohum = 1106
    s, musteri, kasa, urunler, _ = await _kapanis_kurulum(yeni_senaryo, tohum)
    fatura = s.faturalar[0]
    _durum(await _kilit(s, EYLUL_KILIDI), (200,), tohum, "kilit ayarla")
    r = await _ham(s, "POST", f"/api/fatura/{fatura['id']}/iptal")
    _durum(r, (409,), tohum, "kilitli Eylül faturasının iptali")
    assert (await s.get(f"/api/fatura/{fatura['id']}"))["durum"] == "onayli", f"[tohum={tohum}] fatura durumu değişti"
    await _tutarli(s, tohum)


async def test_kilitli_eylul_tevkifatli_fatura_onayi_reddedilir(yeni_senaryo):
    tohum = 1107
    s, musteri, kasa, urunler, _ = await _kapanis_kurulum(yeni_senaryo, tohum)
    _durum(await _kilit(s, EYLUL_KILIDI), (200,), tohum, "kilit ayarla")
    taslak = await _taslak(
        s,
        musteri,
        [{"aciklama": "Yapım hizmeti", "miktar": "2", "birim_fiyat": "1250.00", "kdv_orani": 20}],
        date(2026, 9, 22),
        tevkifat={"kodu": "601", "pay": 3, "payda": 10},
    )
    r = await _ham(s, "POST", f"/api/fatura/{taslak['id']}/onayla")
    _durum(r, (409,), tohum, "kilitli Eylül tevkifatlı fatura onayı")
    await _tutarli(s, tohum)


async def test_iptal_edilmis_fatura_onaylanamaz_duzenlenemez_silinemez(yeni_senaryo):
    tohum = 1201
    s = await yeni_senaryo("durum", tohum=tohum)
    musteri = await s.cari_ekle("musteri", "vkn")
    f = await s.satis_faturasi(musteri, [{"aciklama": "Bakım sözleşmesi", "miktar": "1", "birim_fiyat": "1250.00", "kdv_orani": 20}], tarih=date(2026, 10, 2))
    await s.fatura_iptal(f)
    onceki = await _sayim(s.tenant_id)
    _durum(await _ham(s, "POST", f"/api/fatura/{f['id']}/onayla"), (409,), tohum, "iptal faturayı onaylama")
    _durum(await _ham(s, "PATCH", f"/api/fatura/{f['id']}", json={"aciklama": "Değişiklik"}), (409, 422), tohum, "iptal faturayı düzenleme")
    _durum(await _ham(s, "DELETE", f"/api/fatura/{f['id']}"), (409,), tohum, "iptal faturayı silme")
    _durum(await _ham(s, "POST", f"/api/fatura/{f['id']}/iptal"), (409,), tohum, "iptal faturayı tekrar iptal")
    assert (await s.get(f"/api/fatura/{f['id']}"))["durum"] == "iptal"
    assert await _sayim(s.tenant_id) == onceki, f"[tohum={tohum}] reddedilen durum geçişleri veriyi değiştirdi"
    await _tutarli(s, tohum)


async def test_iptal_edilmis_faturanin_efatura_gonderimi_reddedilir(yeni_senaryo):
    tohum = 1202
    s = await yeni_senaryo("efiptal", tohum=tohum)
    musteri = await s.cari_ekle("musteri", "vkn")
    f = await s.satis_faturasi(musteri, [{"aciklama": "Keşif", "miktar": "1", "birim_fiyat": "1500.00", "kdv_orani": 20}], tarih=date(2026, 10, 3))
    await s.fatura_iptal(f)
    onceki = await _sayim(s.tenant_id)
    r = await _ham(s, "POST", f"/api/efatura/fatura/{f['id']}/gonder")
    _durum(r, (409, 422), tohum, "iptal faturanın e-fatura gönderimi")
    assert await _sayim(s.tenant_id) == onceki, f"[tohum={tohum}] e-fatura gönderimi kaydı oluştu"
    await _tutarli(s, tohum)


async def test_onayli_fatura_duzenlenemez_ve_tekrar_onaylanamaz(yeni_senaryo):
    tohum = 1203
    s = await yeni_senaryo("onayli", tohum=tohum)
    musteri = await s.cari_ekle("musteri", "vkn")
    urun = await s.urun_ekle(s.u.elektrik_urunleri(1)[0])
    await s.stok_giris(urun, "40")
    f = await s.satis_faturasi(musteri, [{"urun": urun, "miktar": "5"}], tarih=date(2026, 10, 4))
    onceki = await _sayim(s.tenant_id)
    once = await s.get(f"/api/fatura/{f['id']}")
    _durum(await _ham(s, "PATCH", f"/api/fatura/{f['id']}", json={"aciklama": "Sonradan değişiklik"}), (409,), tohum, "onaylı faturayı düzenleme")
    _durum(await _ham(s, "POST", f"/api/fatura/{f['id']}/onayla"), (409,), tohum, "onaylı faturayı tekrar onaylama")
    _durum(await _ham(s, "DELETE", f"/api/fatura/{f['id']}"), (409,), tohum, "onaylı faturayı silme")
    assert await s.get(f"/api/fatura/{f['id']}") == once, f"[tohum={tohum}] onaylı fatura görünümü değişti"
    assert await _sayim(s.tenant_id) == onceki, f"[tohum={tohum}] reddedilen işlemler veriyi değiştirdi"
    await _tutarli(s, tohum)


async def test_faturalanmis_teklif_duzenlenemez(yeni_senaryo):
    tohum = 1204
    s = await yeni_senaryo("teklif", tohum=tohum)
    musteri = await s.cari_ekle("musteri", "vkn")
    teklif = await _ham(
        s,
        "POST",
        "/api/teklif",
        json={
            "cari_id": str(musteri["id"]),
            "satirlar": [{"aciklama": "Tesisat keşfi", "miktar": "1", "birim": "adet", "birim_fiyat": "1500.00", "kdv_orani": 20}],
        },
    )
    _durum(teklif, (201,), tohum, "teklif oluşturma")
    tid = teklif.json()["id"]
    _durum(await _ham(s, "POST", f"/api/teklif/{tid}/gonder", json={}), (200,), tohum, "teklif gönderme")
    _durum(await _ham(s, "POST", f"/api/teklif/{tid}/kabul"), (200,), tohum, "teklif kabul")
    _durum(await _ham(s, "POST", f"/api/teklif/{tid}/faturala"), (200,), tohum, "teklif faturalama")
    onceki = await _sayim(s.tenant_id)
    _durum(await _ham(s, "PATCH", f"/api/teklif/{tid}", json={"notlar": "Faturalandıktan sonra değişiklik"}), (409,), tohum, "faturalanmış teklifi düzenleme")
    _durum(await _ham(s, "POST", f"/api/teklif/{tid}/faturala"), (409,), tohum, "faturalanmış teklifi yeniden faturalama")
    assert await _sayim(s.tenant_id) == onceki, f"[tohum={tohum}] reddedilen teklif işlemi veriyi değiştirdi"
    await _tutarli(s, tohum)


async def test_iade_edilmis_perakende_fisi_tekrar_iade_edilemez(yeni_senaryo):
    tohum = 1205
    s = await yeni_senaryo("iade", tohum=tohum)
    await s.kasa_hesap("Ana Kasa")
    urun = await s.urun_ekle(s.u.market_urunleri()[2])
    await s.stok_giris(urun, "30")
    depo = (await _sql(s.tenant_id, "SELECT id FROM depolar WHERE tenant_id = :t ORDER BY id LIMIT 1"))[0]["id"]
    fis = await _ham(
        s,
        "POST",
        "/api/perakende/fis",
        json={
            "istemci_id": str(uuid.uuid4()),
            "depo_id": str(depo),
            "satirlar": [{"urun_id": str(urun["id"]), "miktar": "3"}],
            "odeme": {"nakit": "1000.00"},
        },
    )
    _durum(fis, (201,), tohum, "perakende satış fişi")
    fis_id = fis.json()["id"]
    _durum(await _ham(s, "POST", f"/api/perakende/fis/{fis_id}/iade"), (201,), tohum, "ilk iade")
    onceki = await _sayim(s.tenant_id)
    _durum(await _ham(s, "POST", f"/api/perakende/fis/{fis_id}/iade"), (409,), tohum, "iade edilmiş fişi tekrar iade")
    assert await _sayim(s.tenant_id) == onceki, f"[tohum={tohum}] tekrar iade veriyi değiştirdi"
    await _tutarli(s, tohum)


async def _abonelik_ayarla(s: Senaryo, sql: str, **params) -> None:
    await s.get("/api/abonelik")
    await _sql(s.tenant_id, sql, **params)


async def test_ucretsiz_paket_fatura_limiti_dolunca_402_okuma_acik(yeni_senaryo):
    tohum = 1301
    s = await yeni_senaryo("limit", tohum=tohum)
    musteri = await s.cari_ekle("musteri", "vkn")
    await _abonelik_ayarla(s, ABONELIK_UCRETSIZ)
    bugun = datetime.now(TZ).date()
    for i in range(50):
        f = await s.satis_faturasi(
            musteri,
            [{"aciklama": "Aylık danışmanlık", "miktar": "1", "birim_fiyat": str(s.u.kuruslu_tutar("10.00", "900.00")), "kdv_orani": 20}],
            tarih=bugun,
        )
        assert f["durum"] == "onayli", f"[tohum={tohum}] {i + 1}. fatura onaylanamadı"
    taslak = await _taslak(s, musteri, [{"aciklama": "Ek hizmet", "miktar": "1", "birim_fiyat": "99.90", "kdv_orani": 20}], bugun)
    r = await _ham(s, "POST", f"/api/fatura/{taslak['id']}/onayla")
    _durum(r, (402,), tohum, "51. fatura onayı (ücretsiz paket limiti 50)")
    assert _detay(r), f"[tohum={tohum}] 402 mesajı boş"
    _durum(await _ham(s, "GET", "/api/fatura"), (200,), tohum, "limit dolunca fatura listesi")
    _durum(await _ham(s, "GET", "/api/abonelik"), (200,), tohum, "limit dolunca abonelik okuma")
    _durum(await _ham(s, "GET", f"/api/fatura/{taslak['id']}"), (200,), tohum, "limit dolunca taslak okuma")
    await _tutarli(s, tohum)


async def test_odeme_gecikmesi_tolerans_icinde_fatura_onayi_acik(yeni_senaryo):
    tohum = 1302
    s = await yeni_senaryo("tolerans", tohum=tohum)
    musteri = await s.cari_ekle("musteri", "vkn")
    await _abonelik_ayarla(s, ABONELIK_GECIKMELI, plan="baslangic", g=5)
    abonelik = await s.get("/api/abonelik")
    assert abonelik["kayit_kilitli"] is False, f"[tohum={tohum}] 5 gün gecikmede kilit devreye girdi"
    f = await s.satis_faturasi(musteri, [{"aciklama": "Hizmet", "miktar": "1", "birim_fiyat": "320.45", "kdv_orani": 20}], tarih=datetime.now(TZ).date())
    assert f["durum"] == "onayli", f"[tohum={tohum}] tolerans içinde fatura onaylanamadı"
    await _tutarli(s, tohum)


async def test_odeme_gecikmesi_14_gun_sonra_fatura_onayi_402(yeni_senaryo):
    tohum = 1303
    s = await yeni_senaryo("gecikme", tohum=tohum)
    musteri = await s.cari_ekle("musteri", "vkn")
    taslak = await _taslak(s, musteri, [{"aciklama": "Hizmet", "miktar": "1", "birim_fiyat": "320.45", "kdv_orani": 20}], datetime.now(TZ).date())
    await _abonelik_ayarla(s, ABONELIK_GECIKMELI, plan="baslangic", g=20)
    abonelik = await s.get("/api/abonelik")
    assert abonelik["kayit_kilitli"] is True, f"[tohum={tohum}] 20 gün gecikmede kayit_kilitli false"
    r = await _ham(s, "POST", f"/api/fatura/{taslak['id']}/onayla")
    _durum(r, (402,), tohum, "gecikmeli abonelikte fatura onayı")
    assert "gecikmede" in _detay(r), f"[tohum={tohum}] kilit mesajı: {_detay(r)}"
    yeni = await _ham(
        s,
        "POST",
        "/api/fatura",
        json={
            "tip": "satis",
            "cari_id": musteri["id"],
            "tarih": datetime.now(TZ).date().isoformat(),
            "vade_tarihi": (datetime.now(TZ).date() + timedelta(days=30)).isoformat(),
            "satirlar": [s._satir({"aciklama": "Hizmet", "miktar": "1", "birim_fiyat": "320.45", "kdv_orani": 20}, "satis", None)],
        },
    )
    _durum(yeni, (402,), tohum, "gecikmeli abonelikte yeni taslak fatura")
    assert "gecikmede" in _detay(yeni), f"[tohum={tohum}] taslak kilit mesajı: {_detay(yeni)}"
    await _tutarli(s, tohum)


async def test_odeme_gecikmesi_sonrasi_cari_acma_reddedilir(yeni_senaryo):
    tohum = 1304
    s = await yeni_senaryo("cariacma", tohum=tohum)
    await _abonelik_ayarla(s, ABONELIK_GECIKMELI, plan="baslangic", g=20)
    r = await _ham(s, "POST", "/api/cari", json=s.u.cari_bilgisi("musteri", "vkn"))
    _durum(r, (402,), tohum, "gecikmeli abonelikte yeni cari")
    await _tutarli(s, tohum)


async def test_odeme_gecikmesi_sonrasi_tahsilat_kaydedilebilir(yeni_senaryo):
    tohum = 1305
    s = await yeni_senaryo("tahsilatkilit", tohum=tohum)
    musteri = await s.cari_ekle("musteri", "vkn")
    kasa = await s.kasa_hesap("Ana Kasa")
    await _abonelik_ayarla(s, ABONELIK_GECIKMELI, plan="baslangic", g=20)
    r = await _ham(s, "POST", "/api/kasa/tahsilat", json=_tahsilat_govdesi(kasa, musteri, "150.00", "2026-10-05T12:00:00+03:00"))
    _durum(r, (201,), tohum, "gecikmeli abonelikte tahsilat (kasa/banka tahsilat kilitten muaf)")
    await _tutarli(s, tohum)


async def test_havale_onayi_sonrasi_kilit_kalkar(yeni_senaryo):
    tohum = 1306
    s = await yeni_senaryo("havale", tohum=tohum)
    musteri = await s.cari_ekle("musteri", "vkn")
    bugun = datetime.now(TZ).date()
    taslak = await _taslak(s, musteri, [{"aciklama": "Hizmet", "miktar": "1", "birim_fiyat": "500.00", "kdv_orani": 20}], bugun)
    await _abonelik_ayarla(s, ABONELIK_GECIKMELI, plan="baslangic", g=20)
    _durum(await _ham(s, "POST", f"/api/fatura/{taslak['id']}/onayla"), (402,), tohum, "havale öncesi onay")
    bildirim = await _ham(
        s,
        "POST",
        "/api/abonelik/odeme-bildirimi",
        json={
            "plan_kodu": "baslangic",
            "donem": "aylik",
            "tutar": "500.00",
            "odeme_tarihi": bugun.isoformat(),
            "gonderen_ad": "Ömer Çelik",
            "dekont_no": "HV-2026-1013",
        },
    )
    _durum(bildirim, (201,), tohum, "havale bildirimi")
    async with get_sessionmaker()() as session:
        async with session.begin():
            await set_tenant(session, s.tenant_id)
            kayit = await abonelik_service.odeme_bildirimi_getir(session, uuid.UUID(bildirim.json()["id"]))
            assert kayit is not None, f"[tohum={tohum}] bildirim bulunamadı"
            await abonelik_service.odeme_bildirimi_onayla(session, kayit, "Havale hesapta görüldü")
    abonelik = await s.get("/api/abonelik")
    assert abonelik["durum"] == "aktif", f"[tohum={tohum}] onaydan sonra durum: {abonelik['durum']}"
    assert abonelik["kayit_kilitli"] is False, f"[tohum={tohum}] onaydan sonra kilit kalkmadı"
    _durum(await _ham(s, "POST", f"/api/fatura/{taslak['id']}/onayla"), (200,), tohum, "havale onayı sonrası fatura onayı")
    yeni_taslak = await _taslak(s, musteri, [{"aciklama": "Hizmet", "miktar": "1", "birim_fiyat": "75.00", "kdv_orani": 20}], bugun)
    _durum(await _ham(s, "POST", f"/api/fatura/{yeni_taslak['id']}/onayla"), (200,), tohum, "havale sonrası yeni taslak onayı")
    await _tutarli(s, tohum)


async def _hesap_kurulum(yeni_senaryo, tohum: int):
    s = await yeni_senaryo("iptalhesap", tohum=tohum)
    musteri = await s.cari_ekle("musteri", "vkn")
    tedarikci = await s.cari_ekle("tedarikci", "tckn")
    kasa = await s.kasa_hesap("Ana Kasa")
    banka = await s.kasa_hesap("Garanti", tip="banka", iban="TR330006100519786457841326")
    urunler = [await s.urun_ekle(u) for u in s.u.market_urunleri()[:2]]
    for urun in urunler:
        await s.stok_giris(urun, "120")
    await s.satis_faturasi(musteri, [{"urun": urunler[0], "miktar": "6"}, s.u.yuvarlama_siniri_satiri()], tarih=date(2026, 8, 12))
    await s.satis_faturasi(musteri, [{"urun": urunler[1], "miktar": "4"}], tarih=date(2026, 9, 2))
    await s.alis_faturasi(tedarikci, [{"urun": urunler[1], "miktar": "30"}], tarih=date(2026, 8, 14))
    await s.tahsilat(musteri, "300.00", kasa, tarih=date(2026, 8, 20))
    await s.odeme(tedarikci, "120.00", banka, tarih=date(2026, 9, 3))
    await s.istek("POST", "/api/muhasebe/fisler", json=_manuel_fis("2026-08-30", "640.00"))
    return s, musteri, tedarikci, urunler


async def test_hesap_iptali_sonrasi_yazma_reddedilir_disa_aktarma_tam(yeni_senaryo):
    tohum = 1401
    s, musteri, tedarikci, urunler = await _hesap_kurulum(yeni_senaryo, tohum)
    onceki = await _sayim(s.tenant_id)
    r = await s.istek("POST", "/api/hesap/iptal", json={"parola": s.tenant["password"], "gerekce": "Firma faaliyetini sonlandırdı"})
    assert r.json()["iptal"] is True, f"[tohum={tohum}] iptal yanıtı: {r.json()}"

    denemeler = [
        ("POST", "/api/cari", s.u.cari_bilgisi("musteri", "vkn")),
        (
            "POST",
            "/api/fatura",
            {
                "tip": "satis",
                "cari_id": str(musteri["id"]),
                "tarih": "2026-10-05",
                "vade_tarihi": "2026-11-04",
                "satirlar": [{"urun_id": str(urunler[0]["id"]), "birim": "adet", "birim_fiyat": "24.35", "miktar": "2", "kdv_orani": 1}],
            },
        ),
        ("POST", "/api/kasa/tahsilat", _tahsilat_govdesi({"id": str(uuid.uuid4())}, musteri, "10.00", "2026-10-05T12:00:00+03:00")),
        ("POST", "/api/stok/duzeltme", {"urun_id": str(urunler[0]["id"]), "miktar": "5", "aciklama": "Sayım"}),
    ]
    for metod, url, govde in denemeler:
        r = await _ham(s, metod, url, json=govde)
        _durum(r, (403,), tohum, f"iptal sonrası {url}")
        assert _detay(r) == IPTAL_MESAJI, f"[tohum={tohum}] {url} mesajı: {_detay(r)}"
    assert await _sayim(s.tenant_id) == onceki, f"[tohum={tohum}] iptal sonrası reddedilen yazmalar veriyi değiştirdi"

    _durum(await _ham(s, "GET", "/api/fatura"), (200,), tohum, "iptal sonrası fatura okuma")
    _durum(await _ham(s, "GET", "/api/cari"), (200,), tohum, "iptal sonrası cari okuma")

    export = await s.istek("GET", "/api/disa-aktar/tam", beklenen=(200,))
    zf = zipfile.ZipFile(io.BytesIO(export.content))
    manifest = json.loads(zf.read("manifest.json"))
    tablolar = {t["tablo"]: t for t in manifest["tablolar"]}
    for tablo in ("faturalar", "cariler", "urunler", "stok_hareketleri", "kasa_hareketler", "cari_hareketler", "yevmiye_fisleri", "yevmiye_kalemleri"):
        assert tablo in tablolar, f"[tohum={tohum}] manifest'te {tablo} yok"
        db_adet = (await _sql(s.tenant_id, f"SELECT COUNT(*) AS n FROM {tablo} WHERE tenant_id = :t"))[0]["n"]
        assert tablolar[tablo]["satir_sayisi"] == db_adet, (
            f"[tohum={tohum}] {tablo}: manifest {tablolar[tablo]['satir_sayisi']}, DB {db_adet}"
        )
        metin = zf.read(tablolar[tablo]["csv"]).decode("utf-8-sig")
        satirlar = list(csv.reader(io.StringIO(metin, newline=""), delimiter=";"))
        assert len(satirlar) - 1 == db_adet, f"[tohum={tohum}] {tablo} CSV satırı {len(satirlar) - 1}, DB {db_adet}"
    await _tutarli(s, tohum)


async def test_hesap_iptali_geri_alininca_yazma_acilir(yeni_senaryo):
    tohum = 1402
    s, musteri, _, _ = await _hesap_kurulum(yeni_senaryo, tohum)
    _durum(await _ham(s, "POST", "/api/hesap/iptal", json={"parola": s.tenant["password"]}), (200,), tohum, "iptal")
    _durum(await _ham(s, "POST", "/api/cari", json=s.u.cari_bilgisi("tedarikci", "vkn")), (403,), tohum, "iptal sonrası cari")
    _durum(await _ham(s, "POST", "/api/hesap/iptal-geri-al"), (200,), tohum, "geri al")
    _durum(await _ham(s, "POST", "/api/cari", json=s.u.cari_bilgisi("tedarikci", "vkn")), (201,), tohum, "geri alındıktan sonra cari")
    await _tutarli(s, tohum)


async def _kvkk_kurulum(yeni_senaryo, tohum: int):
    s = await yeni_senaryo("kvkk", tohum=tohum)
    cari = await s.cari_ekle("musteri", "tckn")
    kasa = await s.kasa_hesap("Ana Kasa")
    urun = await s.urun_ekle(s.u.elektrik_urunleri(1)[0])
    await s.stok_giris(urun, "100")
    f1 = await s.satis_faturasi(
        cari,
        [
            {"urun": urun, "miktar": "4"},
            {"aciklama": "Keşif", "miktar": "1", "birim_fiyat": "1500.00", "kdv_orani": 20},
            {"aciklama": "Market", "miktar": "3", "birim_fiyat": "24.35", "kdv_orani": 1},
        ],
        tarih=date(2026, 7, 9),
    )
    await s.tahsilat(cari, "1200.00", kasa, tarih=date(2026, 7, 15))
    return s, cari, f1


async def test_kvkk_anonimlestirme_parola_dogrular_ve_cari_alanlarini_siler(yeni_senaryo):
    tohum = 1501
    s, cari, _ = await _kvkk_kurulum(yeni_senaryo, tohum)
    r = await _ham(s, "POST", f"/api/kvkk/cari/{cari['id']}/anonimlestir", json={"parola": "yanlis-parola-0"})
    _durum(r, (403,), tohum, "yanlış parola ile anonimleştirme")
    r = await _ham(s, "POST", f"/api/kvkk/cari/{cari['id']}/anonimlestir", json={"parola": s.tenant["password"]})
    _durum(r, (200,), tohum, "doğru parola ile anonimleştirme")
    etiket = r.json()["etiket"]
    sonuc = await s.get(f"/api/cari/{cari['id']}")
    for alan in ANONIM_CARI_ALANLARI:
        assert sonuc.get(alan) is None, f"[tohum={tohum}] anonim cari alanı dolu kaldı: {alan}={sonuc.get(alan)!r}"
    assert sonuc["unvan"] == etiket and etiket != cari["unvan"], f"[tohum={tohum}] unvan etikete dönmedi: {sonuc['unvan']!r}"
    assert "cari.vergi_no" in r.json()["degisen_alanlar"], f"[tohum={tohum}] degisen_alanlar: {r.json()['degisen_alanlar']}"
    islemler = await s.get("/api/kvkk/islemler")
    assert any(i.get("etiket") == etiket for i in islemler), f"[tohum={tohum}] KVKK işlem kaydı yok"
    await _tutarli(s, tohum)


async def test_kvkk_anonimlestirme_fatura_ekstre_bakiye_degismez(yeni_senaryo):
    tohum = 1502
    s, cari, f1 = await _kvkk_kurulum(yeni_senaryo, tohum)
    fatura_once = await s.get(f"/api/fatura/{f1['id']}")
    ekstre_once = await s.get(f"/api/rapor/cari-ekstre/{cari['id']}")
    bakiye_once = await s.get(f"/api/cari-hareket/bakiye/{cari['id']}")
    r = await s.istek("POST", f"/api/kvkk/cari/{cari['id']}/anonimlestir", json={"parola": s.tenant["password"]})
    etiket = r.json()["etiket"]
    fatura_sonra = await s.get(f"/api/fatura/{f1['id']}")
    assert fatura_sonra == fatura_once, f"[tohum={tohum}] anonimleştirme sonrası onaylı fatura değişti"
    ekstre_sonra = await s.get(f"/api/rapor/cari-ekstre/{cari['id']}")
    for alan in ("acilis_bakiyesi", "toplam_borc", "toplam_alacak", "kapanis_bakiyesi", "satirlar"):
        assert ekstre_sonra[alan] == ekstre_once[alan], f"[tohum={tohum}] ekstre {alan} değişti"
    assert ekstre_sonra["unvan"] == etiket, f"[tohum={tohum}] ekstre unvanı etikete dönmedi"
    bakiye_sonra = await s.get(f"/api/cari-hareket/bakiye/{cari['id']}")
    assert bakiye_sonra == bakiye_once, f"[tohum={tohum}] bakiye değişti: {bakiye_once} -> {bakiye_sonra}"
    await _tutarli(s, tohum)


def _cari_csv_bytes(tohum: int) -> tuple[bytes, dict[str, int]]:
    u = Uretici(tohum)
    kullanilan: set[str] = set()
    gecerli: list[list[str]] = []
    sira = 0

    def yeni_vkn() -> str:
        while True:
            vkn = u.vkn()
            if vkn not in kullanilan:
                kullanilan.add(vkn)
                return vkn

    while len(gecerli) < 166:
        sira += 1
        b = u.cari_bilgisi("musteri" if sira % 3 else "tedarikci", "vkn")
        gecerli.append(
            [
                f"{b['unvan']} - Şube {sira:03d}",
                yeni_vkn(),
                b["tip"],
                b["telefon"],
                "",
                b["adres"],
                b["il"],
                b["ilce"],
                b["vergi_dairesi"],
            ]
        )
    hatali_vkn = []
    for _ in range(8):
        kaynak = u.r.choice(gecerli)
        bozuk = kaynak[1][:9] + str((int(kaynak[1][9]) + 1) % 10)
        assert not vkn_gecerli_mi(bozuk)
        hatali_vkn.append([kaynak[0] + " Bozuk", bozuk] + kaynak[2:])
    eksik_unvan = []
    for _ in range(6):
        b = u.cari_bilgisi("musteri", "vkn")
        eksik_unvan.append(["", yeni_vkn(), b["tip"], b["telefon"], "", b["adres"], b["il"], b["ilce"], b["vergi_dairesi"]])
    kopyalar = [list(u.r.choice(gecerli)) for _ in range(10)]
    bosluklar = [[""] * 9 for _ in range(10)]
    tum = gecerli + hatali_vkn + eksik_unvan + kopyalar + bosluklar
    assert len(tum) == 200, len(tum)
    u.r.shuffle(tum)
    buf = io.StringIO(newline="")
    yazici = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    yazici.writerow(["Ünvan", "Vergi No", "Tip", "Telefon", "E-posta", "Adres", "İl", "İlçe", "Vergi Dairesi"])
    for satir in tum:
        yazici.writerow(satir)
    beklenen = {"gecerli": 166, "hatali": 14, "mukerrer": 10}
    return ("﻿" + buf.getvalue()).encode("utf-8"), beklenen


async def test_goc_cari_200_satir_hatali_mukerrer_bos_satirlar(yeni_senaryo):
    tohum = 1601
    s = await yeni_senaryo("goc", tohum=tohum)
    veri, beklenen = _cari_csv_bytes(tohum)
    dosya = {"dosya": ("cariler.csv", veri, "text/csv")}
    onizleme = (await s.istek("POST", "/api/goc/onizleme/cari", beklenen=(200,), files=dosya)).json()
    assert onizleme["gecerli_sayisi"] == beklenen["gecerli"] + beklenen["mukerrer"], (
        f"[tohum={tohum}] gecerli_sayisi (mükerrer dahil): {onizleme['gecerli_sayisi']}"
    )
    assert onizleme["hatali_sayisi"] == beklenen["hatali"], f"[tohum={tohum}] hatali: {onizleme['hatali_sayisi']}"
    assert onizleme["mukerrer_sayisi"] == beklenen["mukerrer"], f"[tohum={tohum}] mukerrer: {onizleme['mukerrer_sayisi']}"
    once = (await _sayim(s.tenant_id))["cariler"]

    r = await _ham(s, "POST", "/api/goc/uygula/cari", files={"dosya": ("cariler.csv", veri, "text/csv")})
    _durum(r, (422,), tohum, "hatalı satır varken uygula (atla_hatalilari=false)")
    assert (await _sayim(s.tenant_id))["cariler"] == once, f"[tohum={tohum}] hatalı dosya kısmen yazıldı"

    r = await _ham(
        s,
        "POST",
        "/api/goc/uygula/cari",
        params={"atla_hatalilari": "true"},
        files={"dosya": ("cariler.csv", veri, "text/csv")},
    )
    _durum(r, (200,), tohum, "hatalı satırları atlayarak uygula")
    cikti = r.json()
    assert cikti["olusturulan"] == beklenen["gecerli"], f"[tohum={tohum}] olusturulan: {cikti['olusturulan']}"
    assert cikti["atlanan_hatali"] == beklenen["hatali"], f"[tohum={tohum}] atlanan_hatali: {cikti['atlanan_hatali']}"
    assert cikti["atlanan_mukerrer"] == beklenen["mukerrer"], f"[tohum={tohum}] atlanan_mukerrer: {cikti['atlanan_mukerrer']}"
    assert (await _sayim(s.tenant_id))["cariler"] == once + beklenen["gecerli"], f"[tohum={tohum}] DB cari sayısı beklenenden farklı"
    await _tutarli(s, tohum)


async def test_goc_acilis_bakiye_xlsx_ondalik_virgul_ve_mutabakat(yeni_senaryo):
    tohum = 1602
    s = await yeni_senaryo("acilis", tohum=tohum)
    u = Uretici(tohum)
    kartlar = []
    for ad, bakiye_adi in (("Güneş Market Ltd. Şti.", "A"), ("Çınar Elektrik Sanayi ve Ticaret A.Ş.", "B"), ("Öztürk Tesisat Ltd. Şti.", "C")):
        vkn = u.vkn()
        kartlar.append((await s.cari_ekle("musteri", "vkn", unvan=ad, vergi_no=vkn), vkn, bakiye_adi))

    wb = Workbook()
    ws = wb.active
    ws.append(["Vergi No", "Ünvan", "Bakiye", "Açıklama"])
    ws.append([kartlar[0][1], "Güneş Market Ltd. Şti.", 12345.67, "Devir"])
    ws.append([kartlar[1][1], "Çınar Elektrik Sanayi ve Ticaret A.Ş.", "1.234,56", "Devir"])
    ws.append([kartlar[2][1], "Öztürk Tesisat Ltd. Şti.", -350.75, "Alacak devri"])
    ws.append([u.vkn(), "Kayıtsız Firma Ltd. Şti.", 99.99, "Bilinmeyen cari"])
    ws.append([None, None, None, None])
    buf = io.BytesIO()
    wb.save(buf)
    xlsx = buf.getvalue()
    beklenen_net = Decimal("12345.67") + Decimal("1234.56") - Decimal("350.75")

    sonuc = (
        await s.istek(
            "POST",
            "/api/goc/onizleme/acilis-bakiye",
            beklenen=(200,),
            files={"dosya": ("acilis.xlsx", xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
    ).json()
    assert sonuc["hatali_sayisi"] == 1, f"[tohum={tohum}] açılış önizleme hatalı sayısı: {sonuc['hatali_sayisi']}"

    dosya = {"dosya": ("acilis.xlsx", xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
    r = await _ham(s, "POST", "/api/goc/uygula/acilis-bakiye", params={"tarih": "2026-06-30", "beklenen_bakiye": str(beklenen_net + Decimal("1.00")), "atla_hatalilari": "true"}, files=dosya)
    _durum(r, (422,), tohum, "yanlış beklenen_bakiye ile uygula")
    for cari, _, _ in kartlar:
        bak = Decimal(str((await s.get(f"/api/cari-hareket/bakiye/{cari['id']}"))["bakiye"]))
        assert bak == 0, f"[tohum={tohum}] mutabakat hatasında bakiye yazıldı: {bak}"

    dosya = {"dosya": ("acilis.xlsx", xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
    r = await _ham(s, "POST", "/api/goc/uygula/acilis-bakiye", params={"tarih": "2026-06-30", "beklenen_bakiye": str(beklenen_net), "atla_hatalilari": "true"}, files=dosya)
    _durum(r, (200,), tohum, "doğru beklenen_bakiye ile uygula")
    cikti = r.json()
    assert cikti["atlanan_hatali"] == 1, f"[tohum={tohum}] atlanan_hatali: {cikti['atlanan_hatali']}"
    beklenen = {cari["id"]: Decimal(str(v)) for (cari, _, _), v in zip(kartlar, ("12345.67", "1234.56", "-350.75"))}
    for cari, _, _ in kartlar:
        bak = Decimal(str((await s.get(f"/api/cari-hareket/bakiye/{cari['id']}"))["bakiye"]))
        assert bak == beklenen[cari["id"]], f"[tohum={tohum}] {cari['unvan']} bakiye {bak}, beklenen {beklenen[cari['id']]}"
    await _tutarli(s, tohum)


async def _tumu(coroutines, eszamanlilik: int = 8) -> list:
    sem = asyncio.Semaphore(eszamanlilik)

    async def sarmal(c):
        async with sem:
            return await c

    return await asyncio.gather(*(sarmal(c) for c in coroutines))


async def _onayli_satis(s: Senaryo, cari: dict, satirlar: list[dict], tarih: date, tohum: int) -> None:
    taslak = await _taslak(s, cari, satirlar, tarih)
    _durum(await _ham(s, "POST", f"/api/fatura/{taslak['id']}/onayla"), (200,), tohum, "toplu fatura onayı")


async def test_tek_cari_500_fatura_300_tahsilat_ekstre_hizli_ve_dogru(yeni_senaryo):
    tohum = 1701
    s = await yeni_senaryo("buyuk", tohum=tohum)
    musteri = await s.cari_ekle("musteri", "vkn")
    kasa = await s.kasa_hesap("Ana Kasa")
    baslangic = date(2026, 1, 1)
    fatura_plani: list[tuple[list[dict], date]] = []
    for i in range(500):
        satirlar = [
            {
                "aciklama": f"Hizmet {i:03d}",
                "miktar": str(s.u.satir_miktari()),
                "birim_fiyat": str(s.u.kuruslu_tutar("1.00", "2500.00")),
                "kdv_orani": [1, 10, 20][i % 3],
            }
        ]
        if i % 4 == 0:
            satirlar.append(s.u.yuvarlama_siniri_satiri())
        fatura_plani.append((satirlar, baslangic + timedelta(days=i % 285)))
    tahsilat_plani = [
        (s.u.kuruslu_tutar("5.00", "1800.00"), baslangic + timedelta(days=i % 285)) for i in range(300)
    ]

    await _tumu([_onayli_satis(s, musteri, satirlar, tarih, tohum) for satirlar, tarih in fatura_plani])
    await _tumu([s.tahsilat(musteri, str(tutar), kasa, tarih=tarih) for tutar, tarih in tahsilat_plani])
    tahsilat_toplam = sum((tutar for tutar, _ in tahsilat_plani), Decimal("0"))

    fatura_toplam = Decimal(
        str((await _sql(s.tenant_id, "SELECT COALESCE(SUM(genel_toplam_tl), 0) AS t FROM faturalar WHERE tenant_id = :t AND durum = 'onayli'"))[0]["t"])
    )
    beklenen_kapanis = fatura_toplam - tahsilat_toplam

    baslangic_zaman = time.perf_counter()
    r = await _ham(s, "GET", f"/api/rapor/cari-ekstre/{musteri['id']}")
    sure = time.perf_counter() - baslangic_zaman
    _durum(r, (200,), tohum, "800 hareketli ekstre")
    assert sure < 2.0, f"[tohum={tohum}] ekstre {sure:.2f} sn sürdü (sınır 2 sn)"
    ekstre = r.json()
    assert len(ekstre["satirlar"]) == 800, f"[tohum={tohum}] ekstre satır sayısı {len(ekstre['satirlar'])}"
    assert Decimal(str(ekstre["kapanis_bakiyesi"])) == beklenen_kapanis, (
        f"[tohum={tohum}] ekstre kapanış {ekstre['kapanis_bakiyesi']}, beklenen {beklenen_kapanis}"
    )
    bakiye = Decimal(str((await s.get(f"/api/cari-hareket/bakiye/{musteri['id']}"))["bakiye"]))
    assert bakiye == beklenen_kapanis, f"[tohum={tohum}] bakiye {bakiye}, beklenen {beklenen_kapanis}"
    await _tutarli(s, tohum)
