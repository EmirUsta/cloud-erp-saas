'use client';

import { useState, type FormEvent } from 'react';
import { Alert, Button, Card, Field, Input, Select } from '@/components/ui';
import { apiCall, getErrorMessage } from '@/lib/api';
import {
  depoEtiket,
  miktarBicimle,
  negatifMi,
  pozitifMi,
  type Depo,
  type TransferYanit,
  type Urun,
} from '@/lib/stok';
import { AltEylemCubugu } from './AltEylemCubugu';

interface TransferSekmesiProps {
  stokluUrunler: Urun[];
  depolar: Depo[];
  salt: boolean;
  onYenile: () => void;
}

export function TransferSekmesi({ stokluUrunler, depolar, salt, onYenile }: TransferSekmesiProps) {
  const [urunId, setUrunId] = useState('');
  const [kaynakId, setKaynakId] = useState('');
  const [hedefId, setHedefId] = useState('');
  const [miktar, setMiktar] = useState('');
  const [aciklama, setAciklama] = useState('');
  const [kaydediliyor, setKaydediliyor] = useState(false);
  const [hata, setHata] = useState('');
  const [sonuc, setSonuc] = useState<TransferYanit | null>(null);

  const kaynakDepo = depolar.some((d) => d.id === kaynakId) ? kaynakId : '';
  const hedefSecenekleri = depolar.filter((d) => d.aktif && d.id !== kaynakDepo);
  const hedefDepo = hedefSecenekleri.some((d) => d.id === hedefId) ? hedefId : '';
  const seciliUrun = stokluUrunler.some((u) => u.id === urunId) ? urunId : '';

  function depoAd(depoId: string): string {
    const depo = depolar.find((d) => d.id === depoId);
    return depo ? depoEtiket(depo) : depoId;
  }

  function urunBirim(urunKimligi: string): string | undefined {
    return stokluUrunler.find((u) => u.id === urunKimligi)?.birim;
  }

  function kaynakDegistir(yeniKaynak: string) {
    setKaynakId(yeniKaynak);
    if (hedefId === yeniKaynak) setHedefId('');
  }

  async function transferEt(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();

    if (!seciliUrun || !kaynakDepo || !hedefDepo) {
      setHata('Ürün, kaynak depo ve hedef depo seçilmelidir');
      return;
    }
    if (kaynakDepo === hedefDepo) {
      setHata('Kaynak ve hedef depo farklı olmalıdır');
      return;
    }
    if (!pozitifMi(miktar)) {
      setHata('Miktar sıfırdan büyük olmalıdır');
      return;
    }

    try {
      setKaydediliyor(true);
      setHata('');
      setSonuc(null);

      const yanit = await apiCall('/api/stok/transfer', {
        method: 'POST',
        body: JSON.stringify({
          urun_id: seciliUrun,
          kaynak_depo_id: kaynakDepo,
          hedef_depo_id: hedefDepo,
          miktar,
          aciklama: aciklama || null,
        }),
      });

      if (!yanit.ok) {
        throw new Error(await getErrorMessage(yanit, `Transfer yapılamadı: ${yanit.status}`));
      }

      const veri = (await yanit.json()) as TransferYanit;
      setSonuc(veri);
      setMiktar('');
      setAciklama('');
      onYenile();
    } catch (err) {
      setHata(err instanceof Error ? err.message : 'Transfer yapılamadı');
    } finally {
      setKaydediliyor(false);
    }
  }

  return (
    <div id="panel-transfer" className="grid gap-6 pb-28 lg:grid-cols-3 lg:pb-0">
      <Card baslik="Depolar arası transfer" className="lg:col-span-2">
        <form onSubmit={transferEt} className="flex flex-col gap-5">
          <fieldset disabled={salt || kaydediliyor} className="flex min-w-0 flex-col gap-5">
            {hata && <Alert tonu="hata">{hata}</Alert>}
            <div className="grid gap-5 sm:grid-cols-2">
              <Field etiket="Ürün" zorunlu className="sm:col-span-2">
                <Select id="transfer-urun" value={seciliUrun} onChange={(e) => setUrunId(e.target.value)} required>
                  <option value="">Ürün seçiniz...</option>
                  {stokluUrunler.map((urun) => (
                    <option key={urun.id} value={urun.id}>
                      {urun.kod} - {urun.ad}
                    </option>
                  ))}
                </Select>
              </Field>

              <Field etiket="Kaynak depo" zorunlu>
                <Select id="transfer-kaynak" value={kaynakDepo} onChange={(e) => kaynakDegistir(e.target.value)} required>
                  <option value="">Depo seçiniz...</option>
                  {depolar.map((depo) => (
                    <option key={depo.id} value={depo.id}>
                      {depoEtiket(depo)}
                      {depo.aktif ? '' : ' (pasif)'}
                    </option>
                  ))}
                </Select>
              </Field>

              <Field etiket="Hedef depo" zorunlu>
                <Select id="transfer-hedef" value={hedefDepo} onChange={(e) => setHedefId(e.target.value)} required>
                  <option value="">Depo seçiniz...</option>
                  {hedefSecenekleri.map((depo) => (
                    <option key={depo.id} value={depo.id}>
                      {depoEtiket(depo)}
                    </option>
                  ))}
                </Select>
              </Field>

              <Field etiket="Miktar" zorunlu>
                <Input
                  id="transfer-miktar"
                  type="number"
                  step="0.0001"
                  min="0"
                  inputMode="decimal"
                  value={miktar}
                  onChange={(e) => setMiktar(e.target.value)}
                  required
                  placeholder="0"
                />
              </Field>

              <Field etiket="Açıklama">
                <Input
                  id="transfer-aciklama"
                  type="text"
                  value={aciklama}
                  onChange={(e) => setAciklama(e.target.value)}
                  autoComplete="off"
                  placeholder="Opsiyonel"
                />
              </Field>
            </div>
          </fieldset>
          <AltEylemCubugu>
            <Button type="submit" disabled={salt} yukleniyor={kaydediliyor} className="w-full lg:w-auto">
              Transfer Et
            </Button>
          </AltEylemCubugu>
        </form>
      </Card>

      <div className="lg:col-span-1">
        {sonuc ? (
          <Card baslik="Son Transfer">
            <div className="flex flex-col gap-4 text-base text-ink-900">
              <div>
                <div className="text-ink-600">Kaynak: {depoAd(sonuc.kaynak_depo_id)}</div>
                <div>
                  Kalan bakiye:{' '}
                  <span className="tutar font-semibold">
                    {miktarBicimle(sonuc.kaynak_bakiye, urunBirim(sonuc.urun_id))}
                  </span>
                </div>
              </div>
              <div>
                <div className="text-ink-600">Hedef: {depoAd(sonuc.hedef_depo_id)}</div>
                <div>
                  Yeni bakiye:{' '}
                  <span className="tutar font-semibold">
                    {miktarBicimle(sonuc.hedef_bakiye, urunBirim(sonuc.urun_id))}
                  </span>
                </div>
              </div>
              <div>
                Transfer miktarı:{' '}
                <span className="tutar font-semibold">
                  {miktarBicimle(sonuc.miktar, urunBirim(sonuc.urun_id))}
                </span>
              </div>
              {negatifMi(sonuc.kaynak_bakiye) && (
                <Alert tonu="uyari">
                  Kaynak depo bakiyesi negatife düştü. Sistem bu transferi engellemez; stok girişlerini kontrol edin.
                </Alert>
              )}
            </div>
          </Card>
        ) : (
          <Card>
            <p className="text-base text-ink-600">Başarılı transferin sonucu burada gösterilir.</p>
          </Card>
        )}
      </div>
    </div>
  );
}
