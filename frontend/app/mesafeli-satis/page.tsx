import type { Metadata } from 'next';
import HukukiSayfa from '@/components/HukukiSayfa';
import { MARKA } from '@/lib/marka';

export const metadata: Metadata = {
  title: `Mesafeli Satış Sözleşmesi | ${MARKA.ad}`,
};

export default function MesafeliSatisPage() {
  return (
    <HukukiSayfa baslik="Mesafeli Satış Sözleşmesi">
      <p>
        Bu sözleşme, {MARKA.sirketUnvan} (&quot;Satıcı&quot;) ile {MARKA.ad} abonelik hizmetini satın alan kişi veya firma
        (&quot;Alıcı&quot;) arasında, 6502 sayılı Tüketicinin Korunması Hakkında Kanun ve Mesafeli Sözleşmeler Yönetmeliği
        hükümlerine uygun olarak elektronik ortamda kurulmuştur.
      </p>

      <h2>1. Taraflar</h2>
      <ul>
        <li>Satıcı: {MARKA.sirketUnvan}</li>
        <li>Adres: [ADRES]</li>
        <li>MERSİS numarası: [MERSİS]</li>
        <li>Vergi dairesi ve numarası: [VERGİ DAİRESİ/NO]</li>
        <li>E-posta: {MARKA.destekEposta}</li>
        <li>Telefon: [TELEFON]</li>
        <li>Alıcı: Hesap açarken bildirdiğiniz firma unvanı veya ad soyad, vergi veya T.C. kimlik numarası, adres ve iletişim bilgileri.</li>
      </ul>

      <h2>2. Sözleşmenin konusu ve hizmetin tanımı</h2>
      <p>
        Konu, {MARKA.ad} bulut yazılım hizmetine abonelik şeklinde erişimdir. Hizmet; cari hesap, stok, satış ve alış
        faturaları, irsaliye, kasa ve banka, çek ve senet, muhasebe kayıtları ve raporlardan, seçilen pakete göre
        değişen özelliklerden oluşur. Hizmet fiziksel bir mal değildir; internet üzerinden erişilen bir yazılım
        hizmetidir.
      </p>
      <p>
        Paketler, kullanıcı ve özellik sınırları ile güncel fiyatlar abonelik ekranında ([ABONELİK SAYFASI]) yayımlanır.
        Ödeme bildiriminde geçerli olan, bildirim sırasında seçilen paket ve tutardır.
      </p>
      <p>
        Abonelik dönemi aylık veya yıllık olarak seçilir. Dönem sonunda hizmetin devamı için yeni bir ödeme yapılması
        gerekir; Satıcı, Alıcının onayı olmadan ödeme tahsil etmez. [Yenileme koşulları hukukçu teyidi gerektirir.]
      </p>

      <h2>3. Fiyat ve ödeme</h2>
      <ul>
        <li>Fiyatlar Türk Lirası cinsindendir ve [KDV DAHİL / KDV HARİÇ] olarak gösterilir.</li>
        <li>Ödeme yöntemi havale veya EFT&apos;dir. Satıcının IBAN ve alıcı unvanı abonelik ekranında yer alır.</li>
        <li>Havale açıklamasına ekranda gösterilen açıklama kodunu yazmanız gerekir. Kodun yazılmaması ödemenin eşleştirilmesini geciktirebilir.</li>
        <li>Ödeme, abonelik ekranındaki ödeme bildirimi formu ile bildirilir. Satıcı, ödemeyi banka kaydıyla doğrular.</li>
        <li>Ödeme doğrulanana kadar paket değişikliği beklemede kalır ve mevcut paketiniz değişmez.</li>
      </ul>

      <h2>4. Hizmetin ifası</h2>
      <p>
        Ödeme Satıcı tarafından onaylandığında hesap seçilen pakete geçirilir ve etkinleştirilir. Bildirim alındıktan
        sonra hesap en geç 1 iş günü içinde aktifleşir. Hizmet, abonelik süresi boyunca etkin kalır.
      </p>
      <p>
        Dönem sonunda ödeme yapılmazsa hesap [ÜCRETSİZ PLAN / KISITLI ERİŞİM KOŞULU] durumuna alınır. Hesaptaki veriler,
        dışa aktarma hakkınız saklı kalacak şekilde korunur. [Veri saklama koşulları teyit edilmelidir.]
      </p>

      <h2>5. Cayma hakkı</h2>
      <ul>
        <li>
          Tüketici sıfatıyla alım yapan Alıcı, sözleşmenin kurulduğu tarihten itibaren on dört gün içinde gerekçe
          göstermeksizin cayma hakkına sahiptir (6502 sayılı Kanun m.48).
        </li>
        <li>
          Elektronik ortamda anında ifa edilen hizmetlerde, ifaya Alıcının onayıyla başlandıysa cayma hakkı kullanılamaz
          (Mesafeli Sözleşmeler Yönetmeliği m.15). Hesap aktivasyonu ve hizmete erişim başladığında ifaya başlanmış sayılır.
          Alıcı, ödeme bildirimi ekranında bu konuda onay verir. [Yönetmelik bendi hukukçu teyidi gerektirir.]
        </li>
        <li>
          Ticari veya mesleki amaçla hareket eden Alıcılar (esnaf, şirket, serbest meslek sahipleri) 6502 sayılı Kanun
          bakımından tüketici sayılmayabilir. Bu durumda cayma hakkı tanınmayabilir ve tüketici hükümleri uygulanmayabilir.
          [Ticari alımda cayma uygulaması hukukçu teyidi gerektirir.]
        </li>
        <li>Cayma bildirimi {MARKA.destekEposta} adresine yazılı olarak yapılır. Cayma hakkı kullanılırsa ödeme, bildirimden itibaren [İADE SÜRESİ] içinde iade edilir.</li>
      </ul>

      <h2>6. İptal ve iade</h2>
      <ul>
        <li>Aboneliğinizi hesap ayarlarınızdan tek tıkla iptal edebilirsiniz.</li>
        <li>İptal, bir sonraki fatura döneminden itibaren geçerlidir. Ödediğiniz dönemin sonuna kadar hizmeti kullanmaya devam edersiniz.</li>
        <li>Ödenmiş dönemin kullanılmayan kısmına ilişkin iade koşulları: [İADE KOŞULU, hukukçu teyidi gerektirir].</li>
        <li>Hesabınızı kapattığınızda verilerinizi [DIŞA AKTARMA SÜRESİ] içinde dışa aktarabilirsiniz. Dışa aktarma için ek ücret alınmaz.</li>
      </ul>

      <h2>7. Uyuşmazlık</h2>
      <p>
        Tüketici sıfatıyla işlem yapan Alıcı, uyuşmazlıkta yerleşim yerindeki tüketici hakem heyetine veya tüketici
        mahkemesine başvurabilir. Ticari amaçla işlem yapan Alıcılar bakımından uyuşmazlıklarda [YETKİLİ MAHKEME VE İCRA
        DAİRELERİ] yetkilidir. Sözleşme Türkiye Cumhuriyeti hukukuna tabidir.
      </p>

      <h2>8. Yürürlük ve kabul</h2>
      <p>
        Bu sözleşme, Alıcının abonelik ekranındaki ödeme bildirimi formunda Ön Bilgilendirme Formu ve bu sözleşmeyi
        onaylamasıyla yürürlüğe girer. Sözleşme metni, kayıtlı e-posta adresinize kalıcı veri saklayıcı ile iletilir.
        [İletim yöntemi teyit edilmelidir.]
      </p>
      <p>
        Satıcı, sözleşmede değişiklik yapması hâlinde bunu hesabınız üzerinden önceden duyurur. Değişiklik, duyurudan
        sonra başlayan dönemler için geçerlidir.
      </p>

      <h2>9. İletişim</h2>
      <p>
        Bu sözleşmeyle ilgili sorularınızı {MARKA.destekEposta} adresine iletebilirsiniz. Satıcı: {MARKA.sirketUnvan},
        [ADRES], [VERGİ DAİRESİ/NO].
      </p>
    </HukukiSayfa>
  );
}
