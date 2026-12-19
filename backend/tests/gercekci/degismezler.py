from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from tests.gercekci.surucu import Senaryo


class Veritabani:
    def __init__(self, tenant_id: uuid.UUID):
        self.tenant_id = tenant_id
        self.engine = None

    async def __aenter__(self) -> Veritabani:
        self.engine = create_async_engine(get_settings().database_url_app, poolclass=NullPool)
        return self

    async def __aexit__(self, *exc: object) -> None:
        if self.engine is not None:
            await self.engine.dispose()

    async def sorgu(self, sql: str, **params: Any) -> list[dict]:
        assert self.engine is not None
        async with self.engine.connect() as conn:
            async with conn.begin():
                await conn.execute(
                    text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": str(self.tenant_id)}
                )
                sonuc = await conn.execute(text(sql), {"t": self.tenant_id, **params})
                return [dict(satir._mapping) for satir in sonuc]


def _d(deger: Any) -> Decimal:
    return Decimal(str(deger if deger is not None else 0))


def _ay_araligi(yil: int, ay: int) -> tuple[date, date]:
    bas = date(yil, ay, 1)
    bit = date(yil + 1, 1, 1) if ay == 12 else date(yil, ay + 1, 1)
    return bas, bit


async def denetim_fisler_dengeli(s: Senaryo, db: Veritabani) -> list[str]:
    satirlar = await db.sorgu(
        """
        SELECT f.yil, f.fis_no, COUNT(k.id) AS kalem_adet,
               COALESCE(SUM(k.borc), 0) AS borc, COALESCE(SUM(k.alacak), 0) AS alacak
        FROM yevmiye_fisleri f
        LEFT JOIN yevmiye_kalemleri k ON k.fis_id = f.id AND k.tenant_id = f.tenant_id
        WHERE f.tenant_id = :t
        GROUP BY f.id, f.yil, f.fis_no
        HAVING COALESCE(SUM(k.borc), 0) <> COALESCE(SUM(k.alacak), 0) OR COUNT(k.id) = 0
        """
    )
    return [
        f"Yevmiye fişi {r['yil']}/{r['fis_no']}: borç {_d(r['borc'])} ≠ alacak {_d(r['alacak'])} "
        f"({r['kalem_adet']} kalem)"
        for r in satirlar
    ]


async def denetim_mizan_dengeli(s: Senaryo, db: Veritabani) -> list[str]:
    rapor = await s.mizan(tum=True)
    hatalar: list[str] = []
    toplam = rapor["toplam"]
    api_borc, api_alacak = _d(toplam["donem_borc"]), _d(toplam["donem_alacak"])
    if api_borc != api_alacak:
        hatalar.append(f"Mizan toplamı dengesiz: borç {api_borc} ≠ alacak {api_alacak}")
    if not rapor["dengeli"]:
        hatalar.append("Mizan API 'dengeli'=false döndü")
    kalem = (
        await db.sorgu(
            "SELECT COALESCE(SUM(borc), 0) AS borc, COALESCE(SUM(alacak), 0) AS alacak "
            "FROM yevmiye_kalemleri WHERE tenant_id = :t"
        )
    )[0]
    if api_borc != _d(kalem["borc"]):
        hatalar.append(f"Mizan borç toplamı API {api_borc}, DB {_d(kalem['borc'])}")
    if api_alacak != _d(kalem["alacak"]):
        hatalar.append(f"Mizan alacak toplamı API {api_alacak}, DB {_d(kalem['alacak'])}")
    return hatalar


