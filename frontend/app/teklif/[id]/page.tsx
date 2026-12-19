'use client';

import { Suspense, useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { useParams, useRouter } from 'next/navigation';
import { ArrowLeft, CircleCheck, Download, FileText, MessageCircle, Pencil, Receipt, Send, Share2 } from 'lucide-react';
import {
  Alert,
  Button,
  Card,
  Modal,
  OnayPaneli,
  PageHeader,
  ResponsiveTable,
  Skeleton,
  useToast,
  type TabloKolonu,
} from '@/components/ui';
import { useTenantView } from '@/lib/tenantView';
import {
  BelgePdfHatasi,
  WHATSAPP_EK_METNI,
  belgePdfAl,
  belgeyiPaylas,
  dosyaIndir,
  firmaBilgileriBaglantisi,
  whatsappBaglantisi,
} from '@/lib/belgePaylas';
import { paraMetin, tarihMetin, zamanTarihMetin } from '@/lib/bicim';
import { useAnahtarliVeri } from '@/lib/useVeri';
import { useBugun } from '@/lib/tarih';
import {
  EYLEM_BASARI,
  EYLEM_HATA,
  istanbulIso,
  miktarMetin,
  teklifIstegi,
  type Teklif,
  type TeklifEylemi,
  type TeklifSatir,
} from '@/lib/teklif';
import { DurumRozeti, suresiDolduMu } from '../DurumRozeti';
import { EylemCubugu } from '../EylemCubugu';
import { TeklifToplam } from '../TeklifToplam';

type OnayBekleyen = Extract<TeklifEylemi, 'ret' | 'faturala'>;

function teklifPaylasMetni(no: string): string {
  return `${no} numaralı teklifimiz ektedir.`;
}

const ONAY: Record<OnayBekleyen, { baslik: string; mesaj: string; onayMetni: string; tehlikeli: boolean }> = {
  ret: {
    baslik: 'Teklif reddedilsin mi?',
    mesaj: 'Reddedilen teklif üzerinde başka işlem yapılamaz.',
    onayMetni: 'Evet, reddet',
    tehlikeli: true,
  },
  faturala: {
    baslik: 'Faturaya dönüştürülsün mü?',
    mesaj: 'Teklifin satırlarıyla satış faturası taslağı oluşturulur.',
    onayMetni: 'Evet, faturaya dönüştür',
    tehlikeli: false,
  },
};

const SATIR_KOLONLARI: TabloKolonu<TeklifSatir>[] = [
  { anahtar: 'aciklama', baslik: 'Açıklama', hucre: (s) => s.aciklama ?? '-', mobilde: 'baslik' },
  { anahtar: 'miktar', baslik: 'Miktar', hizala: 'sag', hucre: (s) => `${miktarMetin(s.miktar)} ${s.birim}` },
  { anahtar: 'birim_fiyat', baslik: 'Birim fiyat', hizala: 'sag', hucre: (s) => paraMetin(s.birim_fiyat) },
  {
    anahtar: 'iskonto',
    baslik: 'İskonto',
    hizala: 'sag',
    hucre: (s) => (s.iskonto_orani ? `%${miktarMetin(s.iskonto_orani)}` : '-'),
  },
  { anahtar: 'kdv', baslik: 'KDV', hizala: 'sag', hucre: (s) => `%${s.kdv_orani} · ${paraMetin(s.kdv_tutar)}` },
  {
    anahtar: 'toplam',
    baslik: 'Toplam',
    hizala: 'sag',
    hucre: (s) => <span className="tutar">{paraMetin(s.toplam)}</span>,
  },
];

function Bilgi({ etiket, deger, tam = false }: { etiket: string; deger: ReactNode; tam?: boolean }) {
  return (
    <div className={tam ? 'sm:col-span-2' : undefined}>
      <dt className="text-sm font-medium text-ink-600">{etiket}</dt>
      <dd className="mt-1 whitespace-pre-line text-base text-ink-900">{deger}</dd>
    </div>
  );
}

function TeklifDetay() {
  const router = useRouter();
  const params = useParams<{ id: string }>();
  const id = params.id;
  const tenantView = useTenantView();
  const { goster } = useToast();
  const bugun = useBugun(() => istanbulIso(new Date()));
  const [guncel, setGuncel] = useState<Teklif | null>(null);
  const [bekleyen, setBekleyen] = useState<TeklifEylemi | 'pdf' | 'paylas' | null>(null);
  const [onay, setOnay] = useState<OnayBekleyen | null>(null);
  const [belgeHata, setBelgeHata] = useState<{ metin: string; firmaEksik: boolean } | null>(null);
  const [paylasDosyasi, setPaylasDosyasi] = useState<File | null>(null);
  const belgeHataRef = useRef<HTMLDivElement>(null);
  const getir = useCallback(() => teklifIstegi<Teklif>(`/api/teklif/${id}`, 'Teklif yüklenemedi'), [id]);
  const { veri, hata, yukleniyor } = useAnahtarliVeri(id, getir, 'Teklif yüklenemedi');
  const teklif = guncel?.id === id ? guncel : veri;
  const mesgul = bekleyen !== null;
  const suresiDoldu = teklif ? suresiDolduMu(teklif, bugun) : false;

  useEffect(() => {
    if (belgeHata) belgeHataRef.current?.scrollIntoView({ block: 'center', behavior: 'smooth' });
  }, [belgeHata]);

  async function eylemCalistir(eylem: TeklifEylemi) {
    setOnay(null);
    setBekleyen(eylem);
    try {
      const sonuc = await teklifIstegi<Teklif>(`/api/teklif/${id}/${eylem}`, EYLEM_HATA[eylem], { method: 'POST' });
      if (eylem === 'faturala' && sonuc.fatura_id) {
        goster({ mesaj: EYLEM_BASARI.faturala, tonu: 'basari' });
        router.push(`/fatura/${sonuc.fatura_id}`);
        return;
      }
      setGuncel(sonuc);
      goster({ mesaj: EYLEM_BASARI[eylem], tonu: 'basari' });
    } catch (err) {
      goster({ mesaj: err instanceof Error ? err.message : EYLEM_HATA[eylem], tonu: 'hata' });
    } finally {
      setBekleyen(null);
    }
  }

  function belgeHatasiGoster(err: unknown) {
    if (err instanceof BelgePdfHatasi) {
      setBelgeHata({ metin: err.message, firmaEksik: err.firmaProfiliEksik });
      return;
    }
    setBelgeHata({ metin: err instanceof Error ? err.message : 'PDF oluşturulamadı', firmaEksik: false });
  }

  async function pdfIndir() {
    setBekleyen('pdf');
    setBelgeHata(null);
    try {
      const dosya = await belgePdfAl(`/api/teklif/${id}/pdf`, `teklif-${id}.pdf`);
      dosyaIndir(dosya, dosya.name);
    } catch (err) {
      belgeHatasiGoster(err);
    } finally {
      setBekleyen(null);
    }
  }

  async function paylas() {
    if (!teklif) return;
    setBekleyen('paylas');
    setBelgeHata(null);
    try {
      const dosya = await belgePdfAl(`/api/teklif/${id}/pdf`, `teklif-${id}.pdf`);
      const sonuc = await belgeyiPaylas({
        dosya,
        baslik: `Teklif ${teklif.no}`,
        metin: teklifPaylasMetni(teklif.no),
      });
      if (sonuc === 'desteklenmiyor') setPaylasDosyasi(dosya);
    } catch (err) {
      belgeHatasiGoster(err);
    } finally {
      setBekleyen(null);
    }
  }

  if (yukleniyor) {
    return <Skeleton varyant="kart" adet={3} etiket="Teklif yükleniyor" />;
  }

  if (!teklif) {
    return (
      <div className="flex flex-col gap-6">
        <Alert
          tonu="hata"
          eylem={
            <Button variant="ikincil" boyut="sm" onClick={() => router.push('/teklif')}>
              Tekliflere dön
            </Button>
          }
        >
          {hata || 'Teklif yüklenemedi'}
        </Alert>
      </div>
    );
  }

  const eylemDugmeleri = tenantView ? null : (
    <>
      {teklif.durum === 'taslak' && (
        <>
          <Button
            variant="ikincil"
            ikon={Pencil}
            disabled={mesgul}
            onClick={() => router.push(`/teklif/${id}/duzenle`)}
          >
            Düzenle
          </Button>
          <Button ikon={Send} yukleniyor={bekleyen === 'gonder'} disabled={mesgul} onClick={() => eylemCalistir('gonder')}>
            Gönder
          </Button>
        </>
      )}
      {teklif.durum === 'gonderildi' && (
        <>
          <Button variant="ikincil" disabled={mesgul} onClick={() => setOnay('ret')}>
            Reddedildi
          </Button>
          <Button
            ikon={CircleCheck}
            yukleniyor={bekleyen === 'kabul'}
            disabled={mesgul || suresiDoldu}
            onClick={() => eylemCalistir('kabul')}
          >
            Kabul edildi
          </Button>
        </>
      )}
      {teklif.durum === 'kabul' && (
        <Button ikon={Receipt} yukleniyor={bekleyen === 'faturala'} disabled={mesgul} onClick={() => setOnay('faturala')}>
          Faturaya dönüştür
        </Button>
      )}
      {teklif.durum === 'faturalandi' && teklif.fatura_id && (
        <Button variant="ikincil" ikon={FileText} disabled={mesgul} onClick={() => router.push(`/fatura/${teklif.fatura_id}`)}>
          Faturayı görüntüle
        </Button>
      )}
    </>
  );

  return (
    <div className="flex flex-col gap-6 pb-44 lg:pb-32">
      <PageHeader
        baslik={`Teklif ${teklif.no}`}
        aciklama={<DurumRozeti teklif={teklif} bugun={bugun} />}
        geri={
          <Button variant="hayalet" boyut="sm" ikon={ArrowLeft} onClick={() => router.push('/teklif')}>
            Tekliflere dön
          </Button>
        }
        eylemler={
          <>
            <Button
              variant="ikincil"
              boyut="sm"
              ikon={Download}
              yukleniyor={bekleyen === 'pdf'}
              disabled={mesgul}
              onClick={pdfIndir}
            >
              PDF indir
            </Button>
            <Button
              variant="ikincil"
              boyut="sm"
              ikon={Share2}
              yukleniyor={bekleyen === 'paylas'}
              disabled={mesgul}
              onClick={paylas}
            >
              Paylaş
            </Button>
          </>
        }
      />

      {belgeHata && (
        <div ref={belgeHataRef}>
          <Alert
            tonu="hata"
            eylem={
              belgeHata.firmaEksik ? (
                <Button variant="birincil" boyut="sm" href={firmaBilgileriBaglantisi(`/teklif/${id}`)}>
                  Firma bilgilerini gir
                </Button>
              ) : undefined
            }
          >
            {belgeHata.metin}
          </Alert>
        </div>
      )}

      {suresiDoldu && (
        <Alert tonu="uyari" baslik="Geçerlilik süresi doldu">
          Bu teklif {tarihMetin(teklif.gecerlilik_tarihi)} tarihinde geçerliliğini yitirdi ve kabul edilemez.
        </Alert>
      )}
      {teklif.durum === 'faturalandi' && (
        <Alert tonu="bilgi">Bu teklif faturaya dönüştürüldü.</Alert>
      )}

      <Card baslik="Teklif bilgileri">
        <dl className="grid gap-4 sm:grid-cols-2">
          <Bilgi etiket="Müşteri" deger={teklif.alici_bilgi?.unvan ?? '-'} />
          <Bilgi etiket="Vergi no" deger={teklif.alici_bilgi?.vergi_no ?? '-'} />
          <Bilgi etiket="Tarih" deger={tarihMetin(teklif.tarih)} />
          <Bilgi
            etiket="Geçerlilik tarihi"
            deger={tarihMetin(teklif.gecerlilik_tarihi)}
          />
          <Bilgi etiket="Oluşturulma" deger={zamanTarihMetin(teklif.created_at)} />
          <Bilgi etiket="Notlar" deger={teklif.notlar || '-'} tam />
        </dl>
      </Card>

      <section aria-labelledby="teklif-satir-baslik" className="flex flex-col gap-4">
        <h2 id="teklif-satir-baslik" className="text-lg font-semibold text-ink-900">
          Satırlar
        </h2>
        <ResponsiveTable
          etiket="Teklif satırları"
          columns={SATIR_KOLONLARI}
          satirlar={teklif.satirlar}
          satirAnahtari={(s) => s.id}
        />
      </section>

      <TeklifToplam
        ara={paraMetin(teklif.ara_toplam)}
        iskonto={paraMetin(teklif.iskonto_toplam)}
        kdv={paraMetin(teklif.kdv_toplam)}
        genel={paraMetin(teklif.genel_toplam)}
      />

      <EylemCubugu tutar={paraMetin(teklif.genel_toplam)}>{eylemDugmeleri}</EylemCubugu>

      {onay && (
        <OnayPaneli
          baslik={ONAY[onay].baslik}
          mesaj={ONAY[onay].mesaj}
          onayMetni={ONAY[onay].onayMetni}
          tehlikeli={ONAY[onay].tehlikeli}
          onOnay={() => eylemCalistir(onay)}
          onVazgec={() => setOnay(null)}
        />
      )}

      <Modal
        acik={paylasDosyasi !== null}
        kapat={() => setPaylasDosyasi(null)}
        baslik="Paylaş"
        aciklama="Bu cihazda doğrudan paylaşım kullanılamıyor. Bir seçenek seçin."
        altEylemler={
          <Button variant="ikincil" onClick={() => setPaylasDosyasi(null)}>
            Vazgeç
          </Button>
        }
      >
        {paylasDosyasi && teklif && (
          <div className="flex flex-col gap-3">
            <Button
              variant="birincil"
              ikon={MessageCircle}
              tamGenislik
              href={whatsappBaglantisi(
                teklif.alici_bilgi?.telefon ?? null,
                `${teklifPaylasMetni(teklif.no)} ${WHATSAPP_EK_METNI}`,
              )}
              target="_blank"
              onClick={() => dosyaIndir(paylasDosyasi, paylasDosyasi.name)}
            >
              WhatsApp ile gönder
            </Button>
            <Button
              variant="ikincil"
              ikon={Download}
              tamGenislik
              onClick={() => dosyaIndir(paylasDosyasi, paylasDosyasi.name)}
            >
              PDF indir
            </Button>
          </div>
        )}
      </Modal>
    </div>
  );
}

export default function TeklifDetayPage() {
  return (
    <Suspense fallback={<Skeleton varyant="kart" adet={3} etiket="Teklif yükleniyor" />}>
      <TeklifDetay />
    </Suspense>
  );
}
