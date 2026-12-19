export const MARKA = {
  ad: process.env.NEXT_PUBLIC_URUN_ADI ?? 'Esnaf Defteri',
  destekEposta: process.env.NEXT_PUBLIC_DESTEK_EPOSTA ?? 'destek@ornek.com.tr',
  alanAdi: process.env.NEXT_PUBLIC_ALAN_ADI ?? 'ornek.com.tr',
  sirketUnvan: process.env.NEXT_PUBLIC_SIRKET_UNVAN ?? '[ŞİRKET UNVANI]',
} as const;