async def denetim_cari_bakiye(s: Senaryo, db: Veritabani) -> list[str]:
    hatalar: list[str] = []
    cariler = await db.sorgu("SELECT id, unvan FROM cariler WHERE tenant_id = :t ORDER BY unvan, id")
    hareket_toplam = {
        str(r["cari_id"]): _d(r["bakiye"])
        for r in await db.sorgu(
            "SELECT cari_id, SUM(CASE WHEN tip = 'borc' THEN tutar ELSE -tutar END) AS bakiye "
            "FROM cari_hareketler WHERE tenant_id = :t GROUP BY cari_id"
        )
    }
    fatura_hareket = {
        str(r["cari_id"]): _d(r["bakiye"])
        for r in await db.sorgu(
            "SELECT cari_id, SUM(CASE WHEN tip = 'borc' THEN tutar ELSE -tutar END) AS bakiye "
            "FROM cari_hareketler WHERE tenant_id = :t AND kaynak_tip IN ('fatura', 'fatura_iptal') "
            "GROUP BY cari_id"
        )
    }
    fatura_beklenen: dict[str, Decimal] = {}
    for r in await db.sorgu(
        """
        SELECT cari_id, tip,
               SUM(matrah_tl + kdv_toplam_tl - tevkifat_toplam_tl - stopaj_toplam_tl) AS genel
        FROM faturalar
        WHERE tenant_id = :t AND durum = 'onayli'
        GROUP BY cari_id, tip
        """
    ):
        isaret = Decimal(1) if r["tip"] == "satis" else Decimal(-1)
        cid = str(r["cari_id"])
        fatura_beklenen[cid] = fatura_beklenen.get(cid, Decimal(0)) + isaret * _d(r["genel"])
    for cari in cariler:
        cid = str(cari["id"])
        unvan = cari["unvan"]
        beklenen_fatura = fatura_beklenen.get(cid, Decimal(0))
        bulunan_fatura = fatura_hareket.get(cid, Decimal(0))
        if bulunan_fatura != beklenen_fatura:
            hatalar.append(
                f"Cari {unvan} ({cid}): fatura hareketleri toplamı {bulunan_fatura}, "
                f"onaylı fatura beklentisi {beklenen_fatura}"
            )
        db_bakiye = hareket_toplam.get(cid, Decimal(0))
        api_bakiye = _d((await s.get(f"/api/cari-hareket/bakiye/{cid}"))["bakiye"])
        if api_bakiye != db_bakiye:
            hatalar.append(f"Cari {unvan} ({cid}): API bakiye {api_bakiye}, DB toplamı {db_bakiye}")
    tahsilat_odeme = await db.sorgu(
        "SELECT kaynak_tip, COUNT(*) AS adet FROM cari_hareketler "
        "WHERE tenant_id = :t AND kaynak_tip IN ('tahsilat', 'odeme') AND kaynak_id IS NOT NULL "
        "AND kaynak_id NOT IN (SELECT id FROM kasa_hareketler WHERE tenant_id = :t) GROUP BY kaynak_tip"
    )
    for r in tahsilat_odeme:
        hatalar.append(f"Cari hareketi ({r['kaynak_tip']}) {r['adet']} adet kasa hareketine bağlı değil")
    return hatalar


async def denetim_stok(s: Senaryo, db: Veritabani) -> list[str]:
    hatalar: list[str] = []
    db_bakiye = {
        str(r["urun_id"]): _d(r["bakiye"])
        for r in await db.sorgu(
            "SELECT urun_id, SUM(miktar) AS bakiye FROM stok_hareketleri WHERE tenant_id = :t GROUP BY urun_id"
        )
    }
    urunler = await db.sorgu("SELECT id, kod FROM urunler WHERE tenant_id = :t")
    api = {str(b["urun_id"]): _d(b["bakiye"]) for b in await s.get("/api/stok/bakiyeler")}
    for urun in urunler:
        uid = str(urun["id"])
        beklenen = db_bakiye.get(uid, Decimal(0))
        bulunan = api.get(uid, Decimal(0))
        if bulunan != beklenen:
            hatalar.append(f"Ürün {urun['kod']} ({uid}): API stok {bulunan}, Σ hareket {beklenen}")
        if beklenen < 0:
            hatalar.append(f"Ürün {urun['kod']} ({uid}): negatif stok {beklenen}")
    return hatalar


