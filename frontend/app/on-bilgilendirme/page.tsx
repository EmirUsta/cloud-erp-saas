import type { Metadata } from 'next';
import HukukiSayfa from '@/components/HukukiSayfa';
import { MARKA } from '@/lib/marka';

export const metadata: Metadata = {
  title: `Ön Bilgilendirme Formu | ${MARKA.ad}`,
};

export default function OnBilgilendirmePage() {
  return (
    <HukukiSayfa baslik="Ön Bilgilendirme Formu">
      <p>
        Bu form, Mesafeli Sözleşmeler Yönetmeliği uyarınca sözleşme kurulmadan önce Alıcıya sunulması gereken bilgileri
        içerir. Formu ve Mesafeli Satış Sözleşmesi’ni ödeme bildirimi ekranında onaylayarak kabul edersiniz.
      </p>

      <h2>1. Satıcı bilgileri</h2>
      <ul>
        <li>Ünvan: {MARKA.sirketUnvan}</li>
        <li>Adres: [ADRES]</li>
        <li>MERSİS numarası: [MERSİS]</li>
        <li>Vergi dairesi ve numarası: [VERGİ DAİRESİ/NO]</li>
        <li>E-posta: {MARKA.destekEposta}</li>
        <li>Telefon: [TELEFON]</li>
      </ul>

      <h2>2. Hizmetin temel nitelikleri</h2>
      <p>
        {MARKA.ad}, internet üzerinden erişilen bir bulut yazılım hizmetidir. Hizmetin kapsamı, kullanıcı sayısı ve
        özellikler seçilen pakete göre belirlenir. Hizmet için internet bağlantısı ve güncel bir tarayıcı gerekir.
        [Teknik gereksinimler teyit edilmelidir.]
      </p>

      <h2>3. Paketler ve fiyatlar</h2>
      <p>
        Güncel paketler ve fiyatlar abonelik ekranında ([ABONELİK SAYFASI]) yayımlanır. Fiyatlar Türk Lirası cinsindendir
        ve [KDV DAHİL / KDV HARİÇ] olarak gösterilir. Ödenecek toplam tutar, ödeme bildirimi öncesinde görünür.
      </p>

      <h2>4. Ödeme şekli</h2>
      <ul>
        <li>Ödeme, havale veya EFT ile yapılır.</li>
        <li>Havale açıklamasına ekranda gösterilen açıklama kodu yazılır.</li>
        <li>Ödeme doğrulanana kadar paket değişikliği beklemede kalır.</li>
      </ul>

      <h2>5. Abonelik süresi ve yenileme</h2>
      <p>
        Abonelik dönemi aylık veya yıllık olarak seçilir. Dönem sonunda hizmetin devamı için yeni ödeme yapılması
        gerekir. Satıcı, Alıcının onayı olmadan ödeme tahsil etmez. [Yenileme koşulları hukukçu teyidi gerektirir.]
      </p>

      <h2>6. Hizmetin ifası</h2>
      <p>
        Ödeme onaylandığında hesap seçilen pakete geçirilir ve en geç 1 iş günü içinde aktifleşir. Hizmetin ifasına
        Alıcının onayıyla başlanır. Hesap etkinleştirildikten sonra hizmete erişim başlar.
      </p>

      <h2>7. Cayma hakkı</h2>
      <ul>
        <li>
          Tüketici sıfatıyla alım yapan Alıcı, sözleşmenin kurulduğu tarihten itibaren on dört gün içinde gerekçe
          göstermeksizin cayma hakkına sahiptir.
        </li>
        <li>
          Elektronik ortamda anında ifa edilen hizmetlerde, ifaya Alıcının onayıyla başlandıysa cayma hakkı kullanılamaz
          (Mesafeli Sözleşmeler Yönetmeliği m.15). [Yönetmelik bendi hukukçu teyidi gerektirir.]
        </li>
        <li>
          Ticari veya mesleki amaçla hareket eden Alıcılar bakımından tüketici mevzuatı uygulanmayabilir ve cayma hakkı
          tanınmayabilir. [Ticari alımda cayma uygulaması hukukçu teyidi gerektirir.]
        </li>
        <li>
          Cayma bildirimi {MARKA.destekEposta} adresine yazılı olarak yapılır. Yönetmelikte yer alan örnek cayma formu
          kullanılabilir.
        </li>
      </ul>

      <h2>8. İptal ve iade</h2>
      <p>
        Abonelik hesap ayarlarınızdan tek tıkla iptal edilebilir. İptal, bir sonraki fatura döneminden itibaren
        geçerlidir ve ödenmiş dönemin sonuna kadar hizmet kullanılmaya devam edilir. Ödenmiş dönemin kullanılmayan
        kısmına ilişkin iade koşulları: [İADE KOŞULU, hukukçu teyidi gerektirir]. Hesabınızdaki verileri
        [DIŞA AKTARMA SÜRESİ] içinde dışa aktarabilirsiniz.
      </p>

      <h2>9. Şikâyet ve uyuşmazlık</h2>
      <p>
        Tüketici sıfatıyla işlem yapan Alıcı, yerleşim yerindeki tüketici hakem heyetine veya tüketici mahkemesine
        başvurabilir. Ticari amaçla işlem yapan Alıcılar bakımından [YETKİLİ MAHKEME VE İCRA DAİRELERİ] yetkilidir.
      </p>

      <h2>10. Bilgilendirme onayı</h2>
      <p>
        Bu formu okuduğunuzu ve bilgilerini kabul ettiğinizi, ödeme bildirimi ekranındaki onay kutusu ile teyit
        edersiniz. Onay, Mesafeli Satış Sözleşmesi’nin de kabulü anlamına gelir.
      </p>
    </HukukiSayfa>
  );
}
