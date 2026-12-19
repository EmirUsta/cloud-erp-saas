from __future__ import annotations

import random
import unicodedata
from decimal import Decimal

ILLER: tuple[tuple[str, str], ...] = (
    ("İstanbul", "Kadıköy"),
    ("Ankara", "Çankaya"),
    ("İzmir", "Bornova"),
    ("Bursa", "Nilüfer"),
    ("Konya", "Selçuklu"),
    ("Gaziantep", "Şahinbey"),
    ("Muğla", "Menteşe"),
    ("Eskişehir", "Tepebaşı"),
)

FIRMA_KOKLERI: tuple[str, ...] = (
    "Işık", "Çınar", "Gökçe", "Öztürk", "Şimşek", "Ünal", "Çelik", "Doğan", "Kılıç", "Ağaoğlu",
)

SEKTORLER: tuple[str, ...] = (
    "Elektrik", "Aydınlatma", "Tesisat", "Yapı Market", "Otomasyon", "Malzeme",
)

SAHIS_ADLARI: tuple[str, ...] = (
    "Mehmet", "Ayşe", "Ömer", "Gül", "İbrahim", "Özlem", "Çağla", "Ümit", "Şule", "Oğuz",
)

SAHIS_SOYADLARI: tuple[str, ...] = (
    "Yılmaz", "Şahin", "Çelik", "Öztürk", "Doğan", "Kılıç", "Ünal", "Aydın", "Gürbüz", "Işık",
)

SOKAKLAR: tuple[str, ...] = ("Gül", "Cumhuriyet", "Şehit Yüzbaşı", "İnönü", "Ömer Sami", "Çınar")

ELEKTRIK_KATALOG: tuple[dict, ...] = (
    {"kod": "KBL-NYM-3X25", "ad": "NYM 3x2,5 mm² Kablo", "birim": "metre", "kdv_orani": 20, "alis_fiyati": "18.90", "satis_fiyati": "24.50"},
    {"kod": "KBL-NYM-3X15", "ad": "NYM 3x1,5 mm² Kablo", "birim": "metre", "kdv_orani": 20, "alis_fiyati": "12.40", "satis_fiyati": "16.90"},
    {"kod": "SGR-OTM-16", "ad": "Sigortalı Otomat 16A", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "42.30", "satis_fiyati": "58.90"},
    {"kod": "PRZ-TPR-BYZ", "ad": "Topraklı Priz (Beyaz)", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "31.75", "satis_fiyati": "44.90"},
    {"kod": "LED-PNL-60", "ad": "LED Panel 60x60 40W", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "189.00", "satis_fiyati": "249.90"},
    {"kod": "KFR-12", "ad": "Kofre 12'li", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "145.50", "satis_fiyati": "199.00"},
    {"kod": "BNT-10", "ad": "Elektrik Bandı (10'lu kutu)", "birim": "kutu", "kdv_orani": 20, "alis_fiyati": "60.25", "satis_fiyati": "79.99"},
    {"kod": "KNL-40X25", "ad": "Kablo Kanalı 40x25", "birim": "metre", "kdv_orani": 20, "alis_fiyati": "11.20", "satis_fiyati": "15.75"},
    {"kod": "ALC-125", "ad": "Alçıpan 12,5 mm", "birim": "adet", "kdv_orani": 10, "alis_fiyati": "98.40", "satis_fiyati": "129.00"},
    {"kod": "IZO-BNT-5", "ad": "İzolasyon Bandı Siyah", "birim": "adet", "kdv_orani": 10, "alis_fiyati": "7.85", "satis_fiyati": "10.45"},
)

HIZMET_KALEMLERI: tuple[dict, ...] = (
    {"aciklama": "İşçilik - Elektrik montaj", "birim": "saat", "kdv_orani": 20, "birim_fiyat": "450.00"},
    {"aciklama": "Keşif ve proje hizmeti", "birim": "adet", "kdv_orani": 20, "birim_fiyat": "1500.00"},
    {"aciklama": "Aylık bakım sözleşmesi", "birim": "adet", "kdv_orani": 20, "birim_fiyat": "1250.00"},
)

MARKET_KATALOG: tuple[dict, ...] = (
    {"kod": "SUT-TAM-1L", "ad": "Tam Yağlı Süt 1 lt", "birim": "adet", "kdv_orani": 1, "alis_fiyati": "24.35", "satis_fiyati": "32.90"},
    {"kod": "EKM-SMN-250", "ad": "Ekmek (Somun) 250 gr", "birim": "adet", "kdv_orani": 1, "alis_fiyati": "6.10", "satis_fiyati": "8.25"},
    {"kod": "DTG-TOZ-3KG", "ad": "Toz Deterjan 3 kg", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "185.40", "satis_fiyati": "249.95"},
    {"kod": "CAY-1KG", "ad": "Çay 1 kg", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "142.00", "satis_fiyati": "189.90"},
)


def vkn_gecerli_mi(deger: str) -> bool:
    if len(deger) != 10 or not deger.isdigit():
        return False
    d = [int(c) for c in deger]
    toplam = 0
    for i in range(9):
        tmp = (d[i] + 9 - i) % 10
        agirlikli = (tmp * pow(2, 9 - i)) % 9
        if tmp != 0 and agirlikli == 0:
            agirlikli = 9
        toplam += agirlikli
    return (10 - toplam % 10) % 10 == d[9]


