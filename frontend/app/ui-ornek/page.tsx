'use client';

import { useState, type ReactNode } from 'react';
import { notFound } from 'next/navigation';
import { FileText, Inbox, Pencil, Plus, Search, Wallet, X } from 'lucide-react';
import {
  Alert,
  Badge,
  Button,
  Card,
  Checkbox,
  EmptyState,
  Field,
  IconButton,
  Input,
  Modal,
  MoneyInput,
  OnayPaneli,
  Pagination,
  PageHeader,
  ResponsiveTable,
  Select,
  Skeleton,
  Spinner,
  Stat,
  Tabs,
  Textarea,
  ToastSaglayici,
  tutarGoster,
  useToast,
  type BadgeDurum,
  type TabloKolonu,
} from '@/components/ui';

interface FaturaSatiri {
  id: string;
  musteri: string;
  tarih: string;
  tutar: string;
  durum: BadgeDurum;
}

const ORNEK_SATIRLAR: FaturaSatiri[] = [
  { id: 'F-1042', musteri: 'Yıldız Elektrik', tarih: '12.10.2026', tutar: '12450.5', durum: 'onayli' },
  { id: 'F-1043', musteri: 'Demir Tesisat', tarih: '11.10.2026', tutar: '3280', durum: 'beklemede' },
  { id: 'F-1044', musteri: 'Mavi Market', tarih: '10.10.2026', tutar: '845.9', durum: 'taslak' },
  { id: 'F-1045', musteri: 'Kuzey Yapı', tarih: '09.10.2026', tutar: '19990', durum: 'iptal' },
];

const FATURA_KOLONLARI: TabloKolonu<FaturaSatiri>[] = [
  { anahtar: 'musteri', baslik: 'Müşteri', hucre: (s) => s.musteri, mobilde: 'baslik' },
  { anahtar: 'id', baslik: 'Fatura no', hucre: (s) => s.id, mobilde: 'alt' },
  { anahtar: 'tarih', baslik: 'Tarih', hucre: (s) => s.tarih, mobilde: 'alt' },
  {
    anahtar: 'tutar',
    baslik: 'Tutar',
    hizala: 'sag',
    hucre: (s) => <span className="tutar">{tutarGoster(s.tutar)} ₺</span>,
  },
  { anahtar: 'durum', baslik: 'Durum', hucre: (s) => <Badge durum={s.durum} /> },
];

function Bolum({ baslik, children }: { baslik: string; children: ReactNode }) {
  return <Card baslik={baslik}>{children}</Card>;
}

function ButonBolumu() {
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-3">
        <p className="text-sm font-medium text-ink-600">Varyantlar</p>
        <div className="flex flex-wrap gap-3">
          <Button>Kaydet</Button>
          <Button variant="ikincil">İptal</Button>
          <Button variant="hayalet">Detaya git</Button>
          <Button variant="tehlike">Faturayı sil</Button>
        </div>
      </div>
      <div className="flex flex-col gap-3">
        <p className="text-sm font-medium text-ink-600">Boyutlar ve ikon</p>
        <div className="flex flex-wrap items-center gap-3">
          <Button boyut="sm" ikon={Plus}>Küçük</Button>
          <Button boyut="md" ikon={Plus}>Orta</Button>
          <Button boyut="lg" ikon={Plus}>Büyük</Button>
        </div>
      </div>
      <div className="flex flex-col gap-3">
        <p className="text-sm font-medium text-ink-600">Durumlar</p>
        <div className="flex flex-wrap items-center gap-3">
          <Button yukleniyor>Kaydediliyor</Button>
          <Button disabled>Devre dışı</Button>
          <IconButton ikon={Pencil} aria-label="Düzenle" variant="ikincil" />
          <IconButton ikon={Search} aria-label="Ara" />
          <IconButton ikon={X} aria-label="Kapat" variant="tehlike" boyut="lg" />
        </div>
      </div>
    </div>
  );
}

