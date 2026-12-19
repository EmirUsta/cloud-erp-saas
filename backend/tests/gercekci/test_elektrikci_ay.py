from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from tests.conftest import musavir_eposta_dogrula
from tests.gercekci.degismezler import Veritabani, assert_tutarli
from tests.gercekci.surucu import Senaryo
from tests.gercekci.veri import ELEKTRIK_KATALOG

TOHUM = 20261001
KURUS = Decimal("0.01")
YUZ = Decimal(100)
SIFIR = Decimal(0)
ISTANBUL = ZoneInfo("Europe/Istanbul")

EK_MALZEME = (
    {"kod": "OZT-YKB-2X25", "ad": "Yassı Kablo 2x2,5 mm²", "birim": "metre", "kdv_orani": 20, "alis_fiyati": "13.80", "satis_fiyati": "18.50"},
    {"kod": "OZT-DMR-TEK", "ad": "Dimmer Anahtar Tek Kanal", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "236.40", "satis_fiyati": "309.00"},
    {"kod": "OZT-TPR-CBK", "ad": "Topraklama Çubuğu 1,5 m", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "98.75", "satis_fiyati": "129.50"},
    {"kod": "OZT-KPB-6MM", "ad": "Kablo Pabucu 6 mm² (100'lü)", "birim": "paket", "kdv_orani": 20, "alis_fiyati": "64.30", "satis_fiyati": "84.00"},
    {"kod": "OZT-KBG-200", "ad": "Kablo Bağı 200 mm (100'lü)", "birim": "paket", "kdv_orani": 20, "alis_fiyati": "22.50", "satis_fiyati": "31.25"},
    {"kod": "OZT-SPT-7W", "ad": "Spot Armatür 7W Beyaz", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "58.40", "satis_fiyati": "79.90"},
    {"kod": "OZT-TSR-25A", "ad": "Termik Şalter 25A", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "154.20", "satis_fiyati": "199.00"},
    {"kod": "OZT-KAK-40", "ad": "Kaçak Akım Rölesi 40A 30mA", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "689.00", "satis_fiyati": "899.00"},
    {"kod": "OZT-DYS-E27", "ad": "Duy E27 Porselen", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "18.90", "satis_fiyati": "27.50"},
    {"kod": "OZT-FLR-2X36", "ad": "Floresan Armatür 2x36W", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "412.30", "satis_fiyati": "549.00"},
    {"kod": "OZT-PRZ-CFT", "ad": "Priz Topraklı Çift Girişli", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "49.60", "satis_fiyati": "67.90"},
    {"kod": "OZT-PRJ-50W", "ad": "LED Projektör 50W", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "287.50", "satis_fiyati": "369.00"},
    {"kod": "OZT-PNK-PKP", "ad": "Pano Kapağı Şeffaf 300x400", "birim": "adet", "kdv_orani": 10, "alis_fiyati": "325.00", "satis_fiyati": "412.50"},
    {"kod": "OZT-KNL-KPK", "ad": "Kanal Kapağı 40x25 (2 m)", "birim": "adet", "kdv_orani": 10, "alis_fiyati": "36.80", "satis_fiyati": "49.75"},
    {"kod": "OZT-SGR-TOP", "ad": "Sigorta Topuzu 16A", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "9.45", "satis_fiyati": "13.90"},
)

HIZMETLER = (
    {"kod": "OZT-HZM-ISC", "ad": "İşçilik - Elektrik montaj (saat)", "birim": "saat", "kdv_orani": 20, "alis_fiyati": "450.00", "satis_fiyati": "450.00"},
    {"kod": "OZT-HZM-KSF", "ad": "Keşif ve proje hizmeti", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "1500.00", "satis_fiyati": "1500.00"},
    {"kod": "OZT-HZM-ARZ", "ad": "Arıza servis çağrısı", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "850.00", "satis_fiyati": "850.00"},
)

