from __future__ import annotations

SABLON_SURUM = "tdhp-ana-altkume-1"

SABLON_META: dict[str, object] = {
    "surum": SABLON_SURUM,
    "kapsam": "Tek Duzen Hesap Plani ana hesap alt kumesi",
    "dogrulandi": False,
    "uyari": (
        "Bu sablon resmi Tek Duzen Hesap Plani'nin ana hesaplarindan olusan bir alt kumedir; "
        "resmi TDHP ile eksiksiz ve birebir uyumlu oldugu garanti edilmez. "
        "Kullanima almadan once mali musavirce dogrulanmalidir."
    ),
}

SABLON: tuple[tuple[str, str, str], ...] = (
    ("100", "Kasa", "varlik"),
    ("101", "Alınan Çekler", "varlik"),
    ("102", "Bankalar", "varlik"),
    ("103", "Verilen Çekler ve Ödeme Emirleri (-)", "varlik"),
    ("120", "Alıcılar", "varlik"),
    ("121", "Alacak Senetleri", "varlik"),
    ("150", "İlk Madde ve Malzeme", "varlik"),
    ("152", "Mamuller", "varlik"),
    ("153", "Ticari Mallar", "varlik"),
    ("190", "Devreden KDV", "varlik"),
    ("191", "İndirilecek KDV", "varlik"),
    ("193", "Peşin Ödenen Vergiler ve Fonlar", "varlik"),
    ("252", "Binalar", "varlik"),
    ("253", "Tesis, Makine ve Cihazlar", "varlik"),
    ("254", "Taşıtlar", "varlik"),
    ("255", "Demirbaşlar", "varlik"),
    ("257", "Birikmiş Amortismanlar (-)", "varlik"),
    ("300", "Banka Kredileri", "borc"),
    ("320", "Satıcılar", "borc"),
    ("321", "Borç Senetleri", "borc"),
    ("335", "Personele Borçlar", "borc"),
    ("360", "Ödenecek Vergi ve Fonlar", "borc"),
    ("361", "Ödenecek Sosyal Güvenlik Kesintileri", "borc"),
    ("391", "Hesaplanan KDV", "borc"),
    ("500", "Sermaye", "ozkaynak"),
    ("570", "Geçmiş Yıllar Karları", "ozkaynak"),
    ("580", "Geçmiş Yıllar Zararları (-)", "ozkaynak"),
    ("590", "Dönem Net Karı", "ozkaynak"),
    ("591", "Dönem Net Zararı (-)", "ozkaynak"),
    ("600", "Yurtiçi Satışlar", "gelir"),
    ("601", "Yurtdışı Satışlar", "gelir"),
    ("602", "Diğer Gelirler", "gelir"),
    ("610", "Satıştan İadeler (-)", "gelir"),
    ("611", "Satış İskontoları (-)", "gelir"),
    ("642", "Faiz Gelirleri", "gelir"),
    ("646", "Kambiyo Karları", "gelir"),
    ("620", "Satılan Mamuller Maliyeti (-)", "maliyet"),
    ("621", "Satılan Ticari Mallar Maliyeti (-)", "maliyet"),
    ("622", "Satılan Hizmet Maliyeti (-)", "maliyet"),
    ("630", "Araştırma ve Geliştirme Giderleri (-)", "gider"),
    ("631", "Pazarlama Satış ve Dağıtım Giderleri (-)", "gider"),
    ("632", "Genel Yönetim Giderleri (-)", "gider"),
    ("656", "Kambiyo Zararları (-)", "gider"),
    ("660", "Kısa Vadeli Borçlanma Giderleri (-)", "gider"),
    ("760", "Pazarlama Satış ve Dağıtım Giderleri", "gider"),
    ("770", "Genel Yönetim Giderleri", "gider"),
    ("780", "Finansman Giderleri", "gider"),
)

VARSAYILAN_AYARLAR: dict[str, str] = {
    "satis_hesabi": "600",
    "alis_hesabi": "153",
    "alici_hesabi": "120",
    "satici_hesabi": "320",
    "hesaplanan_kdv": "391",
    "indirilecek_kdv": "191",
}
