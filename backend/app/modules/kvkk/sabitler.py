from __future__ import annotations

VARSAYILAN_AYDINLATMA_METNI = """[TASLAK - Bu metin şablondur. Yayımlamadan önce hukukçu veya KVKK uzmanı teyidi gerekir.]

Kişisel Verilerin İşlenmesine İlişkin Aydınlatma Metni

[Firma unvanı] olarak veri sorumlusu sıfatıyla, müşterilerimize ait kişisel verileri aşağıdaki amaçlarla işlemekteyiz:

- Satış, sipariş, faturalama ve irsaliye süreçlerinin yürütülmesi,
- Tahsilat, ödeme ve cari hesap takibi,
- Muhasebe kayıtlarının tutulması ve resmi defter ve belgelerin düzenlenmesi,
- Pazaryeri siparişlerinin işlenmesi,
- Yasal yükümlülüklerin yerine getirilmesi.

İşlenen veri kategorileri: ad soyad veya ünvan, T.C. kimlik numarası veya vergi numarası, adres, telefon, e-posta ve sipariş ve satış bilgileri.

Kişisel verileriniz, ilgili mevzuatta öngörülen saklama süreleri boyunca muhafaza edilir. [Saklama süreleri: müşavir veya hukukçu teyidi gerekir.]

Kişisel verilerinizin aktarıldığı taraflar: yasal yükümlülük kapsamında yetkili kamu kurum ve kuruluşları, hizmet aldığımız mali müşavir, e-fatura entegratörü ve pazaryeri sağlayıcıları. [Aktarım alıcıları firmanıza göre düzenlenmelidir.]

Kişisel veri sahibi olarak; verilerinizin işlenip işlenmediğini öğrenme, işlenmişse buna ilişkin bilgi talep etme, düzeltilmesini, silinmesini veya anonimleştirilmesini isteme haklarına sahipsiniz. Taleplerinizi [iletişim e-posta adresi] üzerinden iletebilirsiniz.
"""

ENVANTER: tuple[dict[str, object], ...] = (
    {
        "kategori": "Cari kayıtları (müşteri ve tedarikçi)",
        "veri": ["Ad soyad veya ünvan", "T.C. kimlik no veya vergi no", "Telefon", "E-posta", "Adres, il, ilçe, posta kodu, vergi dairesi"],
        "modul": "cari",
        "anonimlestirme": "Kişisel alanlar anonimleştirilir (unvan, vergi no, telefon, e-posta, adres).",
    },
    {
        "kategori": "Satış faturaları ve e-Fatura XML dosyaları",
        "veri": ["Alıcı ünvanı ve vergi/T.C. no", "Alıcı adresi"],
        "modul": "fatura, fatura_belge, efatura",
        "anonimlestirme": "Değiştirilmez; yasal saklama yükümlülüğü kapsamındadır.",
    },
    {
        "kategori": "İrsaliyeler",
        "veri": ["Teslim alan kişi", "Şoför adı ve T.C. no", "Teslimat adresi"],
        "modul": "irsaliye",
        "anonimlestirme": "Değiştirilmez; belge saklama yükümlülüğü teyit edilmelidir.",
    },
    {
        "kategori": "Pazaryeri siparişleri",
        "veri": ["Müşteri adı", "T.C. kimlik veya vergi no", "Teslimat adresi", "Ham sipariş JSON içeriği"],
        "modul": "pazaryeri",
        "anonimlestirme": "Kişisel alanlar ve ham JSON içindeki kişisel alanlar maskelenir.",
    },
    {
        "kategori": "Çek ve senet kayıtları",
        "veri": ["Keşideci ve düzenleyen adları", "Cari bağlantısı"],
        "modul": "cek",
        "anonimlestirme": "Bu sürümde anonimleştirme kapsamında değildir; ayrıca değerlendirilmelidir.",
    },
    {
        "kategori": "Gelen e-faturalar",
        "veri": ["Satıcı ünvanı ve vergi no"],
        "modul": "gelen_fatura",
        "anonimlestirme": "Bu sürümde anonimleştirme kapsamında değildir; ayrıca değerlendirilmelidir.",
    },
    {
        "kategori": "Kullanıcı hesapları",
        "veri": ["Ad soyad", "E-posta", "Parola özeti", "İki aşamalı doğrulama bilgisi"],
        "modul": "identity",
        "anonimlestirme": "Kapsam dışı; hesap yönetiminden yönetilir.",
    },
    {
        "kategori": "Denetim kayıtları",
        "veri": ["IP adresi", "Kullanıcı tarayıcı bilgisi", "İşlem zamanı"],
        "modul": "denetim",
        "anonimlestirme": "Kapsam dışı.",
    },
)
