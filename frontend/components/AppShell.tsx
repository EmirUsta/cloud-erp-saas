'use client';

import { Suspense, useEffect, useId, useRef, useState, useSyncExternalStore, type ReactNode } from 'react';
import { usePathname, useRouter } from 'next/navigation';
import { cikisYap, exitTenantView, hasSession, isTenantView } from '@/lib/api';
import { benBilgisi } from '@/lib/kullanici';
import { useTenantView } from '@/lib/tenantView';
import { YardimPaneli } from './DestekDugmesi';
import CekmeceMenu from './nav/CekmeceMenu';
import MasaustuKenar from './nav/MasaustuKenar';
import MobilAltCubuk from './nav/MobilAltCubuk';
import MobilUstCubuk from './nav/MobilUstCubuk';
import YeniSayfasi from './nav/YeniSayfasi';
import { gorunurMenu, sayfaAdi, type YardimTetik } from './nav/menuTanimi';
import { useOdakTuzagi } from './nav/useOdakTuzagi';

const KABUK_DISI_YOLLAR = [
  '/login',
  '/kayit',
  '/kurulum',
  '/musavir',
  '/forgot-password',
  '/reset-password',
  '/verify-email',
  '/davet-kabul',
  '/gizlilik',
  '/kullanim-kosullari',
  '/aydinlatma',
  '/mesafeli-satis',
  '/on-bilgilendirme',
];

const sessizAbonelik = () => () => {};

function kabukDisiMi(yol: string): boolean {
  return KABUK_DISI_YOLLAR.some((g) => yol === g || yol.startsWith(`${g}/`));
}

interface AcikSayfa {
  ad: 'cekmece' | 'yeni' | 'yardim';
  yol: string;
}

function KabukIcerik({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname() ?? '';
  const kimlik = useId();
  const tenantView = useTenantView();
  const oturum = useSyncExternalStore(sessizAbonelik, hasSession, () => false);
  const [roller, setRoller] = useState<string[]>([]);
  const [etiket, setEtiket] = useState('');
  const [acikSayfa, setAcikSayfa] = useState<AcikSayfa | null>(null);
  const cekmeceRef = useRef<HTMLDivElement>(null);
  const yeniRef = useRef<HTMLDivElement>(null);

  const gosterilir = oturum && !kabukDisiMi(pathname);

  useEffect(() => {
    if (!gosterilir || tenantView) return;
    let iptal = false;
    benBilgisi().then((b) => {
      if (iptal) return;
      setRoller(b?.roles ?? []);
      setEtiket(b?.full_name || b?.email || '');
    });
    return () => {
      iptal = true;
    };
  }, [gosterilir, tenantView]);

  const cekmeceAcik = acikSayfa?.ad === 'cekmece' && acikSayfa.yol === pathname;
  const yeniAcik = acikSayfa?.ad === 'yeni' && acikSayfa.yol === pathname;
  const yardimAcik = acikSayfa?.ad === 'yardim' && acikSayfa.yol === pathname;
  const yardimPanelId = `${kimlik}-yardim-panel`;
  const yardimMasaustuId = `${kimlik}-yardim-masaustu`;
  const yardimMobilId = `${kimlik}-yardim-mobil`;

  function kapat() {
    setAcikSayfa(null);
  }

  function yardimAc() {
    setAcikSayfa({ ad: 'yardim', yol: pathname });
  }

  function yardimKapat() {
    setAcikSayfa(null);
    const masaustu = window.matchMedia('(min-width: 1024px)').matches;
    document.getElementById(masaustu ? yardimMasaustuId : yardimMobilId)?.focus();
  }

  function yardimTetikle() {
    if (yardimAcik) yardimKapat();
    else yardimAc();
  }

  useOdakTuzagi(cekmeceAcik, cekmeceRef, kapat);
  useOdakTuzagi(yeniAcik, yeniRef, kapat);

  if (!gosterilir) return <>{children}</>;

  const muhasebeYetkili = roller.includes('yonetici') || roller.includes('muhasebe');
  const yonetici = roller.includes('yonetici');
  const gorunur = gorunurMenu({ tenantView, muhasebeYetkili, yonetici });
  const cekmeceId = `${kimlik}-cekmece`;
  const yeniId = `${kimlik}-yeni`;
  const yardimMasaustu: YardimTetik | undefined = tenantView
    ? undefined
    : { id: yardimMasaustuId, panelId: yardimPanelId, acik: yardimAcik, onTikla: yardimTetikle };
  const yardimMobil: YardimTetik | undefined = tenantView
    ? undefined
    : { id: yardimMobilId, panelId: yardimPanelId, acik: yardimAcik, onTikla: yardimTetikle };

  function cikis() {
    if (isTenantView()) {
      exitTenantView();
      router.push('/musavir');
      return;
    }
    void cikisYap();
  }

  return (
    <div className="flex min-h-dvh w-full">
      <a
        href="#icerik"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[60] focus:rounded-lg focus:bg-white focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:shadow-lg focus:ring-2 focus:ring-blue-600 focus:outline-none"
      >
        İçeriğe atla
      </a>
      <MasaustuKenar
        gorunur={gorunur}
        yol={pathname}
        kullaniciEtiketi={etiket}
        tenantView={tenantView}
        onCikis={cikis}
        yardim={yardimMasaustu}
      />
      <div className="flex min-w-0 flex-1 flex-col">
        <MobilUstCubuk
          sayfaBasligi={sayfaAdi(pathname)}
          acik={cekmeceAcik}
          menuId={cekmeceId}
          onTikla={() => setAcikSayfa(cekmeceAcik ? null : { ad: 'cekmece', yol: pathname })}
          yardim={yardimMobil}
        >
          {cekmeceAcik && (
            <CekmeceMenu
              id={cekmeceId}
              gorunur={gorunur}
              yol={pathname}
              tenantView={tenantView}
              kullaniciEtiketi={etiket}
              panelRef={cekmeceRef}
              onKapat={kapat}
              onCikis={cikis}
              onYardim={tenantView ? undefined : yardimAc}
            />
          )}
        </MobilUstCubuk>
        <main id="icerik" tabIndex={-1} className="min-w-0 flex-1 pb-[calc(5.5rem+env(safe-area-inset-bottom))] lg:pb-0">
          <div className="mx-auto w-full max-w-7xl">{children}</div>
        </main>
      </div>
      <MobilAltCubuk
        yol={pathname}
        yeniAcik={yeniAcik}
        yeniId={yeniId}
        dahaAcik={cekmeceAcik}
        dahaId={cekmeceId}
        onYeni={() => setAcikSayfa(yeniAcik ? null : { ad: 'yeni', yol: pathname })}
        onDaha={() => setAcikSayfa(cekmeceAcik ? null : { ad: 'cekmece', yol: pathname })}
      />
      {yeniAcik && <YeniSayfasi id={yeniId} panelRef={yeniRef} onKapat={kapat} />}
      {yardimAcik && <YardimPaneli id={yardimPanelId} yol={pathname} onKapat={yardimKapat} />}
    </div>
  );
}

export default function AppShell({ children }: { children: ReactNode }) {
  return (
    <Suspense fallback={children}>
      <KabukIcerik>{children}</KabukIcerik>
    </Suspense>
  );
}