ALIS_A = {
    "KBL-NYM-3X25": "400", "KBL-NYM-3X15": "300", "SGR-OTM-16": "60", "PRZ-TPR-BYZ": "80",
    "LED-PNL-60": "30", "KFR-12": "20", "BNT-10": "50", "KNL-40X25": "120", "ALC-125": "40",
    "IZO-BNT-5": "100", "OZT-YKB-2X25": "200", "OZT-DMR-TEK": "25",
}

ALIS_B = {
    "OZT-TPR-CBK": "30", "OZT-KPB-6MM": "40", "OZT-KBG-200": "60", "OZT-SPT-7W": "50",
    "OZT-TSR-25A": "45", "OZT-KAK-40": "12", "OZT-DYS-E27": "90", "OZT-FLR-2X36": "14",
    "OZT-PRZ-CFT": "70", "OZT-PRJ-50W": "16", "OZT-PNK-PKP": "18", "OZT-KNL-KPK": "60",
    "OZT-SGR-TOP": "500",
}


def ekim(gun: int) -> date:
    return date(2026, 10, gun)


def gelecek_gecerlilik() -> date:
    return date.today() + timedelta(days=365)


def _kur(deger: Decimal) -> Decimal:
    return deger.quantize(KURUS, rounding=ROUND_HALF_UP)


def _kalem(urun: dict, miktar: str, fiyat: str | None = None, kdv: int | None = None, iskonto: str | None = None, aciklama: str | None = None, birim: str | None = None) -> dict:
    kalem: dict = {
        "urun": urun,
        "miktar": miktar,
        "birim_fiyat": fiyat if fiyat is not None else str(urun["satis_fiyati"]),
        "kdv_orani": kdv if kdv is not None else int(urun["kdv_orani"]),
    }
    if iskonto is not None:
        kalem["iskonto_yuzde"] = iskonto
    if aciklama is not None:
        kalem["aciklama"] = aciklama
    if birim is not None:
        kalem["birim"] = birim
    return kalem


def _tk(aciklama: str, miktar: str, fiyat: str, kdv: int, birim: str = "adet", iskonto: str | None = None) -> dict:
    return {
        "aciklama": aciklama,
        "miktar": miktar,
        "birim": birim,
        "birim_fiyat": fiyat,
        "kdv_orani": kdv,
        "iskonto_orani": iskonto,
    }


def _beklenen(satirlar: list[dict], tevkifat: tuple[int, int] | None = None) -> dict:
    matrah = kdv = tevk = SIFIR
    for k in satirlar:
        miktar = Decimal(str(k["miktar"]))
        brut = _kur(miktar * Decimal(str(k["birim_fiyat"])))
        isk = Decimal(str(k.get("iskonto_yuzde") or k.get("iskonto_orani") or 0))
        iskonto_tutar = _kur(brut * isk / YUZ) if isk else SIFIR
        satir_matrah = brut - iskonto_tutar
        satir_kdv = _kur(satir_matrah * Decimal(k["kdv_orani"]) / YUZ)
        matrah += satir_matrah
        kdv += satir_kdv
        if tevkifat is not None:
            pay, payda = tevkifat
            tevk += _kur(satir_kdv * Decimal(pay) / Decimal(payda))
    return {"matrah": matrah, "kdv": kdv, "tevkifat": tevk, "genel": matrah + kdv - tevk}


def _esit(gercek, beklenen, mesaj: str) -> None:
    assert gercek == beklenen, f"{mesaj}: gözlenen {gercek}, beklenen {beklenen} [tohum={TOHUM}]"


async def _tutarli(s: Senaryo, asama: str) -> None:
    try:
        await assert_tutarli(s)
    except AssertionError as hata:
        raise AssertionError(f"{asama} [tohum={TOHUM}] {hata}") from None


async def _stok_esit(s: Senaryo, M: dict, beklenen_stok: dict[str, Decimal], asama: str) -> None:
    api = {str(b["urun_id"]): Decimal(str(b["bakiye"])) for b in await s.get("/api/stok/bakiyeler")}
    for kod, beklenen in beklenen_stok.items():
        gercek = api.get(str(M[kod]["id"]), SIFIR)
        _esit(gercek, beklenen, f"{asama} ürün {kod} stok")
        assert gercek >= 0, f"{asama} ürün {kod} negatif stok {gercek} [tohum={TOHUM}]"