def tckn_gecerli_mi(deger: str) -> bool:
    if len(deger) != 11 or not deger.isdigit() or deger[0] == "0":
        return False
    d = [int(c) for c in deger]
    onuncu = ((d[0] + d[2] + d[4] + d[6] + d[8]) * 7 - (d[1] + d[3] + d[5] + d[7])) % 10
    if onuncu != d[9]:
        return False
    return sum(d[:10]) % 10 == d[10]


def ean13_gecerli_mi(deger: str) -> bool:
    if len(deger) != 13 or not deger.isdigit():
        return False
    d = [int(c) for c in deger]
    toplam = sum(d[i] * (1 if i % 2 == 0 else 3) for i in range(12))
    return (10 - toplam % 10) % 10 == d[12]


def _ascii_slug(metin: str) -> str:
    cevrim = metin.translate(str.maketrans("ığüşöçİĞÜŞÖÇ", "igusocIGUSOC"))
    normal = unicodedata.normalize("NFKD", cevrim).encode("ascii", "ignore").decode("ascii")
    return "".join(c for c in normal.lower() if c.isalnum())


class Uretici:
    def __init__(self, tohum: int):
        self.tohum = tohum
        self.r = random.Random(tohum)

    def vkn(self) -> str:
        d = [self.r.randint(0, 9) for _ in range(9)]
        toplam = 0
        for i in range(9):
            tmp = (d[i] + 9 - i) % 10
            agirlikli = (tmp * pow(2, 9 - i)) % 9
            if tmp != 0 and agirlikli == 0:
                agirlikli = 9
            toplam += agirlikli
        return "".join(map(str, d)) + str((10 - toplam % 10) % 10)

    def tckn(self) -> str:
        d = [self.r.randint(1, 9)] + [self.r.randint(0, 9) for _ in range(8)]
        d.append(((d[0] + d[2] + d[4] + d[6] + d[8]) * 7 - (d[1] + d[3] + d[5] + d[7])) % 10)
        d.append(sum(d) % 10)
        return "".join(map(str, d))

    def ean13(self) -> str:
        d = [self.r.randint(0, 9) for _ in range(12)]
        toplam = sum(d[i] * (1 if i % 2 == 0 else 3) for i in range(12))
        return "".join(map(str, d)) + str((10 - toplam % 10) % 10)

    def telefon(self) -> str:
        return "05" + "".join(str(self.r.randint(0, 9)) for _ in range(9))

    def posta_kodu(self) -> str:
        return f"{self.r.randint(10000, 99999)}"

    def kuruslu_tutar(self, alt: str = "1.00", ust: str = "5000.00") -> Decimal:
        alt_kurus = int(Decimal(alt) * 100)
        ust_kurus = int(Decimal(ust) * 100)
        return Decimal(self.r.randint(alt_kurus, ust_kurus)) / 100

    def il_ilce(self) -> tuple[str, str]:
        return self.r.choice(ILLER)

    def adres(self, il: str, ilce: str) -> str:
        sokak = self.r.choice(SOKAKLAR)
        return f"{sokak} Cad. No:{self.r.randint(1, 120)} D:{self.r.randint(1, 20)} {ilce}/{il}"

    def ltd_unvan(self) -> str:
        return f"{self.r.choice(FIRMA_KOKLERI)} {self.r.choice(SEKTORLER)} Ltd. Şti."

    def as_unvan(self) -> str:
        return f"{self.r.choice(FIRMA_KOKLERI)} {self.r.choice(SEKTORLER)} Sanayi ve Ticaret A.Ş."

    def sahis(self) -> tuple[str, str, str]:
        ad = self.r.choice(SAHIS_ADLARI)
        soyad = self.r.choice(SAHIS_SOYADLARI)
        return ad, soyad, f"{ad} {soyad} {self.r.choice(SEKTORLER)}"

    def cari_bilgisi(self, tip: str = "musteri", kimlik: str = "vkn") -> dict:
        il, ilce = self.il_ilce()
        ortak = {
            "tip": tip,
            "telefon": self.telefon(),
            "email": None,
            "adres": self.adres(il, ilce),
            "il": il,
            "ilce": ilce,
            "posta_kodu": self.posta_kodu(),
            "vergi_dairesi": f"{ilce} Vergi Dairesi",
            "ulke": "Türkiye",
        }
        if kimlik == "tckn":
            ad, soyad, unvan = self.sahis()
            ortak.update({"unvan": unvan, "ad": ad, "soyad": soyad, "vergi_no": self.tckn()})
        else:
            unvan = self.ltd_unvan() if self.r.random() < 0.5 else self.as_unvan()
            ortak.update({"unvan": unvan, "ad": None, "soyad": None, "vergi_no": self.vkn()})
        if kimlik == "yok":
            ortak["vergi_no"] = None
        ortak["email"] = f"{_ascii_slug(ortak['unvan'])}@example.com"
        return ortak

    def elektrik_urunleri(self, adet: int = 3) -> list[dict]:
        secilen = self.r.sample(list(ELEKTRIK_KATALOG), adet)
        return [dict(u) for u in secilen]

    def market_urunleri(self) -> list[dict]:
        return [dict(u, barkod=self.ean13()) for u in MARKET_KATALOG]

    def hizmet_kalemi(self) -> dict:
        return dict(self.r.choice(HIZMET_KALEMLERI))

    def satir_miktari(self) -> Decimal:
        return Decimal(self.r.randint(100, 2000)) / 100

    def yuvarlama_siniri_satiri(self) -> dict:
        return {"aciklama": "Yuvarlama sınırı", "miktar": "3.3333", "birim": "metre", "birim_fiyat": "12.345", "kdv_orani": 20}