function FormBolumu() {
  const [tutar, setTutar] = useState('1250.75');
  const [ad, setAd] = useState('');

  return (
    <div className="grid gap-6 md:grid-cols-2">
      <Field etiket="Müşteri adı" zorunlu hata={ad.trim() ? undefined : 'Bu alan boş bırakılamaz'}>
        <Input value={ad} onChange={(e) => setAd(e.target.value)} placeholder="Ad soyad veya unvan" />
      </Field>
      <Field etiket="Vergi numarası" ipucu="10 veya 11 haneli numara">
        <Input inputMode="numeric" placeholder="1234567890" />
      </Field>
      <Field etiket="Tutar" ipucu="Örnek: 1.250,75">
        <MoneyInput value={tutar} onChange={setTutar} />
      </Field>
      <Field etiket="KDV oranı">
        <Select defaultValue="20">
          <option value="1">%1</option>
          <option value="10">%10</option>
          <option value="20">%20</option>
        </Select>
      </Field>
      <Field etiket="Açıklama" className="md:col-span-2">
        <Textarea placeholder="Kısa bir not yazın" />
      </Field>
      <div className="md:col-span-2">
        <Checkbox etiket="Faturayı e-posta ile gönder" ipucu="Müşterinin kayıtlı adresine gider" />
      </div>
    </div>
  );
}

function StatBolumu() {
  return (
    <div className="grid gap-4 sm:grid-cols-3">
      <Stat
        etiket="Bu ay tahsilat"
        deger={tutarGoster('184250') + ' ₺'}
        tutar
        ikon={Wallet}
        egilim={{ yon: 'yukari', metin: '%12', iyi: true }}
        altMetin="Geçen aya göre"
      />
      <Stat
        etiket="Açık alacak"
        deger={tutarGoster('43900') + ' ₺'}
        tutar
        ikon={FileText}
        egilim={{ yon: 'asagi', metin: '%4', iyi: false }}
        altMetin="18 fatura"
      />
      <Stat etiket="Taslak fatura" deger="7" egilim={{ yon: 'yatay', metin: 'Değişmedi' }} />
    </div>
  );
}

function UyariBolumu() {
  const { goster } = useToast();

  return (
    <div className="flex flex-col gap-4">
      <Alert tonu="bilgi" baslik="Bilgi">
        Fatura gönderimi için e-Fatura kaydınız bulunmalı.
      </Alert>
      <Alert tonu="basari">Kayıt başarıyla tamamlandı.</Alert>
      <Alert tonu="uyari" baslik="Dikkat">
        Vade tarihi geçmiş 3 fatura var.
      </Alert>
      <Alert tonu="hata" baslik="Kaydedilemedi" eylem={<Button variant="ikincil" boyut="sm">Tekrar dene</Button>}>
        Sunucuya bağlanılamadı. Bağlantınızı kontrol edip yeniden deneyin.
      </Alert>
      <div className="flex flex-wrap gap-3">
        <Button variant="ikincil" onClick={() => goster({ mesaj: 'Fatura kaydedildi', tonu: 'basari' })}>
          Başarı bildirimi
        </Button>
        <Button variant="ikincil" onClick={() => goster({ mesaj: 'Ödeme bekleniyor', tonu: 'uyari' })}>
          Uyarı bildirimi
        </Button>
      </div>
      <div className="flex flex-wrap items-center gap-6">
        <Badge durum="taslak" />
        <Badge durum="onayli" />
        <Badge durum="beklemede" />
        <Badge durum="iptal" />
        <Spinner etiket="Yükleniyor" />
        <Spinner boyut="lg" />
      </div>
    </div>
  );
}

function TabloBolumu() {
  const [secilen, setSecilen] = useState<FaturaSatiri | null>(null);

  return (
    <div className="flex flex-col gap-4">
      <ResponsiveTable
        etiket="Son faturalar"
        columns={FATURA_KOLONLARI}
        satirlar={ORNEK_SATIRLAR}
        satirAnahtari={(s) => s.id}
        onSatirTikla={setSecilen}
      />
      <p className="text-sm text-ink-600" aria-live="polite">
        {secilen ? `Seçilen: ${secilen.id} · ${secilen.musteri}` : 'Bir satıra dokunarak seçin.'}
      </p>
      <ResponsiveTable
        etiket="Boş liste"
        columns={FATURA_KOLONLARI}
        satirlar={[]}
        satirAnahtari={(s) => s.id}
        bos={
          <EmptyState
            ikon={Inbox}
            baslik="Henüz fatura yok"
            aciklama="İlk faturanızı oluşturduğunuzda burada görünecek."
            eylem={<Button ikon={Plus}>Fatura oluştur</Button>}
          />
        }
      />
    </div>
  );
}