async def denetim_kdv(s: Senaryo, db: Veritabani) -> list[str]:
    hatalar: list[str] = []
    donemler = await db.sorgu(
        """
        SELECT DISTINCT yil, ay FROM (
            SELECT EXTRACT(YEAR FROM tarih)::int AS yil, EXTRACT(MONTH FROM tarih)::int AS ay
            FROM faturalar WHERE tenant_id = :t AND tip = 'satis' AND durum = 'onayli'
            UNION
            SELECT EXTRACT(YEAR FROM (tarih AT TIME ZONE 'Europe/Istanbul'))::int,
                   EXTRACT(MONTH FROM (tarih AT TIME ZONE 'Europe/Istanbul'))::int
            FROM perakende_fisler WHERE tenant_id = :t AND durum IN ('tamam', 'iade')
        ) d
        ORDER BY yil, ay
        """
    )
    for donem in donemler:
        yil, ay = donem["yil"], donem["ay"]
        bas, bit = _ay_araligi(yil, ay)
        sonuc = (
            await db.sorgu(
                """
                SELECT COALESCE(SUM(kdv_toplam_tl), 0) AS kdv, COALESCE(SUM(tevkifat_toplam_tl), 0) AS tevkif
                FROM faturalar
                WHERE tenant_id = :t AND tip = 'satis' AND durum = 'onayli' AND tarih >= :bas AND tarih < :bit
                """,
                bas=bas,
                bit=bit,
            )
        )[0]
        perakende = (
            await db.sorgu(
                """
                SELECT COALESCE(SUM(k.kdv * CASE WHEN f.durum = 'iade' THEN -1 ELSE 1 END), 0) AS kdv
                FROM perakende_satirlar k
                JOIN perakende_fisler f ON f.id = k.fis_id AND f.tenant_id = k.tenant_id
                WHERE k.tenant_id = :t AND f.durum IN ('tamam', 'iade')
                  AND (f.tarih AT TIME ZONE 'Europe/Istanbul')::date >= :bas
                  AND (f.tarih AT TIME ZONE 'Europe/Istanbul')::date < :bit
                """,
                bas=bas,
                bit=bit,
            )
        )[0]
        beklenen_kdv = _d(sonuc["kdv"]) + _d(perakende["kdv"])
        beklenen_tevkif = _d(sonuc["tevkif"])
        ozet = (await s.kdv_beyan(yil, ay))["ozet"]
        if _d(ozet["satis_kdv_toplam"]) != beklenen_kdv:
            hatalar.append(
                f"KDV {yil}-{ay:02d}: beyan satış KDV {_d(ozet['satis_kdv_toplam'])}, "
                f"onaylı fatura KDV toplamı {beklenen_kdv}"
            )
        if _d(ozet["satis_tevkif_toplam"]) != beklenen_tevkif:
            hatalar.append(
                f"KDV {yil}-{ay:02d}: beyan tevkif {_d(ozet['satis_tevkif_toplam'])}, "
                f"fatura tevkif toplamı {beklenen_tevkif}"
            )
        if _d(ozet["hesaplanan_kdv"]) != beklenen_kdv - beklenen_tevkif:
            hatalar.append(
                f"KDV {yil}-{ay:02d}: hesaplanan KDV {_d(ozet['hesaplanan_kdv'])}, "
                f"beklenen {beklenen_kdv - beklenen_tevkif}"
            )
    return hatalar


