import type { Metadata } from 'next';
import HukukiSayfa from '@/components/HukukiSayfa';
import { MARKA } from '@/lib/marka';

export const metadata: Metadata = {
  title: `Gizlilik Politikası | ${MARKA.ad}`,
};

export default function GizlilikPage() {
  return (
    <HukukiSayfa baslik="Gizlilik Politikası">
      <p>
        Bu politika, {MARKA.sirketUnvan} (&quot;Hizmet Sağlayıcı&quot;) tarafından işletilen {MARKA.ad} bulut ön muhasebe
        hizmetinde kişisel verilerin nasıl işlendiğini, kimlerle paylaşıldığını, ne kadar saklandığını ve bu konudaki
        haklarınızı açıklar.
      </p>

      <h2>1. Rol dağılımı</h2>
      <p>
        Hesap sahibi ve kullanıcılarınıza ait kimlik ve iletişim verileri için Hizmet Sağlayıcı veri sorumlusudur.
        Hesabınıza girdiğiniz müşteri, tedarikçi, fatura, irsaliye, çek ve benzeri kayıtlardaki kişisel veriler için
        ise asıl veri sorumlusu sizsiniz; Hizmet Sağlayıcı bu verileri sizin talimatınızla, KVKK m.12 kapsamında veri
        işleyen sıfatıyla işler.
      </p>

      <h2>2. İşlenen kişisel veriler</h2>
      <ul>
        <li>Hesap verileri: ad soyad, e-posta adresi, parola özeti, iki aşamalı doğrulama bilgisi, firma ve kullanıcı rolleri.</li>
        <li>Cari kayıtları: müşteri ve tedarikçi ünvanı veya adı, T.C. kimlik veya vergi numarası, telefon, e-posta, adres.</li>
        <li>Belge verileri: fatura ve e-Fatura içerikleri, irsaliye bilgileri (teslim alan, şoför, teslimat adresi), çek ve senet kayıtları.</li>
        <li>Pazaryeri siparişlerinden aktarılan alıcı bilgileri ve bu siparişlerin ham içeriği.</li>
        <li>Güvenlik ve denetim kayıtları: IP adresi, tarayıcı bilgisi, işlem zamanı.</li>
      </ul>

      <h2>3. İşleme amaçları ve hukuki sebepler</h2>
      <ul>
        <li>Hizmetin sağlanması, hesabın oluşturulması ve yönetilmesi (sözleşmenin kurulması ve ifası, KVKK m.5/2-c).</li>
        <li>Fatura, irsaliye, muhasebe kaydı ve resmi defterlerin tutulması (yasal yükümlülük, KVKK m.5/2-ç).</li>
        <li>Hesap güvenliği, yetkisiz erişimin önlenmesi ve denetim kayıtlarının tutulması (meşru menfaat, KVKK m.5/2-f).</li>
        <li>Destek taleplerinin yanıtlanması ve hizmet kalitesinin iyileştirilmesi.</li>
        <li>Abonelik ve ödeme süreçlerinin yürütülmesi.</li>
      </ul>

      <h2>4. Veri aktarımları</h2>
      <p>Kişisel veriler yalnızca hizmetin gerektirdiği ölçüde aşağıdaki taraflarla paylaşılır:</p>
      <ul>
        <li>Yetkili kamu kurum ve kuruluşları (yasal talep ve yükümlülükler kapsamında).</li>
        <li>e-Fatura entegratörü ve ödeme altyapısı sağlayıcıları ([ENTEGRATÖR ADI], [ÖDEME SAĞLAYICI ADI]).</li>
        <li>Barındırma ve bulut altyapısı sağlayıcısı ([BARINDIRMA SAĞLAYICISI], [VERİ MERKEZİ ÜLKESİ]).</li>
        <li>Hesabınızı yetkilendirdiğiniz mali müşavir ve kullanıcılar.</li>
      </ul>
      <p>Yurt dışına aktarım yapılması hâlinde KVKK m.9 hükümlerine uygun işlem yapılır. [Yurt dışı aktarım durumu teyit edilmelidir.]</p>

      <h2>5. Saklama süreleri</h2>
      <p>
        Hesap verileri, hesabın kapatılmasından sonra [SÜRE] içinde silinir veya anonimleştirilir. Fatura, defter ve
        muhasebe belgeleri, Vergi Usul Kanunu ve ilgili mevzuatta öngörülen süre boyunca ([SÜRE]) saklanır.
        Denetim kayıtları [SÜRE] tutulur. [Saklama süreleri hukukçu veya mali müşavir teyidi gerektirir.]
      </p>

      <h2>6. Çerezler</h2>
      <p>
        Hizmet yalnızca zorunlu çerezler ve benzeri teknolojiler kullanır: oturumun sürdürülmesi ve güvenlik amacı.
        Reklam, izleme veya analitik amaçlı çerez kullanılmaz.
      </p>

      <h2>7. Veri güvenliği</h2>
      <p>
        Veriler şifreli bağlantı üzerinden iletilir, erişim rol ve kiracı (firma) bazında yetkilendirilir ve işlem
        kayıtları tutulur. Hiçbir sistem tam güvenlik garantisi veremeyeceğinden, hesap bilgilerinizi gizli tutmanız
        önemlidir.
      </p>

      <h2>8. Haklarınız</h2>
      <p>KVKK m.11 uyarınca kişisel veri sahibi olarak şu haklara sahipsiniz:</p>
      <ul>
        <li>Kişisel verilerinizin işlenip işlenmediğini öğrenme.</li>
        <li>İşlenmişse buna ilişkin bilgi talep etme.</li>
        <li>İşlenme amacını ve bunların amacına uygun kullanılıp kullanılmadığını öğrenme.</li>
        <li>Yurt içinde veya yurt dışında aktarıldığı üçüncü kişileri bilme.</li>
        <li>Eksik veya yanlış işlenmişse düzeltilmesini isteme.</li>
        <li>KVKK m.7 koşulları çerçevesinde silinmesini veya yok edilmesini isteme.</li>
        <li>Düzeltme, silme ve yok etme işlemlerinin aktarıldığı üçüncü kişilere bildirilmesini isteme.</li>
        <li>İşlenen verilerin münhasıran otomatik sistemler ile analiz edilmesi sonucu aleyhinize bir sonuç doğmasına itiraz etme.</li>
        <li>Kanuna aykırı işleme nedeniyle zarara uğramanız hâlinde zararın giderilmesini talep etme.</li>
      </ul>
      <p>
        Taleplerinizi {MARKA.destekEposta} adresine veya [ŞİRKET ADRESİ] adresine yazılı olarak iletebilirsiniz.
        Başvurular en geç otuz gün içinde yanıtlanır.
      </p>

      <h2>9. Politikada değişiklik</h2>
      <p>
        Bu politika güncellenebilir. Önemli değişiklikler hesabınız üzerinden veya e-posta ile duyurulur.
      </p>

      <h2>10. İletişim</h2>
      <p>
        Veri sorumlusu: {MARKA.sirketUnvan}, [ŞİRKET ADRESİ], {MARKA.destekEposta}, [TELEFON].
      </p>
    </HukukiSayfa>
  );
}
