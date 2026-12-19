'use client';

import { useEffect, useState } from 'react';
import { MessageCircle, Mail } from 'lucide-react';
import {
  Alert,
  Badge,
  Button,
  Modal,
  ResponsiveTable,
  Skeleton,
  type TabloKolonu,
} from '@/components/ui';
import { paraMetin, tarihMetin } from '@/lib/bicim';
import {
  TEKRAR_GONDERIM_MESAJI,
  TahsilatHatirlatmaHatasi,
  epostaNedeni,
  gecikmeSeviyesi,
  hatirlatmaGonder,
  hataMetni,
  hatirlatmaOnizlemesiGetir,
  whatsappNedeni,
  type GecikmeSeviyesi,
  type HatirlatmaKanali,
  type HatirlatmaOnizleme,
  type VadeliFatura,
  type VadesiGecenCari,
} from '@/lib/tahsilatHatirlatma';

interface TahsilatDetayProps {
  cari: VadesiGecenCari;
  kapat: () => void;
}

const SEVIYE_ROZETI: Record<GecikmeSeviyesi, 'beklemede' | 'iptal'> = {
  dusuk: 'beklemede',
  orta: 'iptal',
  yuksek: 'iptal',
};

const FATURA_KOLONLARI: TabloKolonu<VadeliFatura>[] = [
  {
    anahtar: 'no',
    baslik: 'Fatura no',
    mobilde: 'baslik',
    hucre: (fatura) => fatura.no ?? '-',
  },
  {
    anahtar: 'vade',
    baslik: 'Vade',
    hucre: (fatura) => <span className="whitespace-nowrap">{tarihMetin(fatura.vade)}</span>,
  },
  {
    anahtar: 'gecikme',
    baslik: 'Gecikme',
    hucre: (fatura) => `${fatura.gecikme_gun} gün`,
  },
  {
    anahtar: 'kalan',
    baslik: 'Kalan',
    hizala: 'sag',
    mobilde: 'ust-sag',
    hucre: (fatura) => <span className="tutar whitespace-nowrap">{paraMetin(fatura.kalan)} TL</span>,
  },
];

export default function TahsilatDetay({ cari, kapat }: TahsilatDetayProps) {
  const [onizleme, setOnizleme] = useState<HatirlatmaOnizleme | null>(null);
  const [onizlemeHatasi, setOnizlemeHatasi] = useState('');
  const [kanalGonderen, setKanalGonderen] = useState<HatirlatmaKanali | null>(null);
  const [gonderimMesaji, setGonderimMesaji] = useState('');
  const [gonderimHatasi, setGonderimHatasi] = useState('');

  useEffect(() => {
    let iptal = false;
    hatirlatmaOnizlemesiGetir(cari.cari_id)
      .then((veri) => {
        if (!iptal) setOnizleme(veri);
      })
      .catch((error: unknown) => {
        if (!iptal) setOnizlemeHatasi(hataMetni(error));
      });
    return () => {
      iptal = true;
    };
  }, [cari.cari_id]);

  const waNedeni = whatsappNedeni(cari, onizleme);
  const epostaNeden = epostaNedeni(cari);
  const waAcik = !waNedeni && onizleme !== null && onizleme.whatsapp_url !== null;
  const epostaAcik = !epostaNeden;

  async function gonder(kanal: HatirlatmaKanali) {
    setKanalGonderen(kanal);
    setGonderimMesaji('');
    setGonderimHatasi('');
    try {
      await hatirlatmaGonder(cari.cari_id, kanal);
      if (kanal === 'whatsapp' && onizleme?.whatsapp_url) {
        window.open(onizleme.whatsapp_url, '_blank', 'noopener');
        setGonderimMesaji('WhatsApp mesajı hazırlandı. Gönderimi WhatsApp ekranında onaylayın.');
      } else {
        setGonderimMesaji('E-posta hatırlatması kuyruğa alındı.');
      }
    } catch (error) {
      if (error instanceof TahsilatHatirlatmaHatasi && error.status === 429) {
        setGonderimHatasi(TEKRAR_GONDERIM_MESAJI);
      } else {
        setGonderimHatasi(hataMetni(error));
      }
    } finally {
      setKanalGonderen(null);
    }
  }

  const altEylemler = (
    <>
      <Button
        variant="ikincil"
        ikon={Mail}
        disabled={!epostaAcik || kanalGonderen !== null}
        yukleniyor={kanalGonderen === 'eposta'}
        aria-describedby={epostaNeden ? 'eposta-nedeni' : undefined}
        onClick={() => gonder('eposta')}
      >
        E-posta gönder
      </Button>
      <Button
        variant="birincil"
        ikon={MessageCircle}
        disabled={!waAcik || kanalGonderen !== null}
        yukleniyor={kanalGonderen === 'whatsapp'}
        aria-describedby={waNedeni ? 'whatsapp-nedeni' : undefined}
        onClick={() => gonder('whatsapp')}
      >
        WhatsApp ile gönder
      </Button>
    </>
  );

  return (
    <Modal
      acik
      kapat={kapat}
      baslik={cari.unvan}
      aciklama={`Vadesi geçen toplam ${paraMetin(cari.toplam_gecikmis)} TL, en uzun gecikme ${cari.en_uzun_gecikme_gun} gün.`}
      altEylemler={altEylemler}
    >
      <div className="flex flex-col gap-6">
        {(waNedeni || epostaNeden) && (
          <div className="flex flex-col gap-1 text-base text-ink-700">
            {waNedeni && <p id="whatsapp-nedeni">WhatsApp: {waNedeni}</p>}
            {epostaNeden && <p id="eposta-nedeni">E-posta: {epostaNeden}</p>}
          </div>
        )}

        {gonderimHatasi && <Alert tonu="hata">{gonderimHatasi}</Alert>}
        {gonderimMesaji && <Alert tonu="basari">{gonderimMesaji}</Alert>}

        <section aria-labelledby="mesaj-onizleme-baslik" className="flex flex-col gap-3">
          <h3 id="mesaj-onizleme-baslik" className="text-lg font-semibold text-ink-900">
            Mesaj önizlemesi
          </h3>
          {onizlemeHatasi && <Alert tonu="hata">{onizlemeHatasi}</Alert>}
          {!onizlemeHatasi && onizleme === null && <Skeleton varyant="satir" adet={3} etiket="Mesaj önizlemesi yükleniyor" />}
          {onizleme && (
            <div className="flex flex-col gap-2 rounded-lg border border-kenar bg-ink-50 p-4">
              <p className="font-semibold text-ink-900">{onizleme.konu}</p>
              <p className="whitespace-pre-wrap text-base text-ink-900">{onizleme.metin}</p>
            </div>
          )}
          <p className="text-sm text-ink-600">Mesaj metni düzenlenemez. Gönderilen metin bu önizlemeyle aynıdır.</p>
        </section>

        <section aria-labelledby="vadeli-faturalar-baslik" className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 id="vadeli-faturalar-baslik" className="text-lg font-semibold text-ink-900">
              Vadesi geçen faturalar
            </h3>
            <Badge durum={SEVIYE_ROZETI[gecikmeSeviyesi(cari.en_uzun_gecikme_gun)]}>
              {`${cari.en_uzun_gecikme_gun} gün gecikmiş`}
            </Badge>
          </div>
          <ResponsiveTable
            etiket={`${cari.unvan} vadesi geçen faturaları`}
            columns={FATURA_KOLONLARI}
            satirlar={cari.faturalar}
            satirAnahtari={(fatura) => fatura.fatura_id}
          />
        </section>
      </div>
    </Modal>
  );
}