async def _musavir_hazirla(s: Senaryo) -> tuple[str, dict]:
    email = f"muhasebeci.{uuid.uuid4().hex[:10]}@example.com"
    r = await s.client.post(
        "/api/musavir/auth/register",
        json={"email": email, "password": "supersecret1", "ad": "Mali Müşavir"},
    )
    assert r.status_code == 201, f"{r.text} [tohum={TOHUM}]"
    await musavir_eposta_dogrula(email)
    giris = await s.client.post("/api/musavir/auth/login", json={"email": email, "password": "supersecret1"})
    assert giris.status_code == 200, f"{giris.text} [tohum={TOHUM}]"
    s.client.cookies.clear()
    return email, {"Authorization": f"Bearer {giris.json()['access_token']}"}


async def _vadesi_gecen_beklenen(db: Veritabani, bugun: date) -> dict[str, Decimal]:
    bakiye = {
        str(r["cari_id"]): Decimal(str(r["bakiye"]))
        for r in await db.sorgu(
            "SELECT cari_id, SUM(CASE WHEN tip = 'borc' THEN tutar ELSE -tutar END) AS bakiye "
            "FROM cari_hareketler WHERE tenant_id = :t GROUP BY cari_id"
        )
    }
    faturalar: dict[str, list[dict]] = {}
    for r in await db.sorgu(
        "SELECT cari_id, id, vade_tarihi, COALESCE(genel_toplam_tl, genel_toplam) AS toplam FROM faturalar "
        "WHERE tenant_id = :t AND durum = 'onayli' AND tip = 'satis' "
        "ORDER BY cari_id, tarih DESC, created_at DESC, id DESC"
    ):
        faturalar.setdefault(str(r["cari_id"]), []).append(r)
    sonuc: dict[str, Decimal] = {}
    for cid, b in bakiye.items():
        if b <= 0:
            continue
        kalan = b
        gecikmis = SIFIR
        for f in faturalar.get(cid, []):
            if kalan <= 0:
                break
            pay = min(Decimal(str(f["toplam"])), kalan)
            kalan -= pay
            if pay > 0 and f["vade_tarihi"] is not None and f["vade_tarihi"] < bugun:
                gecikmis += pay
        if gecikmis > 0:
            sonuc[cid] = _kur(gecikmis)
    return sonuc


def _tr_tutar(deger: str) -> str:
    return f"{Decimal(deger):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


