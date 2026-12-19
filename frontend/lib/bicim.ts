export function binlikGrupla(tamSayi: string): string {
  return tamSayi.replace(/\B(?=(\d{3})+(?!\d))/g, '.');
}

export function olcekliDecimal(deger: bigint, olcek: number): string {
  const negatif = deger < BigInt(0);
  const mutlak = (negatif ? -deger : deger).toString().padStart(olcek + 1, '0');
  const isaret = negatif ? '-' : '';
  if (olcek === 0) return `${isaret}${mutlak}`;
  return `${isaret}${mutlak.slice(0, mutlak.length - olcek)}.${mutlak.slice(mutlak.length - olcek)}`;
}

function sayiMetni(deger: string | number | bigint): string {
  if (typeof deger !== 'number') return String(deger).trim();
  if (!Number.isFinite(deger)) return String(deger);
  if (!/e/i.test(String(deger))) return String(deger);
  return deger.toLocaleString('en-US', { useGrouping: false, maximumFractionDigits: 20 });
}

export function paraMetin(
  deger: string | number | bigint | null | undefined,
  opts?: { ondalik?: number; birim?: string }
): string {
  if (deger === null || deger === undefined) return '-';
  const ham = sayiMetni(deger);
  if (ham === '') return '-';
  const eslesme = /^([+-]?)(\d*)(?:\.(\d*))?$/.exec(ham);
  if (!eslesme || (eslesme[2] === '' && (eslesme[3] ?? '') === '')) return ham;

  const ondalik = opts?.ondalik ?? 2;
  const negatif = eslesme[1] === '-';
  const kesir = eslesme[3] ?? '';
  const tutulan = kesir.slice(0, ondalik).padEnd(ondalik, '0');
  const yukari = kesir.length > ondalik && kesir[ondalik] >= '5' ? BigInt(1) : BigInt(0);
  const toplam = BigInt(`${eslesme[2] || '0'}${tutulan}`) + yukari;

  const yazi = toplam.toString().padStart(ondalik + 1, '0');
  const tam = binlikGrupla(yazi.slice(0, yazi.length - ondalik));
  const ondalikKisim = ondalik > 0 ? `,${yazi.slice(yazi.length - ondalik)}` : '';
  const isaret = negatif && toplam !== BigInt(0) ? '-' : '';
  const birim = opts?.birim ? ` ${opts.birim}` : '';
  return `${isaret}${tam}${ondalikKisim}${birim}`;
}

export function tarihMetin(iso: string | null | undefined): string {
  if (!iso) return '-';
  const eslesme = /^(\d{4})-(\d{2})-(\d{2})(?:[T ].*)?$/.exec(iso.trim());
  if (!eslesme) return iso;
  return `${eslesme[3]}.${eslesme[2]}.${eslesme[1]}`;
}

const istanbulTarihBicimi = new Intl.DateTimeFormat('tr-TR', {
  timeZone: 'Europe/Istanbul',
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
});

export function zamanTarihMetin(iso: string | null | undefined): string {
  if (!iso) return '-';
  const an = new Date(iso);
  if (Number.isNaN(an.getTime())) return iso;
  return istanbulTarihBicimi.format(an);
}
