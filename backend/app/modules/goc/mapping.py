from __future__ import annotations

import re
from dataclasses import dataclass

_TR = str.maketrans("ıİğĞüÜşŞöÖçÇ", "iigguussoocc")

TURLER = ("cari", "stok", "acilis-bakiye")

ALIASES: dict[str, dict[str, set[str]]] = {
    "cari": {
        "unvan": {
            "unvan", "unvani", "firmaadi", "firmaunvani", "cariunvan", "cariunvani", "cariadi",
            "musteriadi", "hesapadi", "hesapunvani", "firma", "isim", "adsoyad", "adisoyadi",
        },
        "vergi_no": {
            "vergino", "vergisino", "vkn", "tckn", "verginumarasi", "vergikimlikno", "vergikimliknumarasi",
            "verginotckn", "vknvetckn", "vkntckn", "tcknvkn", "tcno", "tckimlikno", "tckimliknumarasi",
        },
        "tip": {"tip", "tur", "caritipi", "caritur", "hesaptipi", "cartipi"},
        "telefon": {"telefon", "tel", "telefonno", "telefonnumarasi", "gsm", "cep", "ceptelefonu"},
        "email": {"email", "eposta", "epostaadresi", "mail", "emailadresi", "mailadresi"},
        "adres": {"adres", "adresi", "acikadres"},
        "il": {"il", "sehir"},
        "ilce": {"ilce"},
        "vergi_dairesi": {"vergidairesi", "vd", "vergidairesiadi", "vergidairesiadi"},
        "ad": {"ad", "adi"},
        "soyad": {"soyad", "soyadi"},
    },
    "stok": {
        "kod": {"kod", "kodu", "urunkodu", "stokkodu", "sku", "malkodu"},
        "ad": {"ad", "adi", "urun", "urunadi", "stokadi", "malinadi", "urunaciklamasi"},
        "birim": {"birim", "birimi", "olcubirimi", "olcubirim"},
        "kdv_orani": {"kdvorani", "kdv", "kdvoran", "kdvyuzde", "kdvorani"},
        "alis_fiyati": {"alisfiyati", "alis", "alisbirimfiyati", "maliyet", "maliyetfiyati"},
        "satis_fiyati": {"satisfiyati", "satis", "listefiyati", "satisbirimfiyati"},
        "acilis_miktari": {"acilismiktari", "miktar", "stokmiktari", "mevcutmiktar", "acilisstogu", "mevcut"},
        "tip": {"tip", "tur", "turu", "tipi", "uruntipi", "uruntur"},
        "barkod": {"barkod", "barkodno", "barkodu", "ean", "ean13", "gtin"},
    },
    "acilis-bakiye": {
        "vergi_no": {
            "vergino", "vergisino", "vkn", "tckn", "verginumarasi", "vergikimlikno",
            "verginotckn", "vknvetckn", "vkntckn", "tcknvkn", "tcno",
        },
        "unvan": {
            "unvan", "unvani", "firmaadi", "firmaunvani", "cariunvan", "cariunvani", "cariadi",
            "musteriadi", "hesapadi", "hesapunvani", "firma", "isim",
        },
        "borc": {"borc", "borctutari", "borcbakiye", "borcbakiyesi", "borctl"},
        "alacak": {"alacak", "alacaktutari", "alacakbakiye", "alacakbakiyesi", "alacaktl"},
        "bakiye": {"bakiye", "bakiyetutari", "bakiyetl", "net", "netbakiye"},
        "aciklama": {"aciklama", "not"},
    },
}

BASLIKLAR: dict[str, list[tuple[str, str]]] = {
    "cari": [
        ("unvan", "Ünvan"), ("vergi_no", "Vergi No"), ("tip", "Tip"), ("telefon", "Telefon"),
        ("email", "E-posta"), ("adres", "Adres"), ("il", "İl"), ("ilce", "İlçe"),
        ("vergi_dairesi", "Vergi Dairesi"), ("ad", "Ad"), ("soyad", "Soyad"),
    ],
    "stok": [
        ("kod", "Kod"), ("ad", "Ad"), ("birim", "Birim"), ("kdv_orani", "KDV Oranı"),
        ("alis_fiyati", "Alış Fiyatı"), ("satis_fiyati", "Satış Fiyatı"), ("acilis_miktari", "Açılış Miktarı"),
    ],
    "acilis-bakiye": [
        ("vergi_no", "Vergi No"), ("unvan", "Ünvan"), ("borc", "Borç"), ("alacak", "Alacak"),
        ("bakiye", "Bakiye"),
    ],
}

ORNEK: dict[str, list[str]] = {
    "cari": ["ÖRNEK Ticaret A.Ş.", "1234567890", "musteri", "0212 555 00 00", "info@ornek.com", "Örnek Mah. 1. Sk.", "İstanbul", "Kadıköy", "Kadıköy VD", "", ""],
    "stok": ["ÖRNEK-001", "Örnek Ürün", "adet", "20", "10,50", "15,25", "100"],
    "acilis-bakiye": ["1234567890", "ÖRNEK Ticaret A.Ş.", "1.234,56", "", ""],
}

ZORUNLU: dict[str, tuple[str, ...]] = {
    "cari": ("unvan",),
    "stok": ("kod", "ad"),
    "acilis-bakiye": (),
}


OTOMATIK = "otomatik"


