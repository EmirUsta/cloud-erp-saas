import type { Metadata } from 'next';
import HukukiSayfa from '@/components/HukukiSayfa';
import { MARKA } from '@/lib/marka';

export const metadata: Metadata = {
  title: `Kullanım Koşulları | ${MARKA.ad}`,
};

export default function KullanimKosullariPage() {
  return (
    <HukukiSayfa baslik="Kullanım Koşulları">
      <p>
        Bu koşullar, {MARKA.sirketUnvan} (&quot;Hizmet Sağlayıcı&quot;) tarafından sunulan {MARKA.ad} bulut ön muhasebe
        hizmetinin ([HİZMET ADI]) kullanımını düzenler. Hizmete erişerek veya hesap oluşturarak bu koşulları kabul
        etmiş sayılırsınız.
      </p>

      <h2>1. Hizmetin tanımı</h2>
      <p>
        Hizmet; cari hesap, stok, satış ve alış faturaları, e-Fatura, irsaliye, kasa ve banka, çek ve senet, döviz,
        muhasebe kayıtları, raporlar ve pazaryeri entegrasyonlarından oluşan, internet üzerinden erişilen bir yazılım
        hizmetidir. Hizmet Sağlayıcı, özellikleri geliştirebilir veya değiştirebilir; önemli kesintiler önceden
        duyurulur.
      </p>

      <h2>2. Hesap ve güvenlik</h2>
      <ul>
        <li>Hesap bilgilerinizin doğru ve güncel olması sizin sorumluluğunuzdadır.</li>
        <li>Parolanızı ve doğrulama bilgilerinizi üçüncü kişilerle paylaşmamalısınız.</li>
        <li>Hesabınız üzerinden yapılan tüm işlemlerden siz sorumlusunuz. Yetkisiz kullanım fark edilirse derhal bildirilmelidir.</li>
        <li>Hesabınızı yalnızca yasal bir işletme veya bu işletmeye yetkilendirilmiş kişiler kullanabilir.</li>
        <li>Hizmet Sağlayıcı, güvenlik riski gördüğü hesapları geçici olarak kısıtlayabilir.</li>
      </ul>

      <h2>3. Veri sahipliği ve dışa aktarma</h2>
      <p>
        Hesabınıza girdiğiniz veriler (cari kayıtları, belgeler, raporlar ve benzeri içerikler) size aittir. Hizmet
        Sağlayıcı bu verileri yalnızca hizmeti sunmak ve yasal yükümlülükleri yerine getirmek amacıyla işler.
      </p>
      <p>
        Verilerinizi hesabınız açık olduğu sürece dilediğiniz zaman dışa aktarabilirsiniz. Dışa aktarma işlemi için
        ek bir ücret veya onay gerekmez. Hesabınızı kapatmanız hâlinde verilerinizi [DIŞA AKTARMA SÜRESİ] içinde
        alabilirsiniz; bu süre içinde talep edilmeyen veriler, saklama yükümlülüğü saklı kalmak kaydıyla silinir.
      </p>

      <h2>4. Abonelik, ücretlendirme ve iptal</h2>
      <ul>
        <li>Hizmet, seçtiğiniz paket ve ödeme dönemine göre abonelik esasıyla sunulur. Güncel fiyatlar [FİYAT SAYFASI] üzerinden yayımlanır.</li>
        <li>Aboneliğinizi istediğiniz zaman, hesap ayarlarınızdan tek tıkla iptal edebilirsiniz.</li>
        <li>İptal, bir sonraki fatura döneminden itibaren geçerlidir; ödediğiniz dönemin sonuna kadar hizmeti kullanmaya devam edersiniz.</li>
        <li>Cayma ve iade hakları, 6502 sayılı Tüketicinin Korunması Hakkında Kanun ve Mesafeli Sözleşmeler Yönetmeliği hükümlerine tabidir. [İade koşulları hukukçu teyidi gerektirir.]</li>
      </ul>

      <h2>5. Kabul edilebilir kullanım</h2>
      <p>Hizmeti kullanırken aşağıdakiler yasaktır:</p>
      <ul>
        <li>Yasa dışı, sahte veya yanıltıcı belge ve kayıt oluşturmak.</li>
        <li>Hizmetin güvenliğini, bütünlüğünü veya performansını bozmaya yönelik girişimler.</li>
        <li>Hizmete otomatik araçlarla aşırı yük bindirmek veya yetkisiz erişim denemek.</li>
        <li>Başkasına ait kişisel verileri hukuka aykırı biçimde işlemek veya paylaşmak.</li>
      </ul>

      <h2>6. Fikri mülkiyet</h2>
      <p>
        Hizmetin yazılımı, tasarımı ve markaları Hizmet Sağlayıcı&apos;ya aittir. Size yalnızca hizmeti kullanmak için
        sınırlı, devredilemez ve münhasır olmayan bir lisans verilir.
      </p>

      <h2>7. Sorumluluk sınırı</h2>
      <p>
        Hizmet Sağlayıcı, hizmetin kesintisiz veya hatasız olacağını garanti etmez. Hizmet Sağlayıcı&apos;nın, mevzuatın
        izin verdiği azami ölçüde, doğrudan zararlarınızdan sorumluluğu son on iki ayda ödediğiniz abonelik
        bedeliyle sınırlıdır. Dolaylı zararlar, kâr kaybı ve veri kaybından kaynaklanan dolaylı zararlar bu kapsam
        dışındadır; ancak bu sınırlama, Hizmet Sağlayıcı&apos;nın kusuru veya ağır kusuru nedeniyle doğan ve mevzuatta
        sınırlandırılamayan sorumlulukları kapsamaz. [Sorumluluk sınırı hukukçu teyidi gerektirir.]
      </p>
      <p>
        Muhasebe ve vergi beyanlarının doğruluğu, kayıtları giren kullanıcının ve yetkili mali müşavirin
        sorumluluğundadır. Hizmet, mali müşavirlik veya hukuki danışmanlık yerine geçmez.
      </p>

      <h2>8. Hizmetin sonlandırılması</h2>
      <p>
        Siz hesabınızı dilediğiniz zaman kapatabilirsiniz. Hizmet Sağlayıcı, bu koşulların ihlali hâlinde hesabı
        askıya alabilir veya kapatabilir; bu durumda önceden bildirim yapılır, mümkün değilse gerekçesi sonradan
        iletilir.
      </p>

      <h2>9. Değişiklikler</h2>
      <p>
        Bu koşullar güncellenebilir. Önemli değişiklikler en az [BİLDİRİM SÜRESİ] önceden hesabınız üzerinden veya
        e-posta ile duyurulur. Değişiklikten sonra hizmeti kullanmaya devam etmeniz, güncel koşulları kabul ettiğiniz
        anlamına gelir.
      </p>

      <h2>10. Uygulanacak hukuk ve uyuşmazlık</h2>
      <p>
        Bu koşullar Türkiye Cumhuriyeti hukukuna tabidir. Taraflar arasında doğabilecek uyuşmazlıklarda
        [YETKİLİ MAHKEME VE İCRA DAİRELERİ] yetkilidir. Tüketici sıfatıyla işlem yapıyorsanız, tüketici mahkemeleri
        ve tüketici hakem heyetlerine başvuru hakkınız saklıdır.
      </p>

      <h2>11. İletişim</h2>
      <p>
        Bu koşullarla ilgili sorularınızı {MARKA.destekEposta} adresine iletebilirsiniz. Şirket bilgileri:
        {MARKA.sirketUnvan}, [ŞİRKET ADRESİ], [VERGİ DAİRESİ VE NO].
      </p>
    </HukukiSayfa>
  );
}
