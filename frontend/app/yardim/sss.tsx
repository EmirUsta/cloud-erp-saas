import type { SssMaddesi } from '@/lib/destek';

export const MUHASEBECI_NOTU = 'Bu konuda mevzuat değişebilir. Kararı mali müşavirinizle birlikte verin.';

export const SSS: SssMaddesi[] = [
  {
    id: 'ilk-fatura',
    soru: 'İlk faturamı nasıl keserim?',
    kategori: 'Başlangıç',
    cevap: [
      'Fatura kesmeden önce müşterinizin cari kartı ve satacağınız ürün ya da hizmetin stok kartı olmalı.',
      'Önce Cariler sayfasından müşterinizi VKN veya TCKN ile ekleyin. Sonra Stok sayfasından ürün veya hizmeti ekleyin; KDV oranını kartta belirleyin. Son olarak Yeni fatura ekranında cariyi ve kalemleri seçip kaydedin.',
      'Fatura onaylandığında numara alır ve kesinleşir. Onaydan önce taslak olarak düzenleyebilirsiniz.',
    ],
    ilgili: [
      { etiket: 'Cariler', yol: '/cariler' },
      { etiket: 'Stok', yol: '/stok' },
      { etiket: 'Yeni fatura', yol: '/fatura/yeni' },
    ],
    anahtar: ['cari', 'stok', 'kdv', 'ilk', 'fatura kes'],
  },
  {
    id: 'e-fatura-e-arsiv',
    soru: 'e-Fatura ile e-Arşiv arasındaki fark nedir, uygulama hangisini kullanır?',
    kategori: 'e-Belge',
    cevap: [
      'e-Fatura, alıcısı e-Fatura sistemine kayıtlı olan işlemlerde kullanılır. e-Arşiv ise alıcı e-Fatura sisteminde değilse belgenin elektronik ortamda düzenlenip arşivlenmesi için kullanılır.',
      'Uygulama profili alıcının vergi numarasının hanesine göre seçer: 11 haneli TCKN alıcısında e-Arşiv, 10 haneli VKN alıcısında e-Fatura profili oluşturulur.',
      'Alıcının e-Fatura mükellefi olup olmadığını ve hangi belge türünü kesmeniz gerektiğini mali müşavirinize danışın.',
    ],
    ilgili: [
      { etiket: 'Firma ve e-Belge kurulumu', yol: '/kurulum' },
      { etiket: 'Faturalar', yol: '/fatura' },
    ],
    muhasebeciNotu: true,
    anahtar: ['efatura', 'earsiv', 'e-arşiv', 'e-fatura', 'vkn', 'tckn', 'gib'],
  },
  {
    id: 'tevkifat',
    soru: 'KDV tevkifatı nasıl uygulanır?',
    kategori: 'Vergi',
    cevap: [
      'Fatura kalemine tevkifat oranını pay ve payda olarak, ayrıca tevkifat kodunu girebilirsiniz. Uygulama bu bilgilere göre tevkifat tutarını hesaplar ve KDV beyanına yansıtır.',
      'Hangi işlemde tevkifat uygulanacağı, oranın ve kodun ne olacağı mevzuata bağlıdır. Oranı uygulama sizin yerinize belirlemez; ilgili değerleri mali müşavirinizle kontrol edin.',
    ],
    ilgili: [
      { etiket: 'Yeni fatura', yol: '/fatura/yeni' },
      { etiket: 'KDV beyanı', yol: '/muhasebe/beyan/kdv' },
    ],
    muhasebeciNotu: true,
    anahtar: ['tevkifat', 'kdv', 'pay', 'payda', 'tevkifat kodu'],
  },
  {
    id: 'stopaj',
    soru: 'Stopaj nasıl hesaplanır?',
    kategori: 'Vergi',
    cevap: [
      'Stopaj, seçtiğiniz stopaj türüne göre matrah üzerinden uygulama tarafından hesaplanır. Türü ve tutarı fatura kaleminde görürsünüz.',
      'Dönemsel toplamları Muhtasar beyan ekranından izleyebilirsiniz.',
      'Stopaj kapsamı ve oranı mevzuata bağlıdır. Her işlemde hangi türün uygulanacağını mali müşavirinize danışın.',
    ],
    ilgili: [
      { etiket: 'Muhtasar beyan', yol: '/muhasebe/muhtasar' },
      { etiket: 'Yeni fatura', yol: '/fatura/yeni' },
    ],
    muhasebeciNotu: true,
    anahtar: ['stopaj', 'muhtasar', 'matrah', 'gelir vergisi', 'gvk'],
  },
  {
    id: 'irsaliye-fatura',
    soru: 'İrsaliyeyi faturaya nasıl çeviririm?',
    kategori: 'Fatura',
    cevap: [
      'İrsaliye listesinde onaylı irsaliyeleri seçip tek faturada birleştirebilirsiniz. Tek bir irsaliyeden de doğrudan fatura oluşturabilirsiniz.',
      'Birleştirilecek irsaliyeler aynı cariye ve aynı tipe (satış ya da alış) ait olmalıdır. Taslak ya da iptal edilmiş irsaliyeler faturaya dönüştürülemez.',
      'Faturaya dönüşen irsaliyelerin durumu güncellenir ve irsaliye listesinden takip edebilirsiniz.',
    ],
    ilgili: [
      { etiket: 'İrsaliyeler', yol: '/irsaliye' },
      { etiket: 'Faturalar', yol: '/fatura' },
    ],
    anahtar: ['irsaliye', 'birleştir', 'sevk', 'fatura'],
  },
  {
    id: 'doviz-fatura',
    soru: 'Döviz cinsinden fatura kesebilir miyim?',
    kategori: 'Fatura',
    cevap: [
      'Evet. Faturayı yabancı para birimiyle düzenleyebilirsiniz. Kur, TCMB\'den çektiğiniz güncel kurdan ya da firmanıza özel tanımladığınız kurdan alınır.',
      'TCMB kurlarını Döviz sayfasından güncelleyebilir, firma kuru tanımlayabilirsiniz.',
      'Kur tarihinin ve kur değerinin muhasebe ve vergi açısından hangi esasa göre alınacağını mali müşavirinize danışın.',
    ],
    ilgili: [
      { etiket: 'Döviz kurları', yol: '/doviz' },
      { etiket: 'Yeni fatura', yol: '/fatura/yeni' },
    ],
    muhasebeciNotu: true,
    anahtar: ['döviz', 'kur', 'tcmb', 'euro', 'dolar', 'para birimi'],
  },
  {
    id: 'cek-senet',
    soru: 'Çek ve senetleri nasıl takip ederim?',
    kategori: 'Muhasebe',
    cevap: [
      'Çek sayfasından alınan veya verilen çek ve senetleri kaydedin; tür, vade ve tutar bilgilerini girin.',
      'Tahsil, ciro, karşılıksız, ödeme ve iptal işlemleri çekin durumunu değiştirir. Vade raporu ile yaklaşan vadeleri görebilirsiniz.',
    ],
    ilgili: [
      { etiket: 'Çekler ve senetler', yol: '/cek' },
      { etiket: 'Yeni çek veya senet', yol: '/cek/yeni' },
      { etiket: 'Kasa', yol: '/kasa' },
    ],
    anahtar: ['çek', 'senet', 'vade', 'tahsil', 'ciro', 'karşılıksız'],
  },
  {
    id: 'musavir-daveti',
    soru: 'Mali müşavirimi firmaya nasıl davet ederim?',
    kategori: 'Hesap',
    cevap: [
      'Ayarlar altındaki Müşavirler sayfasında davet kodu üretin ve müşavirinizle paylaşın.',
      'Müşavirinizin kendi hesabıyla giriş yapıp bağlantıyı kabul etmesi gerekir. Bağlantı kurulduktan sonra firmanızı müşavir panelinden görüntüler.',
      'Müşavir firma verilerini salt okunur görür; kayıt ekleyemez ya da değiştiremez.',
    ],
    ilgili: [
      { etiket: 'Müşavirler', yol: '/ayarlar/musavirler' },
      { etiket: 'Müşavir paneli', yol: '/musavir' },
    ],
    anahtar: ['müşavir', 'davet', 'davet kodu', 'muhasebeci', 'salt okunur'],
  },
  {
    id: 'roller',
    soru: 'Kullanıcı rolleri ne işe yarar?',
    kategori: 'Hesap',
    cevap: [
      'Her kullanıcıya bir rol atanır. Yönetici her modüle ve kullanıcı yönetimine erişir. Muhasebe stok, kasa, banka, çek, döviz ve muhasebe kayıtlarını yönetir. Satış cari, fatura ve tahsilat işlemlerini yapar. Salt okunur kullanıcı yalnızca görüntüleme yapar.',
      'Salt okunur kullanıcılar da destek talebi açabilir.',
      'Kullanıcı davet etmek ve rol değiştirmek yalnızca yöneticinin yetkisindedir.',
    ],
    ilgili: [{ etiket: 'Kullanıcılar', yol: '/ayarlar/kullanicilar' }],
    anahtar: ['rol', 'yetki', 'yönetici', 'muhasebe', 'satış', 'salt okunur', 'kullanıcı'],
  },
  {
    id: 'iki-asamali-dogrulama',
    soru: 'İki aşamalı doğrulamayı nasıl açarım?',
    kategori: 'Hesap',
    cevap: [
      'Ayarlar altındaki Güvenlik sayfasında uygulama tabanlı doğrulama kodunu etkinleştirebilirsiniz. Telefonunuzdaki doğrulayıcı uygulamayla kodu eşleştirin.',
      'Kurtarma kodlarını telefonunuza erişemediğiniz durumlar için güvenli bir yerde saklayın.',
      'Müşavir hesabınızda da iki aşamalı doğrulama Müşavir hesabı sayfasında ayarlanır.',
    ],
    ilgili: [
      { etiket: 'Güvenlik', yol: '/ayarlar/guvenlik' },
      { etiket: 'Müşavir hesabı', yol: '/musavir/hesap' },
    ],
    anahtar: ['2fa', 'iki aşamalı', 'totp', 'doğrulama', 'kurtarma kodu', 'güvenlik'],
  },
  {
    id: 'veri-disa-aktar',
    soru: 'Verilerimi nasıl dışa aktarırım?',
    kategori: 'Veri',
    cevap: [
      'Verilerim sayfasından verilerinizin tamamını indirebilirsiniz. Tam dışa aktarma yalnızca yönetici rolüne açıktır.',
      'İndirdiğiniz dosyayı yedek olarak saklayın.',
    ],
    ilgili: [{ etiket: 'Verilerim', yol: '/veri' }],
    anahtar: ['dışa aktar', 'indir', 'yedek', 'export', 'veri'],
  },
  {
    id: 'hesap-iptali',
    soru: 'Hesabımı iptal edersem ne olur?',
    kategori: 'Veri',
    cevap: [
      'Hesap iptalini yalnızca yönetici başlatabilir. İptal edildiğinde yeni kayıt ve değişiklik yapılamaz; verilerinizi dışa aktarabilirsiniz.',
      'İptal, belirli bir süre içinde geri alınabilir. Bu süre dolduğunda verilerin silinmesi planlanır. İptalden önce verilerinizi indirin.',
    ],
    ilgili: [{ etiket: 'Verilerim ve hesap iptali', yol: '/veri' }],
    anahtar: ['iptal', 'hesap kapat', 'sil', 'geri al'],
  },
  {
    id: 'goc-aktarim',
    soru: 'Başka bir programdan verilerimi nasıl aktarırım?',
    kategori: 'Veri',
    cevap: [
      'Veri Aktarımı (GOC) sayfasında cariler, stoklar ya da açılış bakiyeleri için dosyanızı yükleyin.',
      'Aktarımdan önce ön izleme yapılır; kayıtların nasıl eşleneceğini görüp onaylarsınız. Şablon dosyasını aynı sayfadan indirebilirsiniz.',
      'Aktarımdan önce mevcut verilerinizi dışa aktararak yedekleyin.',
    ],
    ilgili: [{ etiket: 'Veri Aktarımı', yol: '/goc' }],
    anahtar: ['göç', 'aktarım', 'içe aktar', 'excel', 'başka program', 'açılış bakiye'],
  },
  {
    id: 'destek-talebi',
    soru: 'Destek ekibine nasıl ulaşırım?',
    kategori: 'Başlangıç',
    cevap: [
      'Sağ alttaki Yardım düğmesinden sıkça sorulan sorulara bakabilirsiniz. Cevabı bulamazsanız talep oluşturabilirsiniz; talebiniz bulunduğunuz sayfa bilgisiyle birlikte ekibe iletilir.',
      'Taleplerinizi ve ekibin yanıtlarını Destek talepleri ekranında takip edebilirsiniz.',
      'Sorununuzu ayrıntılı yazın: hangi belge, hangi tarih ve ne yaptığınız gibi bilgiler çözümü hızlandırır.',
    ],
    ilgili: [{ etiket: 'Destek talepleri', yol: '/yardim/talepler' }],
    anahtar: ['destek', 'yardım', 'talep', 'şikayet', 'sorun'],
  },
];