@dataclass(frozen=True)
class Profil:
    id: str
    ad: str
    aciklama: str
    program: bool
    ornek_dogrulandi: bool
    ek: dict[str, dict[str, tuple[str, ...]]]


PROFILLER: dict[str, Profil] = {
    "genel": Profil(
        id="genel",
        ad="Genel Excel/CSV",
        aciklama="Program adına özgü ek eşanlamlı yok; yalnızca genel başlık sözlüğü kullanılır.",
        program=False,
        ornek_dogrulandi=False,
        ek={},
    ),
    "parasut": Profil(
        id="parasut",
        ad="Paraşüt",
        aciklama="Paraşüt dışa aktarım başlıklarına ek eşanlamlılar. Gerçek örnek dosyayla doğrulanmadı.",
        program=True,
        ornek_dogrulandi=False,
        ek={
            "cari": {
                "unvan": ("Ticari Unvan", "Ticari Ünvan"),
                "vergi_no": ("Vergi Kimlik No", "Vergi Numarası"),
            },
            "stok": {"kod": ("Ürün Kodu",), "ad": ("Ürün Adı",), "birim": ("Birim Adı",)},
            "acilis-bakiye": {"unvan": ("Cari Unvanı",), "bakiye": ("Açılış Bakiyesi",)},
        },
    ),
    "logo": Profil(
        id="logo",
        ad="Logo (Go/Tiger)",
        aciklama="Logo Go/Tiger cari ve malzeme listesi başlıklarına ek eşanlamlılar. Gerçek örnek dosyayla doğrulanmadı.",
        program=True,
        ornek_dogrulandi=False,
        ek={
            "cari": {"unvan": ("Cari Ünvanı", "Cari Unvani"), "vergi_dairesi": ("Vergi Dairesi",)},
            "stok": {"kod": ("Malzeme Kodu", "Stok Kodu"), "ad": ("Malzeme Adı", "Stok Adı")},
        },
    ),
    "mikro": Profil(
        id="mikro",
        ad="Mikro",
        aciklama="Mikro kart listesi başlıklarına ek eşanlamlılar. Gerçek örnek dosyayla doğrulanmadı.",
        program=True,
        ornek_dogrulandi=False,
        ek={
            "cari": {"unvan": ("Kart Ünvanı", "Kart Unvani"), "vergi_no": ("Kart Vergi No",)},
            "stok": {"kod": ("Stok Kart Kodu", "Kart Kodu"), "ad": ("Kart Adı",)},
        },
    ),
    "zirve": Profil(
        id="zirve",
        ad="Zirve",
        aciklama="Zirve dışa aktarım başlıklarına ek eşanlamlılar. Gerçek örnek dosyayla doğrulanmadı.",
        program=True,
        ornek_dogrulandi=False,
        ek={
            "cari": {"unvan": ("Cari Hesap Unvanı", "Hesap Unvanı")},
            "stok": {"kod": ("Malzeme Kodu",), "ad": ("Malzeme Adı",)},
            "acilis-bakiye": {"unvan": ("Hesap Unvanı",), "bakiye": ("Hesap Bakiyesi",)},
        },
    ),
    "luca": Profil(
        id="luca",
        ad="Luca",
        aciklama="Luca dışa aktarım başlıklarına ek eşanlamlılar. Gerçek örnek dosyayla doğrulanmadı.",
        program=True,
        ornek_dogrulandi=False,
        ek={
            "cari": {"unvan": ("Hesap Adı",), "vergi_no": ("Vergi Kimlik Numarası",)},
            "acilis-bakiye": {
                "unvan": ("Hesap Adı",),
                "bakiye": ("Hesap Bakiyesi",),
                "vergi_no": ("Vergi Kimlik Numarası",),
            },
        },
    ),
}


def register_alias(tur: str, alan: str, *basliklar: str) -> None:
    ALIASES[tur].setdefault(alan, set()).update(normalize(b) for b in basliklar)


def normalize(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s).translate(_TR).lower())


def alan_secenekleri(tur: str) -> dict[str, str]:
    return dict(BASLIKLAR[tur])


def sozluk(tur: str, profil: str) -> dict[str, set[str]]:
    birlesik: dict[str, set[str]] = {alan: set(adlar) for alan, adlar in ALIASES[tur].items()}
    for alan, adlar in PROFILLER[profil].ek.get(tur, {}).items():
        birlesik.setdefault(alan, set()).update(normalize(a) for a in adlar)
    return birlesik


def eslestir(tur: str, basliklar: list[str | None], profil: str = "genel") -> tuple[dict[int, str], list[str]]:
    ters: dict[str, str] = {}
    for alan, adlar in sozluk(tur, profil).items():
        for ad in adlar:
            ters[normalize(ad)] = alan
    for alan, baslik in BASLIKLAR[tur]:
        ters[normalize(baslik)] = alan
        ters[normalize(alan)] = alan
    esle: dict[int, str] = {}
    kullanilan: set[str] = set()
    eslesmeyen: list[str] = []
    for i, b in enumerate(basliklar):
        if b is None or not str(b).strip():
            continue
        alan = ters.get(normalize(b))
        if alan is None or alan in kullanilan:
            eslesmeyen.append(str(b))
            continue
        esle[i] = alan
        kullanilan.add(alan)
    return esle, eslesmeyen
