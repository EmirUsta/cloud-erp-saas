import type { MetadataRoute } from 'next';
import { MARKA } from '@/lib/marka';

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: MARKA.ad,
    short_name: MARKA.ad,
    description: 'Entegre Ticari Set Yönetim Sistemi',
    lang: 'tr',
    start_url: '/panel',
    scope: '/',
    display: 'standalone',
    orientation: 'any',
    background_color: '#ffffff',
    theme_color: '#1d4ed8',
    icons: [
      { src: '/icon.svg', sizes: 'any', type: 'image/svg+xml' },
      { src: '/icon-192.png', sizes: '192x192', type: 'image/png' },
      { src: '/icon-512.png', sizes: '512x512', type: 'image/png' },
      { src: '/icon-maskable-192.png', sizes: '192x192', type: 'image/png', purpose: 'maskable' },
      { src: '/icon-maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
    ],
  };
}