function DurumBolumu() {
  const [sekme, setSekme] = useState('genel');
  const [sayfa, setSayfa] = useState(1);
  const [modalAcik, setModalAcik] = useState(false);
  const [onayAcik, setOnayAcik] = useState(false);
  const { goster } = useToast();

  return (
    <div className="flex flex-col gap-8">
      <Tabs
        etiket="Fatura bölümleri"
        aktif={sekme}
        onDegistir={setSekme}
        sekmeler={[
          { anahtar: 'genel', etiket: 'Genel', icerik: <p className="text-base">Fatura genel bilgileri.</p> },
          { anahtar: 'kalemler', etiket: 'Kalemler', icerik: <p className="text-base">Ürün ve hizmet satırları.</p> },
          { anahtar: 'notlar', etiket: 'Notlar', icerik: <p className="text-base">Dahili notlar.</p> },
        ]}
      />

      <div className="flex flex-col gap-3">
        <Pagination sayfa={sayfa} sonrakiVar={sayfa < 3} onDegistir={setSayfa} />
      </div>

      <div className="flex flex-wrap gap-3">
        <Button onClick={() => setModalAcik(true)}>Pencere aç</Button>
        <Button variant="tehlike" onClick={() => setOnayAcik(true)}>
          Silmeyi onayla
        </Button>
      </div>

      <Modal
        acik={modalAcik}
        kapat={() => setModalAcik(false)}
        baslik="Fatura bilgileri"
        aciklama="Değişiklikleri kaydetmeden kapatabilirsiniz."
        altEylemler={
          <>
            <Button variant="ikincil" onClick={() => setModalAcik(false)}>
              Vazgeç
            </Button>
            <Button
              onClick={() => {
                setModalAcik(false);
                goster({ mesaj: 'Değişiklikler kaydedildi', tonu: 'basari' });
              }}
            >
              Kaydet
            </Button>
          </>
        }
      >
        <div className="flex flex-col gap-4">
          <Field etiket="Müşteri">
            <Input defaultValue="Yıldız Elektrik" />
          </Field>
          <Field etiket="Not">
            <Textarea />
          </Field>
        </div>
      </Modal>

      {onayAcik && (
        <OnayPaneli
          baslik="Fatura silinsin mi?"
          mesaj="Bu işlem geri alınamaz. F-1044 numaralı fatura kalıcı olarak silinecek."
          onayMetni="Evet, sil"
          tehlikeli
          onOnay={() => {
            setOnayAcik(false);
            goster({ mesaj: 'Fatura silindi', tonu: 'basari' });
          }}
          onVazgec={() => setOnayAcik(false)}
        />
      )}
    </div>
  );
}

function YuklemeBolumu() {
  return (
    <div className="grid gap-6 md:grid-cols-2">
      <Skeleton varyant="satir" adet={3} etiket="Faturalar yükleniyor" />
      <Skeleton varyant="kart" adet={1} etiket="Özet yükleniyor" />
    </div>
  );
}

function Vitrin() {
  return (
    <main className="min-h-dvh bg-zemin text-ink-900">
      <div className="mx-auto flex w-full max-w-5xl flex-col gap-8 px-4 py-8 sm:px-6 sm:py-12">
        <PageHeader
          baslik="Tasarım sistemi"
          aciklama="Türkiye ERP arayüz bileşenleri. Telefon ve masaüstünde aynı görünüm."
          eylemler={
            <>
              <Button variant="ikincil" ikon={Search}>
                Ara
              </Button>
              <Button ikon={Plus}>Yeni kayıt</Button>
            </>
          }
        />

        <Bolum baslik="Düğmeler">
          <ButonBolumu />
        </Bolum>
        <Bolum baslik="Form alanları">
          <FormBolumu />
        </Bolum>
        <Bolum baslik="Özet ve durumlar">
          <div className="flex flex-col gap-8">
            <StatBolumu />
            <UyariBolumu />
          </div>
        </Bolum>
        <Bolum baslik="Tablo">
          <TabloBolumu />
        </Bolum>
        <Bolum baslik="Sekmeler, sayfalama, pencere ve onay">
          <DurumBolumu />
        </Bolum>
        <Bolum baslik="Yükleniyor ve boş durum">
          <YuklemeBolumu />
        </Bolum>
      </div>
    </main>
  );
}

export default function UiOrnekSayfasi() {
  if (process.env.NODE_ENV === 'production') notFound();

  return (
    <ToastSaglayici>
      <Vitrin />
    </ToastSaglayici>
  );
}