async def test_ozturk_elektrik_ekim_ayi(yeni_senaryo):
    s = await yeni_senaryo("ozturk", tohum=TOHUM)
    u = s.u

    kasa = await s.kasa_hesap("Öztürk Elektrik Kasa")
    banka = await s.kasa_hesap("Garanti BBVA Ticari", tip="banka", iban="TR330006100519786457841326")

    malzemeler = [await s.urun_ekle(x, barkod=u.ean13()) for x in (*ELEKTRIK_KATALOG, *EK_MALZEME)]
    hizmetler = [await s.urun_ekle(x, tip="hizmet") for x in HIZMETLER]
    M = {x["kod"]: x for x in malzemeler}
    H = {x["kod"]: x for x in hizmetler}
    assert len(M) == 25 and len(H) == 3, f"ürün sayısı [tohum={TOHUM}]"

    bireysel = [await s.cari_ekle("musteri", "tckn") for _ in range(6)]
    kurumsal = [await s.cari_ekle("musteri", "vkn") for _ in range(5)]
    kamu = await s.cari_ekle("musteri", "vkn", unvan="Kadıköy Belediye Başkanlığı")
    tedarikciler = [
        await s.cari_ekle("tedarikci", "vkn"),
        await s.cari_ekle("tedarikci", "tckn"),
        await s.cari_ekle("tedarikci", "vkn"),
    ]
    assert len(bireysel) + len(kurumsal) + 1 == 12 and len(tedarikciler) == 3

    beklenen_stok: dict[str, Decimal] = {kod: SIFIR for kod in M}
    fatura_beklenenler: list[tuple[dict, dict]] = []

    alis_a = await s.alis_faturasi(
        tedarikciler[0],
        [_kalem(M[k], q, fiyat=str(M[k]["alis_fiyati"])) for k, q in ALIS_A.items()],
        tarih=ekim(2),
    )
    for k, q in ALIS_A.items():
        beklenen_stok[k] += Decimal(q)
    alis_b = await s.alis_faturasi(
        tedarikciler[1],
        [_kalem(M[k], q, fiyat=str(M[k]["alis_fiyati"])) for k, q in ALIS_B.items()],
        tarih=ekim(9),
    )
    for k, q in ALIS_B.items():
        beklenen_stok[k] += Decimal(q)
    _esit(alis_a["durum"], "onayli", "alış A durumu")
    _esit(alis_b["durum"], "onayli", "alış B durumu")
    await _tutarli(s, "alış faturaları sonrası")
    await _stok_esit(s, M, beklenen_stok, "alış sonrası")

    teklif_kabul = [
        (bireysel[1], [
            _tk("Pano montajı işçiliği", "8", "450.00", 20, "saat"),
            _tk("NYM 3x2,5 kablo çekimi", "60", "24.50", 20, "metre"),
            _tk("Priz montajı", "12", "44.90", 20, iskonto="5"),
        ], ekim(1)),
        (bireysel[4], [
            _tk("Keşif ve proje hizmeti", "1", "1500.00", 20),
            _tk("Aydınlatma armatürü montajı", "14", "61.35", 20),
            _tk("Alçıpan kesim ve tavan işçiliği", "3.3333", "12.345", 10, "metre"),
        ], ekim(4)),
        (kurumsal[0], [
            _tk("Topraklama tesisi", "1", "2875.50", 20),
            _tk("Sigorta kutusu montajı", "2", "312.40", 20),
        ], ekim(5)),
        (kurumsal[2], [
            _tk("LED panel değişimi", "10", "249.90", 20, iskonto="7.5"),
            _tk("Elektrik işçiliği", "5", "450.00", 20, "saat"),
        ], ekim(7)),
        (bireysel[5], [
            _tk("Kablo kanalı ve kofre montajı", "1", "1199.99", 20),
            _tk("Aylık bakım sözleşmesi", "1", "1250.00", 20),
        ], ekim(8)),
    ]
    teklif_ret = [
        (kurumsal[3], [_tk("Otomat tablosu", "2", "1850.00", 20)], ekim(3)),
        (bireysel[2], [_tk("Spot armatür", "6", "79.90", 20)], ekim(3)),
    ]
    teklif_sure = (kurumsal[4], [_tk("Bina topraklama ölçümü", "1", "640.00", 20)], ekim(2), ekim(9))

    kabul_kayitlari = []
    for cari, satirlar, tarih in teklif_kabul:
        teklif = await s.teklif_olustur(cari, satirlar, tarih, gelecek_gecerlilik())
        await s.teklif_islem(teklif, "gonder")
        await s.teklif_islem(teklif, "kabul")
        kabul_kayitlari.append((teklif, satirlar))
    for cari, satirlar, tarih in teklif_ret:
        teklif = await s.teklif_olustur(cari, satirlar, tarih, gelecek_gecerlilik())
        await s.teklif_islem(teklif, "gonder")
        reddedilen = (await s.teklif_islem(teklif, "ret")).json()
        _esit(reddedilen["durum"], "ret", "reddedilen teklif durumu")
    sure_cari, sure_satirlar, sure_tarih, sure_gecerlilik = teklif_sure
    sure_teklif = await s.teklif_olustur(sure_cari, sure_satirlar, sure_tarih, sure_gecerlilik)
    await s.teklif_islem(sure_teklif, "gonder")
    await s.teklif_islem(sure_teklif, "kabul", beklenen=(422,))
    sure_durum = await s.get(f"/api/teklif/{sure_teklif['id']}")
    _esit(sure_durum["durum"], "gonderildi", "süresi dolan teklif durumu")

    for teklif, satirlar in kabul_kayitlari:
        t_son = await s.teklif_faturala(teklif)
        _esit(t_son["durum"], "faturalandi", "faturalanan teklif durumu")
        f_onayli = await s.taslak_onayla(await s.fatura_getir(t_son["fatura_id"]))
        beklenen = _beklenen(satirlar)
        _esit(Decimal(f_onayli["matrah"]), beklenen["matrah"], "teklif faturası matrah")
        _esit(Decimal(f_onayli["kdv_toplam"]), beklenen["kdv"], "teklif faturası KDV")
        _esit(Decimal(f_onayli["genel_toplam"]), beklenen["genel"], "teklif faturası genel toplam")
        _esit(Decimal(t_son["genel_toplam"]), Decimal(f_onayli["genel_toplam"]), "teklif-fatura genel toplam birebir")
        _esit(Decimal(t_son["kdv_toplam"]), Decimal(f_onayli["kdv_toplam"]), "teklif-fatura KDV birebir")
        for ts, fs in zip(sorted(t_son["satirlar"], key=lambda x: x["sira"]), sorted(f_onayli["satirlar"], key=lambda x: x["sira"])):
            _esit(Decimal(ts["toplam"]), Decimal(fs["toplam"]), f"teklif satır {ts['sira']} toplam birebir")
            _esit(Decimal(ts["kdv_tutar"]), Decimal(fs["kdv_tutar"]), f"teklif satır {ts['sira']} KDV birebir")
        fatura_beklenenler.append((f_onayli, beklenen))
    await _tutarli(s, "teklif faturaları sonrası")

    k1 = [_kalem(M["KBL-NYM-3X25"], "12.5"), _kalem(M["SGR-OTM-16"], "4"), _kalem(H["OZT-HZM-ISC"], "6"), _kalem(M["ALC-125"], "3")]
    k2 = [
        _kalem(M["OZT-YKB-2X25"], "10", iskonto="10"),
        _kalem(M["PRZ-TPR-BYZ"], "2", iskonto="10"),
        _kalem(H["OZT-HZM-KSF"], "1"),
        _kalem(M["IZO-BNT-5"], "6"),
    ]
    k3 = [_kalem(M["LED-PNL-60"], "5"), _kalem(M["OZT-FLR-2X36"], "3"), _kalem(H["OZT-HZM-ISC"], "12")]
    yuvarlama = u.yuvarlama_siniri_satiri()
    k4 = [
        yuvarlama,
        dict(yuvarlama),
        {"aciklama": "Kablo yuvarlama (birim 0,005 TL)", "miktar": "1", "birim": "metre", "birim_fiyat": "0.005", "kdv_orani": 10},
        _kalem(M["KBL-NYM-3X15"], "2.5"),
    ]
    k5 = [_kalem(M["OZT-KAK-40"], "1"), _kalem(M["OZT-PRZ-CFT"], "2"), _kalem(H["OZT-HZM-ARZ"], "1")]
    k6 = [
        _kalem(M["KFR-12"], "4"),
        _kalem(M["BNT-10"], "3"),
        _kalem(M["OZT-KNL-KPK"], "10"),
        _kalem(H["OZT-HZM-ISC"], "4.5"),
        _kalem(M["OZT-PNK-PKP"], "1"),
    ]
    tevk_kamu = (4, 10)

    s1 = await s.satis_faturasi(bireysel[0], k1, vade_gun=7, tarih=ekim(3))
    s2 = await s.satis_faturasi(kurumsal[0], k2, vade_gun=5, tarih=ekim(6))
    s3 = await s.satis_faturasi(kamu, k3, vade_gun=45, tevkifat={"kodu": "601", "pay": 4, "payda": 10}, tarih=ekim(9))
    s4 = await s.satis_faturasi(bireysel[3], k4, vade_gun=30, tarih=ekim(16))
    s5 = await s.satis_faturasi(kurumsal[3], k5, vade_gun=15, tarih=ekim(20))
    s6 = await s.satis_faturasi(kurumsal[1], k6, vade_gun=30, tarih=ekim(24))

    for fatura, kalemler, tevk in (
        (s1, k1, None), (s2, k2, None), (s3, k3, tevk_kamu), (s4, k4, None), (s5, k5, None), (s6, k6, None),
    ):
        beklenen = _beklenen(kalemler, tevk)
        _esit(Decimal(fatura["matrah"]), beklenen["matrah"], f"satış {fatura['id']} matrah")
        _esit(Decimal(fatura["kdv_toplam"]), beklenen["kdv"], f"satış {fatura['id']} KDV")
        _esit(Decimal(fatura["tevkifat_toplam"]), beklenen["tevkifat"], f"satış {fatura['id']} tevkifat")
        _esit(Decimal(fatura["genel_toplam"]), beklenen["genel"], f"satış {fatura['id']} genel toplam")
    for fatura, kalemler, tevk in ((s1, k1, None), (s2, k2, None), (s3, k3, tevk_kamu), (s4, k4, None), (s6, k6, None)):
        fatura_beklenenler.append((fatura, _beklenen(kalemler, tevk)))
    for kalemler in (k1, k2, k3, k4, k6):
        for kalem in kalemler:
            if "urun" in kalem and kalem["urun"]["kod"] in beklenen_stok:
                beklenen_stok[kalem["urun"]["kod"]] -= Decimal(str(kalem["miktar"]))

    iptal = await s.fatura_iptal(s5)
    _esit(iptal["durum"], "iptal", "iptal edilen fatura durumu")
    await _tutarli(s, "satış faturaları ve iptal sonrası")
    await _stok_esit(s, M, beklenen_stok, "satış sonrası")

    await s.tahsilat(bireysel[0], "300.00", kasa, tarih=ekim(8), aciklama="Kısmi nakit tahsilat")
    await s.tahsilat(kurumsal[0], "1000.00", kasa, tarih=ekim(12), aciklama="Nakit tahsilat")
    await s.tahsilat(bireysel[0], "400.00", kasa, tarih=ekim(22), aciklama="Geç ödeme")
    await s.odeme(tedarikciler[0], "500.00", kasa, tarih=ekim(11), aciklama="Nakit tedarikçi ödemesi")

    cek = await s.cek_al(bireysel[4], "1500.00", date(2026, 11, 30), "CK-2026-1044", "Akbank", tarih=ekim(15))
    ciro = await s.cek_ciro(cek, tedarikciler[1], ekim(22))
    _esit(ciro["durum"], "ciro_edildi", "çek ciro durumu")
    await _tutarli(s, "tahsilat, ödeme ve çek sonrası")

    ekstre_satirlari = [
        (ekim(5), bireysel[0], "1200.00", "DKN-1005-001"),
        (ekim(14), kurumsal[0], "2875.50", "DKN-1014-002"),
        (ekim(17), bireysel[5], "999.99", "DKN-1017-003"),
        (ekim(19), kamu, "3000.00", "DKN-1019-004"),
        (ekim(25), tedarikciler[0], "-2500.00", "DKN-1025-005"),
        (ekim(26), kurumsal[1], "1800.00", "DKN-1026-006"),
    ]
    bilinmeyen = [
        (ekim(27), "7420.00", "HAVALE GELEN ISIM BELIRSIZ", "DKN-1027-007"),
        (ekim(31), "-12.50", "KOMISYON KESINTISI", "DKN-1031-008"),
    ]
    csv_satirlari = ["Tarih;Açıklama;Tutar;Referans"]
    for tarih, cari, tutar, ref in ekstre_satirlari:
        etiket = "VKN" if len(cari["vergi_no"]) == 10 else "TCKN"
        yon = "EFT GİDEN" if Decimal(tutar) < 0 else "HAVALE"
        csv_satirlari.append(f"{tarih:%d.%m.%Y};{yon} {cari['unvan']} {etiket} {cari['vergi_no']};{_tr_tutar(tutar)};{ref}")
    for tarih, tutar, aciklama, ref in bilinmeyen:
        csv_satirlari.append(f"{tarih:%d.%m.%Y};{aciklama};{_tr_tutar(tutar)};{ref}")
    csv_metin = "\n".join(csv_satirlari) + "\n"
    toplam_satir = len(ekstre_satirlari) + len(bilinmeyen)

    sonuc = await s.banka_ekstresi_yukle(banka, csv_metin, "ekstre_ekim_2026.csv")
    _esit(sonuc["toplam_satir"], toplam_satir, "ekstre toplam satır")
    _esit(sonuc["eklenen"], toplam_satir, "ekstre eklenen satır")
    _esit(sonuc["mukerrer_atlanan"], 0, "ekstre mükerrer atlanan")
    tekrar = await s.istek(
        "POST",
        f"/api/banka/ekstre/{banka['id']}",
        beklenen=(409,),
        files={"dosya": ("ekstre_ekim_2026.csv", csv_metin.encode("utf-8"), "text/csv")},
    )
    _esit(tekrar.status_code, 409, "aynı ekstrenin tekrar yüklenmesi")

    satirlar_db = {r["referans"]: r for r in await s.banka_satirlari(banka)}
    for tarih, cari, tutar, ref in ekstre_satirlari:
        satir = satirlar_db[ref]
        _esit(satir["onerilen_cari_id"], cari["id"], f"ekstre {ref} önerilen cari")
        _esit(Decimal(satir["tutar"]), Decimal(tutar), f"ekstre {ref} tutar")

    toplu = await s.banka_toplu_onayla("90", banka)
    assert toplu["onaylanan"] + toplu["basarisiz"] == len(toplu["sonuclar"]), f"toplu onay sayımı [tohum={TOHUM}]"
    for tarih, cari, tutar, ref in ekstre_satirlari:
        guncel = {r["referans"]: r for r in await s.banka_satirlari(banka)}[ref]
        if guncel["durum"] == "bekliyor":
            await s.banka_satir_onayla(guncel["id"], cari)
    for tarih, tutar, aciklama, ref in bilinmeyen:
        guncel = {r["referans"]: r for r in await s.banka_satirlari(banka)}[ref]
        if guncel["durum"] == "bekliyor":
            await s.banka_satir_yoksay(guncel["id"])
    son_satirlar = {r["referans"]: r for r in await s.banka_satirlari(banka)}
    for tarih, cari, tutar, ref in ekstre_satirlari:
        _esit(son_satirlar[ref]["durum"], "eslesti", f"ekstre {ref} son durum")
        assert son_satirlar[ref]["kasa_hareket_id"] is not None, f"ekstre {ref} kasa hareketi yok [tohum={TOHUM}]"
    for tarih, tutar, aciklama, ref in bilinmeyen:
        _esit(son_satirlar[ref]["durum"], "yok_sayildi", f"ekstre {ref} son durum")
    await _tutarli(s, "banka ekstresi onayı sonrası")

    kamu_bakiye = Decimal(str((await s.get(f"/api/cari-hareket/bakiye/{kamu['id']}"))["bakiye"]))
    s3_beklenen = _beklenen(k3, tevk_kamu)
    _esit(kamu_bakiye, s3_beklenen["genel"] - Decimal("3000.00"), "kamu cari bakiyesi (genel toplam − tevkifat − tahsilat)")
    _esit(s3_beklenen["genel"] - s3_beklenen["tevkifat"], Decimal(s3["genel_toplam"]) - Decimal(s3["tevkifat_toplam"]), "tevkifatlı fatura alacağı = genel − tevkifat")

    bugun = datetime.now(ISTANBUL).date()
    async with Veritabani(s.tenant_id) as db:
        beklenen_vade = await _vadesi_gecen_beklenen(db, bugun)
    api_vade = await s.vadesi_gecenler()
    api_map = {o["cari_id"]: Decimal(str(o["toplam_gecikmis"])) for o in api_vade["ogeler"]}
    _esit(api_map, beklenen_vade, "vadesi geçen alacaklar listesi")

    kdv_beklenen = SIFIR
    tevk_beklenen = SIFIR
    for fatura, beklenen in fatura_beklenenler:
        tarih = date.fromisoformat(fatura["tarih"])
        if tarih.year == 2026 and tarih.month == 10:
            kdv_beklenen += beklenen["kdv"]
            tevk_beklenen += beklenen["tevkifat"]
    ozet = (await s.kdv_beyan(2026, 10))["ozet"]
    _esit(Decimal(str(ozet["satis_kdv_toplam"])), kdv_beklenen, "KDV beyan satış KDV toplamı")
    _esit(Decimal(str(ozet["satis_tevkif_toplam"])), tevk_beklenen, "KDV beyan tevkifat toplamı")
    _esit(Decimal(str(ozet["hesaplanan_kdv"])), kdv_beklenen - tevk_beklenen, "KDV beyan hesaplanan KDV")

    musavir_email, musavir_headers = await _musavir_hazirla(s)
    musavir_erisim = await s.musavir_bagla(musavir_email, musavir_headers)
    r = await s.client.get("/api/muhasebe/mizan", params={"tum": "true"}, headers=musavir_erisim)
    assert r.status_code == 200, f"müşavir mizan okuma {r.status_code}: {r.text} [tohum={TOHUM}]"
    musavir_mizan = r.json()
    tenant_mizan = await s.mizan(tum=True)
    assert musavir_mizan["dengeli"] is True, f"müşavir mizan dengesiz [tohum={TOHUM}]"
    _esit(musavir_mizan["toplam"]["donem_borc"], tenant_mizan["toplam"]["donem_borc"], "müşavir mizan borç toplamı")
    _esit(musavir_mizan["toplam"]["donem_alacak"], tenant_mizan["toplam"]["donem_alacak"], "müşavir mizan alacak toplamı")

    async with Veritabani(s.tenant_id) as db:
        hizmet_hareket = await db.sorgu(
            "SELECT COUNT(*) AS adet FROM stok_hareketleri h JOIN urunler u ON u.id = h.urun_id AND u.tenant_id = h.tenant_id "
            "WHERE h.tenant_id = :t AND u.tip = 'hizmet'"
        )
    _esit(int(hizmet_hareket[0]["adet"]), 0, "hizmet ürünlerinde stok hareketi sayısı")

    await _tutarli(s, "ay sonu")