async def denetim_kasa_banka(s: Senaryo, db: Veritabani) -> list[str]:
    hatalar: list[str] = []
    hesaplar = await db.sorgu("SELECT id, ad FROM kasa_hesaplar WHERE tenant_id = :t ORDER BY ad, id")
    for hesap in hesaplar:
        hid = str(hesap["id"])
        db_bakiye = _d(
            (
                await db.sorgu(
                    "SELECT COALESCE(SUM(CASE WHEN tip = 'giris' THEN tutar ELSE -tutar END), 0) AS bakiye "
                    "FROM kasa_hareketler WHERE tenant_id = :t AND hesap_id = :h",
                    h=hesap["id"],
                )
            )[0]["bakiye"]
        )
        api_bakiye = _d((await s.get(f"/api/kasa/hesaplar/{hid}/bakiye"))["bakiye"])
        if api_bakiye != db_bakiye:
            hatalar.append(f"Hesap {hesap['ad']} ({hid}): API bakiye {api_bakiye}, Σ hareket {db_bakiye}")
    return hatalar


async def denetim_muhasebe_120(s: Senaryo, db: Veritabani) -> list[str]:
    ayar = await db.sorgu("SELECT alici_hesabi FROM muhasebe_ayarlari WHERE tenant_id = :t")
    if not ayar:
        return []
    kod = ayar[0]["alici_hesabi"]
    bakiye = _d(
        (
            await db.sorgu(
                """
                SELECT COALESCE(SUM(k.borc - k.alacak), 0) AS bakiye
                FROM yevmiye_kalemleri k
                JOIN muhasebe_hesaplar h ON h.id = k.hesap_id AND h.tenant_id = k.tenant_id
                WHERE k.tenant_id = :t AND h.kod = :kod
                """,
                kod=kod,
            )
        )[0]["bakiye"]
    )
    satis = _d(
        (
            await db.sorgu(
                """
                SELECT COALESCE(SUM(genel_toplam_tl), 0) AS toplam FROM faturalar
                WHERE tenant_id = :t AND tip = 'satis' AND durum = 'onayli'
                  AND tevkifat_toplam_tl = 0 AND stopaj_toplam = 0 AND genel_toplam_tl > 0
                """
            )
        )[0]["toplam"]
    )
    tahsilat = _d(
        (
            await db.sorgu(
                "SELECT COALESCE(SUM(tutar), 0) AS toplam FROM cari_hareketler "
                "WHERE tenant_id = :t AND kaynak_tip = 'tahsilat' AND tip = 'alacak'"
            )
        )[0]["toplam"]
    )
    cek = _d(
        (
            await db.sorgu(
                """
                SELECT COALESCE(SUM(CASE WHEN ch.tip = 'borc' THEN ch.tutar ELSE -ch.tutar END), 0) AS toplam
                FROM cari_hareketler ch
                JOIN cek_hareketleri eh ON eh.id = ch.kaynak_id AND eh.tenant_id = ch.tenant_id
                JOIN cek_senetler cs ON cs.id = eh.cek_id AND cs.tenant_id = ch.tenant_id
                WHERE ch.tenant_id = :t
                  AND ch.kaynak_tip IN ('cek_giris', 'cek_karsiliksiz', 'cek_iptal')
                  AND cs.tur IN ('alinan_cek', 'alacak_senedi')
                """
            )
        )[0]["toplam"]
    )
    beklenen = satis - tahsilat + cek
    if bakiye != beklenen:
        return [
            f"{kod} hesabı bakiyesi {bakiye}, beklenen {beklenen} "
            f"(satış fişleri {satis} − tahsilatlar {tahsilat} + alınan çek hareketleri {cek})"
        ]
    return []


DENETIMLER = (
    denetim_fisler_dengeli,
    denetim_mizan_dengeli,
    denetim_cari_bakiye,
    denetim_stok,
    denetim_kdv,
    denetim_kasa_banka,
    denetim_muhasebe_120,
)


async def denetle(senaryo: Senaryo) -> list[str]:
    hatalar: list[str] = []
    async with Veritabani(senaryo.tenant_id) as db:
        for denetim in DENETIMLER:
            hatalar.extend(await denetim(senaryo, db))
    return hatalar


async def assert_tutarli(senaryo: Senaryo) -> None:
    hatalar = await denetle(senaryo)
    assert hatalar == [], "Muhasebe değişmezi ihlali:\n" + "\n".join(hatalar)
