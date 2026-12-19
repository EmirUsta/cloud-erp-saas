import type { Metadata } from 'next';
import HukukiSayfa from '@/components/HukukiSayfa';
import { MARKA } from '@/lib/marka';

export const metadata: Metadata = {
  title: `Aydınlatma Metni | ${MARKA.ad}`,
};

export default function AydinlatmaPage() {
  return (
    <HukukiSayfa baslik="Kişisel Verilerin İşlenmesine İlişkin Aydınlatma Metni">
      <p>
        {MARKA.sirketUnvan} olarak veri sorumlusu sıfatıyla, 6698 sayılı Kişisel Verilerin Korunması Kanunu (&quot;KVKK&quot;)
        m.10 ve Aydınlatma Yükümlülüğünün Yerine Getirilmesinde Uyulacak Usul ve Esaslar Hakkında Tebliğ uyarınca
        kişisel verilerinizi aşağıda açıklanan kapsamda işlemekteyiz.
      </p>

      <h2>1. Veri sorumlusu</h2>
      <p>
        Veri sorumlusu: {MARKA.sirketUnvan}. Adres: [ŞİRKET ADRESİ]. İletişim: {MARKA.destekEposta}.
      </p>

      <h2>2. İşlenen kişisel veri kategorileri</h2>
      <ul>
        <li>Kimlik ve iletişim: ad soyad veya ünvan, T.C. kimlik numarası veya vergi numarası, telefon, e-posta.</li>
        <li>Adres: adres, il, ilçe, posta kodu, vergi dairesi.</li>
        <li>Müşteri ve işlem: satış, sipariş, fatura ve irsaliye bilgileri, teslim alan kişi, şoför adı ve T.C. numarası, teslimat adresi.</li>
        <li>Finansal: tahsilat, ödeme, çek ve senet kayıtları, keşideci ve düzenleyen adları, cari bağlantısı.</li>
        <li>Pazaryeri: sipariş sahibinin adı, teslimat bilgisi ve sipariş içeriği.</li>
        <li>İşlem güvenliği: IP adresi, tarayıcı bilgisi, işlem zamanı.</li>
      </ul>

      <h2>3. Kişisel verilerin işlenme amaçları</h2>
      <ul>
        <li>Satış, sipariş, faturalama ve irsaliye süreçlerinin yürütülmesi.</li>
        <li>Tahsilat, ödeme ve cari hesap takibi.</li>
        <li>Muhasebe kayıtlarının tutulması ve resmi defter ve belgelerin düzenlenmesi.</li>
        <li>Pazaryeri siparişlerinin işlenmesi.</li>
        <li>Bilgi güvenliği süreçlerinin yürütülmesi ve yetkisiz erişimin önlenmesi.</li>
        <li>Yasal yükümlülüklerin yerine getirilmesi.</li>
      </ul>

      <h2>4. Hukuki sebepler</h2>
      <p>
        Kişisel verileriniz KVKK m.5/2 kapsamında; sözleşmenin kurulması ve ifası (c), hukuki yükümlülük (ç), bir
        hakkın tesisi, kullanılması veya korunması (e) ve veri sorumlusunun meşru menfaati (f) sebeplerine dayanarak
        işlenmektedir. Sağlık ve biyometrik gibi özel nitelikli veriler işlenmemektedir.
      </p>

      <h2>5. Kişisel verilerin aktarılması</h2>
      <ul>
        <li>Yetkili kamu kurum ve kuruluşları: yasal yükümlülükler kapsamında.</li>
        <li>e-Fatura entegratörü ve ödeme altyapısı sağlayıcıları: fatura düzenleme ve ödeme süreçleri için ([ENTEGRATÖR ADI], [ÖDEME SAĞLAYICI ADI]).</li>
        <li>Mali müşavir ve hizmet aldığımız iş ortakları: hesaplarınızda yetkilendirilmiş olmaları hâlinde.</li>
        <li>Pazaryeri sağlayıcıları: sipariş süreçlerinin yürütülmesi için, siparişin kaynağı olan pazaryeri ile sınırlı olarak.</li>
      </ul>
      <p>Aktarım alıcıları [FİRMAYA GÖRE DÜZENLENMELİDİR; hukukçu teyidi gerekir].</p>

      <h2>6. Kişisel verilerin toplanma yöntemi ve hukuki sebebi</h2>
      <p>
        Verileriniz; sizinle kurulan ticari ilişki kapsamında, fatura, sipariş ve sözleşme süreçleri ile pazaryeri
        ve entegratör bağlantıları üzerinden elektronik ortamda toplanır.
      </p>

      <h2>7. Saklama süreleri</h2>
      <p>
        Kişisel verileriniz, ilgili mevzuatta öngörülen süreler boyunca ([SÜRE]) saklanır ve sürenin dolmasının
        ardından silinir, yok edilir veya anonimleştirilir. Fatura ve muhasebe belgeleri Vergi Usul Kanunu uyarınca
        saklanır. [Saklama süreleri müşavir veya hukukçu teyidi gerektirir.]
      </p>

      <h2>8. Haklarınız (KVKK m.11)</h2>
      <p>Kişisel veri sahibi olarak şu haklara sahipsiniz:</p>
      <ul>
        <li>Kişisel verilerinizin işlenip işlenmediğini öğrenme.</li>
        <li>İşlenmişse buna ilişkin bilgi talep etme.</li>
        <li>İşlenme amacını ve bunların amacına uygun kullanılıp kullanılmadığını öğrenme.</li>
        <li>Yurt içinde veya yurt dışında aktarıldığı üçüncü kişileri bilme.</li>
        <li>Eksik veya yanlış işlenmişse düzeltilmesini isteme.</li>
        <li>KVKK m.7 çerçevesinde silinmesini veya yok edilmesini isteme.</li>
        <li>Düzeltme, silme ve yok etme işlemlerinin aktarıldığı üçüncü kişilere bildirilmesini isteme.</li>
        <li>İşlenen verilerin yalnızca otomatik sistemler ile analiz edilmesi sonucu aleyhinize bir sonuç doğmasına itiraz etme.</li>
        <li>Kanuna aykırı işleme nedeniyle zarara uğramanız hâlinde zararın giderilmesini talep etme.</li>
      </ul>

      <h2>9. Başvuru yöntemi</h2>
      <p>
        Haklarınızı kullanmak için talebinizi {MARKA.destekEposta} adresine veya [ŞİRKET ADRESİ] adresine yazılı
        olarak iletebilirsiniz. Başvurular en geç otuz gün içinde ücretsiz olarak yanıtlanır; işlemin ayrıca bir
        maliyet gerektirmesi hâlinde Kurulunca belirlenen tarifedeki ücret talep edilebilir.
      </p>
    </HukukiSayfa>
  );
}