async def test_teklif_malzeme_satiri_stok_dusurur(yeni_senaryo):
    s = await yeni_senaryo("teklifstok", tohum=20261002)
    c = await s.cari_ekle("musteri", "vkn")
    kablo = await s.urun_ekle(ELEKTRIK_KATALOG[0])
    await s.stok_giris(kablo, "100")
    teklif = (
        await s.istek(
            "POST",
            "/api/teklif",
            beklenen=(201,),
            json={
                "cari_id": c["id"],
                "tarih": ekim(2).isoformat(),
                "gecerlilik_tarihi": gelecek_gecerlilik().isoformat(),
                "satirlar": [
                    {
                        "urun_id": kablo["id"],
                        "aciklama": kablo["ad"],
                        "miktar": "10",
                        "birim": "metre",
                        "birim_fiyat": "24.50",
                        "kdv_orani": 20,
                    }
                ],
            },
        )
    ).json()
    await s.teklif_islem(teklif, "gonder")
    await s.teklif_islem(teklif, "kabul")
    t_son = await s.teklif_faturala(teklif)
    await s.taslak_onayla(await s.fatura_getir(t_son["fatura_id"]))
    await _tutarli(s, "teklif malzeme faturası sonrası")
    bakiye = await s.get(f"/api/stok/{kablo['id']}/bakiye")
    assert Decimal(str(bakiye["bakiye"])) == Decimal("90"), (
        f"teklif malzeme satırı stok düşürmedi: bakiye {bakiye['bakiye']}, beklenen 90 [tohum=20261002]"
    )
